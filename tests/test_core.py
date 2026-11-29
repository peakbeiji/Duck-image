import os
import base64
import tempfile
import time
import unittest
from io import BytesIO
from unittest.mock import patch

import requests
from PIL import Image

import app as app_module
from services.base import detect_mime, make_data_uri, split_data_uri
from services.doubao_cp import analyze as doubao_cp_analyze, build_system_prompt, generate_listing
from services.synvow import SIZE_TO_RATIO, _extract_urls, poll as synvow_poll, submit as synvow_submit
from services.t8star import poll as t8star_poll, submit as t8star_submit
from services.t8star_url import submit as t8star_url_submit
from services.apimart import poll as apimart_poll, submit as apimart_submit
from services.packy import submit as packy_submit
from services.superbaiss_image import submit as superbaiss_submit
from services.xiaoxin_image import submit as xiaoxin_submit, submit_secondary as xiaoxin_submit_secondary
from services.history_manager import HistoryManager
from services.job_manager import JobManager


class CoreUtilityTests(unittest.TestCase):
    def test_image_mime_helpers(self):
        self.assertEqual(detect_mime("/9j/abc"), ("jpg", "image/jpeg"))
        self.assertEqual(detect_mime("iVBORw0KGgoabc"), ("png", "image/png"))
        self.assertEqual(detect_mime("UklGRabc"), ("webp", "image/webp"))
        self.assertEqual(split_data_uri("data:image/jpeg;base64,/9j/abc"), ("/9j/abc", "image/jpeg"))
        self.assertTrue(make_data_uri("/9j/abc").startswith("data:image/jpeg;base64,"))

    def test_detail_style_uses_function_analysis_key(self):
        styles = {
            "整体规范": "A",
            "首屏海报": "B",
            "功能解析": "C",
            "细节展示": "D",
            "使用场景": "E",
            "参数服务": "F",
        }
        prompt = build_system_prompt(mode="detail", platform="ozon", detail_styles=styles)
        self.assertIn("- 功能解析：C", prompt)

    def test_synvow_accepts_frontend_9_16_size(self):
        self.assertEqual(SIZE_TO_RATIO.get("1024x1792"), "9:16")

    def test_superbaiss_image_submit_accepts_sync_url_response(self):
        class Response:
            ok = True

            def json(self):
                return {"data": [{"url": "https://cdn.example.test/result.webp"}]}

        with patch("services.superbaiss_image.requests.post", return_value=Response()) as post:
            result = superbaiss_submit(
                "iVBORw0KGgo_image",
                "product prompt",
                "test-key",
                model="gpt-image-2",
                size="1024x1360",
                base_url="https://superbaiss.example/v1",
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["urls"], ["https://cdn.example.test/result.webp"])
        self.assertEqual(post.call_args.args[0], "https://superbaiss.example/v1/images/generations")
        self.assertEqual(post.call_args.kwargs["json"]["image"], ["data:image/png;base64,iVBORw0KGgo_image"])
        self.assertEqual(post.call_args.kwargs["json"]["response_format"], "b64_json")
        self.assertEqual(post.call_args.kwargs["headers"]["Prefer"], "respond-async")

    def test_superbaiss_image_submit_extracts_async_task_id(self):
        class Response:
            status_code = 202
            ok = True

            def json(self):
                return {
                    "id": "task_123",
                    "status": "queued",
                    "poll_url": "https://superbaiss.example/v1/images/tasks/task_123",
                }

            def raise_for_status(self):
                return None

        with patch("services.superbaiss_image.requests.post", return_value=Response()):
            result = superbaiss_submit(None, "product prompt", "test-key")

        self.assertTrue(result["success"])
        self.assertEqual(result["task_id"], "task_123")

    def test_superbaiss_image_submit_extracts_base64_response(self):
        class Response:
            ok = True

            def json(self):
                return {"data": [{"b64_json": "iVBORw0KGgo_test-image"}]}

        with patch("services.superbaiss_image.requests.post", return_value=Response()):
            result = superbaiss_submit(
                None,
                "product prompt",
                "test-key",
                base_url="https://superbaiss.example/v1",
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["b64"], "iVBORw0KGgo_test-image")
        self.assertNotIn("urls", result)

    def test_xiaoxin_text_to_image_uses_sync_response_even_with_trace_id(self):
        image = base64.b64encode(b"valid image bytes").decode("ascii")

        class Response:
            ok = True
            status_code = 200

            def json(self):
                return {"data": [{"b64_json": image}], "task_id": "img_trace_only"}

        with patch("services.xiaoxin_image.request_without_env_proxy", return_value=Response()) as post:
            result = xiaoxin_submit(None, "test prompt", "test-key")

        self.assertEqual(result, {"success": True, "b64": image, "extension": "png"})
        self.assertEqual(post.call_args.args, ("POST", "https://nervgate.com/v1/images/generations"))
        self.assertEqual(post.call_args.kwargs["json"], {
            "model": "gpt-image-2.5-sunburst", "prompt": "test prompt", "n": 1,
            "size": "1024x1360", "response_format": "b64_json",
        })
        self.assertEqual(post.call_args.kwargs["headers"]["Prefer"], "respond-async")
        self.assertEqual(post.call_args.kwargs["timeout"], (30, 180))

    def test_xiaoxin_edits_send_multipart_image_not_data_uri(self):
        content = b"\x89PNG\r\n\x1a\nreference"

        class Response:
            ok = True
            status_code = 200

            def json(self):
                return {"data": [{"url": "https://example.test/image.png"}]}

        with patch("services.xiaoxin_image.request_without_env_proxy", return_value=Response()) as post:
            result = xiaoxin_submit_secondary(
                "data:image/png;base64," + base64.b64encode(content).decode("ascii"),
                "edit prompt", "test-key", base_url="https://example.test/v1/",
            )

        self.assertEqual(result, {"success": True, "urls": ["https://example.test/image.png"]})
        self.assertEqual(post.call_args.args, ("POST", "https://example.test/v1/images/edits"))
        self.assertEqual(post.call_args.kwargs["data"]["prompt"], "edit prompt")
        self.assertNotIn("Content-Type", post.call_args.kwargs["headers"])
        name, file_tuple = post.call_args.kwargs["files"][0]
        self.assertEqual(name, "image")
        self.assertEqual(file_tuple[1].getvalue(), content)
        self.assertEqual(file_tuple[2], "image/png")

    def test_xiaoxin_trace_only_and_timeout_are_terminal_not_pollable(self):
        class Response:
            ok = True
            status_code = 200

            def json(self):
                return {"task_id": "img_trace_only", "data": []}

        with patch("services.xiaoxin_image.request_without_env_proxy", return_value=Response()):
            result = xiaoxin_submit(None, "test", "test-key")
        self.assertFalse(result["success"])
        self.assertNotIn("task_id", result)

        with patch("services.xiaoxin_image.request_without_env_proxy", side_effect=requests.exceptions.ReadTimeout):
            result = xiaoxin_submit(None, "test", "test-key")
        self.assertFalse(result["success"])
        self.assertIn("状态未知", result["error"])

    def test_xiaoxin_missing_key_and_bad_base64_fail_without_submission(self):
        with patch("services.xiaoxin_image.request_without_env_proxy") as post:
            missing = xiaoxin_submit(None, "test", "")
            bad_image = xiaoxin_submit_secondary("data:image/png;base64,not-base64", "test", "key")
        self.assertFalse(missing["success"])
        self.assertFalse(bad_image["success"])
        post.assert_not_called()

    def test_synvow_poll_returns_url_when_cache_download_fails(self):
        class PollResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "data": {
                        "status": "succeeded",
                        "image_urls": ["https://cdn.example.test/result.webp"],
                    }
                }

        def fail_get(*args, **kwargs):
            raise RuntimeError("temporary download failure")

        meta = {
            "headers": {"X-API-Key": "key"},
            "task_id": "task_123",
            "model": "gpt-image-2-1k-2605",
            "base_url": "https://service.example.test",
        }
        with patch("services.synvow.requests.post", return_value=PollResponse()), \
             patch("services.synvow.requests.get", side_effect=fail_get):
            result = synvow_poll(meta)

        self.assertTrue(result["success"])
        self.assertEqual(result["image_url"], "https://cdn.example.test/result.webp")
        self.assertIn("download_warning", result)

    def test_synvow_poll_retries_transient_request_errors(self):
        meta = {
            "headers": {"X-API-Key": "key"},
            "task_id": "task_123",
            "model": "gpt-image-2-1k-2605",
            "base_url": "https://service.example.test",
        }
        with patch("services.synvow.requests.post", side_effect=RuntimeError("temporary outage")):
            self.assertIsNone(synvow_poll(meta))

    def test_synvow_poll_marks_missing_base_url_failed(self):
        result = synvow_poll({
            "headers": {"X-API-Key": "key"},
            "task_id": "task_123",
            "model": "gpt-image-2-1k-2605",
            "base_url": "",
        })

        self.assertFalse(result["success"])
        self.assertTrue(result["task_failed"])
        self.assertIn("Base URL", result["error"])

    def test_synvow_extracts_urls_from_backend_variants(self):
        self.assertEqual(
            _extract_urls({"sourceData": {"output": {"imageUrl": "https://cdn.example.test/a.webp"}}}),
            ["https://cdn.example.test/a.webp"],
        )
        self.assertEqual(
            _extract_urls({"data": {"image_urls": ["https://cdn.example.test/b.webp"]}}),
            ["https://cdn.example.test/b.webp"],
        )
        self.assertEqual(
            _extract_urls({"data": {"resource": {"file": {"url": "https://getapib.org/f/image/result.png"}}}}),
            ["https://getapib.org/f/image/result.png"],
        )
        self.assertEqual(
            _extract_urls({"data": {"items": [{"content": "https://getapib.org/f/image/result-2.png"}]}}),
            ["https://getapib.org/f/image/result-2.png"],
        )

    def test_synvow_reference_upload_failure_does_not_drop_failed_images(self):
        with patch(
            "services.synvow._upload_image",
            side_effect=["https://cdn.example.test/first.webp", None],
        ), patch("services.synvow._submit_internal") as submit_internal:
            result = synvow_submit(
                "iVBORw0KGgo_first",
                "prompt",
                "key",
                image_b64_list=["iVBORw0KGgo_first", "/9j/second"],
                base_url="https://service.example.test",
            )

        self.assertFalse(result["success"])
        self.assertIn("参考图片上传失败", result["error"])
        submit_internal.assert_not_called()

    def test_t8star_uses_custom_base_url_and_real_mime(self):
        calls = []

        class Response:
            status_code = 200

            def raise_for_status(self):
                return None

            def json(self):
                return {"data": {"task_id": "task_123"}}

        def fake_post(url, **kwargs):
            calls.append((url, kwargs))
            return Response()

        with patch("services.t8star.requests.post", fake_post):
            result = t8star_submit("/9j/abc", "prompt", "key", base_url="https://example.test")

        self.assertEqual(result["base_url"], "https://example.test")
        self.assertEqual(calls[0][0], "https://example.test/v1/images/generations")
        self.assertTrue(calls[0][1]["json"]["image"][0].startswith("data:image/jpeg;base64,"))
        self.assertEqual(calls[0][1]["timeout"], (30, 180))

    def test_t8star_accepts_multiple_reference_images(self):
        calls = []

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"data": {"task_id": "task_123"}}

        with patch("services.t8star.requests.post", lambda url, **kwargs: calls.append((url, kwargs)) or Response()):
            result = t8star_submit(
                "iVBORw0KGgo_first",
                "prompt",
                "key",
                image_b64_list=["iVBORw0KGgo_first", "/9j/second"],
            )

        self.assertTrue(result["success"])
        self.assertEqual(len(calls[0][1]["json"]["image"]), 2)
        self.assertTrue(calls[0][1]["json"]["image"][1].startswith("data:image/jpeg;base64,"))

    def test_t8star_allows_text_to_image_without_reference(self):
        calls = []

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"data": {"task_id": "task_123"}}

        with patch("services.t8star.requests.post", lambda url, **kwargs: calls.append((url, kwargs)) or Response()):
            result = t8star_submit(None, "text-only prompt", "key", image_b64_list=[])

        self.assertTrue(result["success"])
        self.assertNotIn("image", calls[0][1]["json"])

    def test_t8star_poll_marks_permanent_http_error_failed(self):
        class Response:
            status_code = 401
            text = "invalid token"

            def raise_for_status(self):
                raise RuntimeError("should not be reached")

        with patch("services.base.requests.get", return_value=Response()):
            result = t8star_poll({
                "headers": {},
                "task_id": "task_123",
                "base_url": "https://service.example.test",
            })

        self.assertFalse(result["success"])
        self.assertTrue(result["task_failed"])
        self.assertIn("HTTP 401", result["error"])

    def test_t8star_poll_retries_server_error(self):
        class Response:
            status_code = 503
            text = "temporary outage"

            def raise_for_status(self):
                raise RuntimeError("503")

        with patch("services.base.requests.get", return_value=Response()):
            result = t8star_poll({
                "headers": {},
                "task_id": "task_123",
                "base_url": "https://service.example.test",
            })

        self.assertIsNone(result)

    def test_t8star_poll_recognizes_uppercase_failed_status(self):
        class Response:
            status_code = 200
            text = ""

            def raise_for_status(self):
                return None

            def json(self):
                return {"data": {"status": "FAILED", "fail_reason": {"code": "quota"}}}

        with patch("services.base.requests.get", return_value=Response()):
            result = t8star_poll({
                "headers": {},
                "task_id": "task_123",
                "base_url": "https://service.example.test",
            })

        self.assertFalse(result["success"])
        self.assertTrue(result["task_failed"])
        self.assertIn("quota", result["error"])

    def test_apimart_reference_upload_failure_does_not_downgrade_to_text_to_image(self):
        with patch("services.apimart._upload_image", return_value=None), \
             patch("services.apimart.requests.post") as post:
            result = apimart_submit("iVBORw0KGgo_ref", "prompt", "key")

        self.assertFalse(result["success"])
        self.assertIn("参考图片上传失败", result["error"])
        post.assert_not_called()

    def test_apimart_allows_text_to_image_without_reference(self):
        calls = []

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"data": [{"task_id": "task_123"}]}

        with patch("services.apimart.requests.post", lambda url, **kwargs: calls.append((url, kwargs)) or Response()):
            result = apimart_submit(None, "text-only prompt", "key", image_b64_list=[])

        self.assertTrue(result["success"])
        self.assertNotIn("image_urls", calls[0][1]["json"])

    def test_apimart_poll_accepts_scalar_url(self):
        class PollResponse:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "data": {
                        "status": "completed",
                        "result": {"images": [{"url": "https://cdn.example.test/result.png"}]},
                    }
                }

        with patch("services.apimart.requests.get", side_effect=[PollResponse(), RuntimeError("download")]):
            result = apimart_poll({"headers": {}, "task_id": "task", "base_url": "https://api.example.test"})

        self.assertTrue(result["success"])
        self.assertEqual(result["image_url"], "https://cdn.example.test/result.png")

    def test_apimart_poll_marks_permanent_http_error_failed(self):
        class Response:
            status_code = 403
            text = "forbidden"

            def raise_for_status(self):
                raise RuntimeError("should not be reached")

        with patch("services.apimart.requests.get", return_value=Response()):
            result = apimart_poll({
                "headers": {},
                "task_id": "task_123",
                "base_url": "https://api.example.test",
            })

        self.assertFalse(result["success"])
        self.assertTrue(result["task_failed"])
        self.assertIn("HTTP 403", result["error"])

    def test_t8star_url_reference_upload_failure_does_not_submit_without_image(self):
        with patch("services.t8star_url._upload_to_scdn", return_value=None), \
             patch("services.t8star_url.requests.post") as post:
            result = t8star_url_submit("iVBORw0KGgo_ref", "prompt", "key")

        self.assertFalse(result["success"])
        self.assertIn("参考图片上传失败", result["error"])
        post.assert_not_called()

    def test_t8star_url_allows_text_to_image_without_reference(self):
        calls = []

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"data": {"task_id": "task_123"}}

        with patch("services.t8star_url.requests.post", lambda url, **kwargs: calls.append((url, kwargs)) or Response()):
            result = t8star_url_submit(None, "text-only prompt", "key", image_b64_list=[])

        self.assertTrue(result["success"])
        self.assertNotIn("image", calls[0][1]["json"])

    def test_packy_uses_generations_endpoint_without_reference(self):
        calls = []

        class Response:
            status_code = 200
            text = ""

            def json(self):
                return {"data": [{"url": "https://cdn.example.test/result.png"}]}

        class Session:
            def post(self, url, **kwargs):
                calls.append((url, kwargs))
                return Response()

        with patch("services.packy._session", return_value=Session()):
            result = packy_submit(None, "text-only prompt", "key", image_b64_list=[])

        self.assertTrue(result["success"])
        self.assertEqual(calls[0][0], "https://www.packyapi.com/v1/images/generations")
        self.assertNotIn("files", calls[0][1])
        self.assertEqual(calls[0][1]["json"]["prompt"], "text-only prompt")

    def test_generate_listing_parses_markdown_json(self):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "output": [{
                        "role": "assistant",
                        "content": [{
                            "type": "output_text",
                            "text": '```json\n{"zh":{"title":"中文标题","description":"中文描述"},"target":{"title":"Target title","description":"Target desc"}}\n```'
                        }]
                    }]
                }

        with patch("services.doubao_cp.requests.post", return_value=Response()) as post:
            listing = generate_listing(
                image_urls=["data:image/png;base64,iVBORw0KGgoabc"],
                api_key="key",
                platform="ozon",
                lang_label="俄语",
                target_keywords="壁灯,室内壁灯",
            )

        self.assertEqual(listing["zh"]["description"], "中文描述")
        self.assertEqual(listing["target"]["description"], "Target desc")
        self.assertEqual(listing["zh"]["title"], "中文标题")
        self.assertEqual(listing["target"]["title"], "Target title")
        user_text = post.call_args.kwargs["json"]["messages"][1]["content"][-1]["text"]
        self.assertIn("壁灯, 室内壁灯", user_text)
        self.assertIn("自然本地化为俄语", user_text)

    def test_doubao_cp_analyze_uses_openai_compatible_vision_payload(self):
        calls = []

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": "提示词A\n提示词B"}}]}

        def fake_post(url, **kwargs):
            calls.append((url, kwargs))
            return Response()

        with patch("services.doubao_cp.requests.post", fake_post):
            prompts = doubao_cp_analyze(
                image_urls=["data:image/png;base64,iVBORw0KGgoabc"],
                api_key="key",
                base_url="https://cp.example.test/v3",
                model="doubao-seed-2.0-code",
                platform="ozon",
                lang_label="俄语",
                image_count=2,
            )

        self.assertEqual(prompts, ["提示词A", "提示词B"])
        self.assertEqual(calls[0][0], "https://cp.example.test/v3/chat/completions")
        content = calls[0][1]["json"]["messages"][1]["content"]
        self.assertEqual(content[0]["type"], "image_url")
        self.assertIn("url", content[0]["image_url"])

    def test_doubao_cp_analyze_includes_search_keywords_in_user_context(self):
        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {"choices": [{"message": {"content": "提示词A"}}]}

        with patch("services.doubao_cp.requests.post", return_value=Response()) as post:
            doubao_cp_analyze(
                image_urls=["data:image/png;base64,iVBORw0KGgoabc"],
                api_key="key",
                base_url="https://cp.example.test/v3",
                model="model",
                lang_label="俄语",
                target_keywords="壁灯，室内壁灯",
            )

        user_text = post.call_args.kwargs["json"]["messages"][1]["content"][-1]["text"]
        self.assertIn("壁灯, 室内壁灯", user_text)
        self.assertIn("不要把关键词原样堆成标签", user_text)

    def test_job_manager_does_not_double_count_replaced_result(self):
        manager = JobManager()
        manager.create("job", results=[None], pending=[], done=0, failed=0, submitting=0, total=1)
        manager.set_result("job", 0, {"success": False, "error": "first"})
        manager.set_result("job", 0, {"success": False, "error": "second"})
        snapshot = manager.get_snapshot("job")
        self.assertEqual(snapshot["failed"], 1)
        self.assertEqual(snapshot["done"], 0)

    def test_job_manager_marks_all_failed_job_failed(self):
        manager = JobManager()
        manager.create("job", results=[None], pending=[], done=0, failed=0, submitting=0, total=1)
        manager.set_result("job", 0, {"success": False, "error": "provider failed"})

        snapshot = manager.get_snapshot("job")
        self.assertEqual(snapshot["status"], "failed")
        self.assertIsNotNone(manager.get_detail_snapshot("job").get("completed_at"))

    def test_job_manager_marks_partial_failure_job_done(self):
        manager = JobManager()
        manager.create("job", results=[None, None], pending=[], done=0, failed=0, submitting=0, total=2)
        manager.set_result("job", 0, {"success": True, "url": "/generated/result.webp"})
        manager.set_result("job", 1, {"success": False, "error": "provider failed"})

        snapshot = manager.get_snapshot("job")
        self.assertEqual(snapshot["status"], "done")
        self.assertEqual(snapshot["done"], 1)
        self.assertEqual(snapshot["failed"], 1)

    def test_job_manager_snapshot_includes_light_listing_metadata(self):
        manager = JobManager()
        manager.create(
            "job",
            results=[{"success": True, "url": "/generated/a.webp", "width": 1024, "height": 1360}],
            pending=[],
            done=1,
            failed=0,
            submitting=0,
            total=1,
            prompts=["prompt A"],
            ratio="3:4",
            size="1024x1360",
            lang="en",
            lang_label="英语",
            platform="amazon",
            platform_label="Amazon",
        )
        snapshot = manager.get_snapshot("job")
        self.assertEqual(snapshot["ratio"], "3:4")
        self.assertEqual(snapshot["size"], "1024x1360")
        self.assertEqual(snapshot["lang_label"], "英语")
        self.assertEqual(snapshot["prompts"], ["prompt A"])
        self.assertEqual(snapshot["results"][0]["width"], 1024)

    def test_history_marks_interrupted_submissions_failed(self):
        with tempfile.TemporaryDirectory() as tmp:
            manager = HistoryManager(os.path.join(tmp, "jobs.json"))
            manager.upsert("interrupted", {
                "status": "generating",
                "results": [None, None],
                "pending": [{"index": 1, "meta": {"task_id": "task-1"}}],
                "done": 0,
                "failed": 0,
                "submitting": 1,
                "total": 2,
                "created_at": time.time(),
            })

            active = list(manager.active_jobs())
            self.assertEqual(len(active), 1)
            repaired = manager.get("interrupted")
            self.assertEqual(repaired["submitting"], 0)
            self.assertEqual(repaired["failed"], 1)
            self.assertIsNone(repaired["results"][1])
            self.assertIn("服务重启", repaired["results"][0]["error"])


class FlaskEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.created_files = []

    def test_prompt_library_static_assets_are_available(self):
        with self.client.get("/static/data/awesome-gpt-image-2/cases.json") as cases_response:
            self.assertEqual(cases_response.status_code, 200)
            cases = cases_response.get_json()
        self.assertEqual(cases["totalCases"], 541)
        self.assertEqual(len(cases["cases"]), 541)

        first_image = os.path.basename(cases["cases"][0]["image"])
        with self.client.get(f"/static/data/awesome-gpt-image-2/images/{first_image}") as image_response:
            self.assertEqual(image_response.status_code, 200)
            self.assertTrue(image_response.mimetype.startswith("image/"))

        with self.client.get("/static/data/awesome-gpt-image-2/style-library.json") as styles_response:
            self.assertEqual(styles_response.status_code, 200)
            self.assertEqual(len(styles_response.get_json()["templates"]), 22)

        with self.client.get("/static/data/awesome-gpt-image-2/templates.md") as templates_response:
            self.assertEqual(templates_response.status_code, 200)
            self.assertIn(b"```", templates_response.data)

    def test_json_object_routes_reject_non_object_top_level_values(self):
        routes = [
            ("POST", "/api/settings"),
            ("POST", "/api/prompts"),
            ("POST", "/api/listing"),
            ("POST", "/api/generate"),
            ("DELETE", "/api/storage/generated"),
            ("POST", "/api/storage/download"),
            ("POST", "/api/stitch"),
            ("POST", "/api/professional/design-plan"),
            ("POST", "/api/professional/write-options"),
            ("POST", "/api/professional/prompts"),
            ("POST", "/api/professional/copy-check"),
            ("POST", "/api/professional/generate"),
            ("POST", "/api/professional/stitch"),
            ("POST", "/api/spu/design-plan"),
            ("POST", "/api/spu/write-options"),
            ("POST", "/api/spu/prompts"),
            ("POST", "/api/spu/copy-check"),
            ("POST", "/api/spu/generate"),
            ("POST", "/api/spu/stitch"),
        ]

        payloads = [
            ("empty_array", {"json": []}),
            ("array", {"json": ["not-an-object"]}),
            ("string", {"json": "not-an-object"}),
            ("number", {"json": 1}),
            ("boolean", {"json": True}),
            ("null", {"data": "null", "content_type": "application/json"}),
        ]
        for payload_name, request_kwargs in payloads:
            for method, path in routes:
                with self.subTest(payload=payload_name, method=method, path=path):
                    response = self.client.open(path, method=method, **request_kwargs)
                    self.assertEqual(response.status_code, 400)
                    self.assertEqual(response.get_json(), {
                        "error": "JSON request body must be an object.",
                    })

    def tearDown(self):
        for path in self.created_files:
            try:
                os.remove(path)
            except OSError:
                pass

    def test_free_template_crud(self):
        create = self.client.post("/api/free-templates", json={
            "name": "测试模板", "prompt": "a blue square", "tags": "蓝色,测试"
        })
        self.assertEqual(create.status_code, 201)
        item = create.get_json()
        self.assertEqual(item["tags"], ["蓝色", "测试"])
        listed = self.client.get("/api/free-templates")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.json["items"][0]["id"], item["id"])
        updated = self.client.put(f"/api/free-templates/{item['id']}", json={
            "name": "更新模板", "prompt": "a red square", "favorite": True, "use_count": 2
        })
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json["favorite"], True)
        self.assertEqual(updated.json["use_count"], 2)
        deleted = self.client.delete(f"/api/free-templates/{item['id']}")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json["ok"], True)

    def test_basic_endpoints(self):
        self.assertEqual(self.client.get("/api/platforms").status_code, 200)
        rules = self.client.get("/api/listing-rules")
        self.assertEqual(rules.status_code, 200)
        self.assertEqual(rules.json["wildberries"]["hard_rules"], ["标题最多 60 个字符"])
        self.assertEqual(self.client.get("/api/settings").status_code, 200)
        self.assertEqual(self.client.get("/api/template").status_code, 200)
        self.assertEqual(self.client.get("/api/status/nope").status_code, 404)

    def test_xiaoxin_endpoint_saves_sync_png_without_polling(self):
        buffer = BytesIO()
        Image.new("RGB", (2, 3), "red").save(buffer, format="PNG")
        encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
        response_payload = {"data": [{"b64_json": encoded, "mime_type": "image/png"}], "task_id": "img_trace_only"}

        class Response:
            ok = True
            status_code = 200

            def json(self):
                return response_payload

        with patch.object(app_module.config, "XIAOXIN_IMAGE_API_KEY", "test-key"), \
             patch("services.xiaoxin_image.request_without_env_proxy", return_value=Response()):
            submitted = self.client.post("/api/generate", json={
                "mode": "free", "provider": "xiaoxin_image", "prompts": ["red square"]
            })
            self.assertEqual(submitted.status_code, 200)
            job_id = submitted.json["job_id"]
            try:
                deadline = time.time() + 2
                while time.time() < deadline:
                    snapshot = app_module.jobs.get_snapshot(job_id)
                    if snapshot and snapshot["status"] in ("done", "failed"):
                        break
                    time.sleep(0.02)
                self.assertEqual(snapshot["status"], "done")
                self.assertEqual(snapshot["results"][0]["url"], f"/generated/gen_{job_id}_0.png")
                self.assertEqual(snapshot["results"][0]["width"], 2)
                with self.client.get(snapshot["results"][0]["url"]) as generated_response:
                    self.assertEqual(generated_response.mimetype, "image/png")
                self.assertFalse((app_module.jobs.get_detail_snapshot(job_id) or {}).get("pending"))
            finally:
                with app_module.jobs._lock:
                    app_module.jobs._jobs.pop(job_id, None)
                app_module.history.delete(job_id)
                filename = os.path.join(app_module.GENERATED_FOLDER, f"gen_{job_id}_0.png")
                if os.path.exists(filename):
                    os.remove(filename)

    def test_xiaoxin_endpoint_requires_key(self):
        with patch.object(app_module.config, "XIAOXIN_IMAGE_API_KEY", ""):
            response = self.client.post("/api/generate", json={
                "mode": "free", "provider": "xiaoxin_image", "prompts": ["red square"]
            })
        self.assertEqual(response.status_code, 400)
        self.assertIn("API Key", response.json["error"])

    def test_legacy_image_routes_reject_malformed_image_fields(self):
        for path in ("/api/prompts", "/api/listing"):
            with self.subTest(path=path, field="image_url"):
                response = self.client.post(path, json={"image_url": {"url": "bad"}})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["error"], "image_url 必须是字符串")

            with self.subTest(path=path, field="base64_list"):
                response = self.client.post(path, json={"base64_list": [123]})
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json["error"], "base64_list 项必须是字符串")

    def test_settings_rejects_non_object_platform_styles(self):
        response = self.client.post("/api/settings", json={"platform_styles": []})

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.get_json(), {"error": "platform_styles 必须是对象"})

    def test_system_health_endpoint_reports_process_identity(self):
        resp = self.client.get("/api/system/health")
        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertTrue(data["ok"])
        self.assertIn("pid", data)
        self.assertIn("started_at", data)
        self.assertIn("port", data)

    def test_restart_endpoint_schedules_restart_without_running_it_in_tests(self):
        started = []

        class FakeThread:
            def __init__(self, target=None, daemon=None):
                self.target = target
                self.daemon = daemon

            def start(self):
                started.append({"target": self.target, "daemon": self.daemon})

        app_module._restart_requested = False
        try:
            with patch("app.threading.Thread", FakeThread):
                resp = self.client.post("/api/system/restart", json={"source": "unit"})
                again = self.client.post("/api/system/restart", json={"source": "unit"})

            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.json["ok"])
            self.assertTrue(resp.json["restarting"])
            self.assertEqual(len(started), 1)
            self.assertEqual(again.status_code, 200)
            self.assertEqual(again.json["message"], "Restart already scheduled.")
        finally:
            app_module._restart_requested = False

    def test_restart_endpoint_rejects_public_remote_addr(self):
        app_module._restart_requested = False
        resp = self.client.post(
            "/api/system/restart",
            json={"source": "unit"},
            environ_overrides={"REMOTE_ADDR": "8.8.8.8"},
        )
        self.assertEqual(resp.status_code, 403)

    def test_prompts_returns_listing_without_changing_prompts_shape(self):
        with patch("app.doubao_cp_analyze", return_value=["提示词1"]), patch(
            "app.doubao_cp_generate_listing",
            return_value={
                "zh": {"title": "", "description": "中文描述", "search_terms": ""},
                "target": {"title": "", "description": "Target desc", "search_terms": ""},
            },
        ) as listing_mock:
            resp = self.client.post(
                "/api/prompts",
                json={
                    "base64": "iVBORw0KGgoabc",
                    "platform": "ozon",
                    "lang": "ru",
                    "langLabel": "俄语",
                    "image_count": 1,
                    "listing_keywords": "壁灯,室内壁灯",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["prompts"], ["提示词1"])
        self.assertEqual(resp.json["listing"]["target"]["description"], "Target desc")
        self.assertEqual(listing_mock.call_args.kwargs["target_keywords"], "壁灯,室内壁灯")

    def test_prompts_clamp_extra_lines_to_type_slots(self):
        with patch("app.doubao_cp_analyze", return_value=[f"line {i}" for i in range(1, 25)]), patch(
            "app.doubao_cp_generate_listing",
            return_value={
                "zh": {"title": "", "description": "", "search_terms": ""},
                "target": {"title": "", "description": "Target desc", "search_terms": ""},
            },
        ):
            resp = self.client.post(
                "/api/prompts",
                json={
                    "base64": "iVBORw0KGgoabc",
                    "platform": "ozon",
                    "lang": "ru",
                    "langLabel": "Russian",
                    "image_count": 3,
                    "type_counts": {
                        "主图": 1,
                        "卖点图": 2,
                        "场景图": 0,
                        "尺寸图": 0,
                        "信息图": 0,
                    },
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json["prompts"]), 3)
        self.assertEqual(resp.json["prompts"][0], "line 1")
        self.assertEqual(resp.json["prompts"][1], "line 2")
        self.assertIn("line 24", resp.json["prompts"][2])

    def test_prompts_reject_removed_analyzers(self):
        for analyzer in ("qwen", "mimo", "doubao"):
            resp = self.client.post(
                "/api/prompts",
                json={"base64": "iVBORw0KGgoabc", "analyzer": analyzer},
            )
            self.assertEqual(resp.status_code, 400)

    def test_prompts_can_use_doubao_cp_analyzer(self):
        with patch("app.doubao_cp_analyze", return_value=["Doubao CP prompt"]) as analyze_mock, patch(
            "app.doubao_cp_generate_listing",
            return_value={
                "zh": {"title": "", "description": "zh desc", "search_terms": ""},
                "target": {"title": "", "description": "Target desc", "search_terms": ""},
            },
        ):
            resp = self.client.post(
                "/api/prompts",
                json={
                    "base64": "iVBORw0KGgoabc",
                    "analyzer": "doubao_cp",
                    "platform": "ozon",
                    "lang": "ru",
                    "langLabel": "Russian",
                    "image_count": 1,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "doubao_cp")
        self.assertEqual(resp.json["prompts"], ["Doubao CP prompt"])
        self.assertEqual(analyze_mock.call_args.kwargs["model"], app_module.config.DOUBAO_CP_MODEL)
        self.assertEqual(analyze_mock.call_args.kwargs["base_url"], app_module.config.DOUBAO_CP_BASE_URL)

    def test_prompts_can_use_superbaiss_llm_analyzer(self):
        with patch("app.doubao_cp_analyze", return_value=["Superbaiss prompt"]) as analyze_mock, patch(
            "app.doubao_cp_generate_listing",
            return_value={"zh": {"title": "", "description": "", "search_terms": ""},
                          "target": {"title": "", "description": "", "search_terms": ""}},
        ):
            resp = self.client.post("/api/prompts", json={
                "base64": "iVBORw0KGgoabc",
                "analyzer": "superbaiss_llm",
                "image_count": 1,
            })

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "superbaiss_llm")
        self.assertEqual(resp.json["prompts"], ["Superbaiss prompt"])
        self.assertEqual(analyze_mock.call_args.kwargs["model"], app_module.config.SUPERBAISS_LLM_MODEL)
        self.assertEqual(analyze_mock.call_args.kwargs["base_url"], app_module.config.SUPERBAISS_LLM_BASE_URL)

    def test_generate_passes_multiple_reference_images(self):
        captured = {}

        def fake_submit(image_b64, prompt, api_key, model=None, size="1024x1360", base_url=None, image_b64_list=None):
            captured["primary"] = image_b64
            captured["images"] = image_b64_list
            return {"success": True, "b64": "eA=="}

        with patch("app.t8star_submit", fake_submit):
            resp = self.client.post(
                "/api/generate",
                json={
                    "base64": "iVBORw0KGgo_primary",
                    "base64_list": ["iVBORw0KGgo_primary", "/9j/second"],
                    "prompts": ["提示词1"],
                    "provider": "t8star",
                },
            )
            deadline = time.time() + 2
            while "primary" not in captured and time.time() < deadline:
                time.sleep(0.02)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(captured["primary"], "iVBORw0KGgo_primary")
        self.assertEqual(captured["images"], ["iVBORw0KGgo_primary", "/9j/second"])

    def test_generate_rejects_unknown_provider(self):
        resp = self.client.post(
            "/api/generate",
            json={
                "base64": "iVBORw0KGgo_primary",
                "prompts": ["prompt"],
                "provider": "removed-provider",
            },
        )

        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json["error"], "未知生图源")

    def test_generate_rejects_removed_superbaiss_image_provider(self):
        resp = self.client.post("/api/generate", json={
            "mode": "free", "prompts": ["A blue glass sculpture"],
            "provider": "superbaiss_image",
        })
        self.assertEqual(resp.status_code, 400)
        self.assertEqual(resp.json["error"], "未知生图源")

    def test_generate_rejects_blank_or_non_string_prompt_slots(self):
        for prompts in (["first", ""], ["first", {"text": "second"}]):
            with self.subTest(prompts=prompts):
                resp = self.client.post(
                    "/api/generate",
                    json={
                        "base64": "iVBORw0KGgo_primary",
                        "prompts": prompts,
                        "provider": "t8star",
                    },
                )

                self.assertEqual(resp.status_code, 400)
                self.assertIn("提示词", resp.json["error"])

    def test_synvow_job_fails_before_submit_when_reference_upload_is_incomplete(self):
        with patch("services.synvow._upload_images", return_value=None), patch("app.synvow_submit") as submit:
            resp = self.client.post(
                "/api/generate",
                json={
                    "base64": "iVBORw0KGgo_primary",
                    "base64_list": ["iVBORw0KGgo_primary", "/9j/second"],
                    "prompts": ["prompt"],
                    "provider": "synvow",
                },
            )
            job_id = resp.json["job_id"]
            deadline = time.time() + 2
            snapshot = None
            while time.time() < deadline:
                snapshot = app_module.jobs.get_snapshot(job_id)
                if snapshot and snapshot["status"] == "failed":
                    break
                time.sleep(0.02)

        try:
            self.assertEqual(resp.status_code, 200)
            self.assertIsNotNone(snapshot)
            self.assertEqual(snapshot["status"], "failed")
            self.assertIn("参考图片上传失败", snapshot["results"][0]["error"])
            submit.assert_not_called()
        finally:
            with app_module.jobs._lock:
                app_module.jobs._jobs.pop(job_id, None)
            app_module.history.delete(job_id)

    def test_free_generate_allows_no_image_and_preserves_prompt(self):
        submissions = []

        class FakeThread:
            def __init__(self, target=None, args=(), daemon=None):
                self.target = target
                self.args = args
                self.daemon = daemon

            def start(self):
                submissions.append(self.args)

        with patch("app.threading.Thread", FakeThread):
            resp = self.client.post(
                "/api/generate",
                json={
                    "mode": "free",
                    "prompts": ["A blue glass sculpture on a pedestal"],
                    "provider": "t8star",
                    "platform": "ozon",
                    "lang": "ru",
                    "product_name": "This must not be added",
                    "ratio": "3:4",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(submissions), 1)
        args = submissions[0]
        self.assertEqual(args[1], ["A blue glass sculpture on a pedestal"])
        self.assertEqual(args[2], "")
        self.assertEqual(args[3], [])
        self.assertEqual(args[-1], "")
        job_id = resp.json["job_id"]
        detail = self.client.get(f"/api/history/{job_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json["product_name"], "")
        self.assertEqual(detail.json["platform"], "")
        self.assertEqual(detail.json["lang"], "")
        app_module.jobs._jobs.pop(job_id, None)
        app_module.history.delete(job_id)

    def test_free_generate_persists_free_prompt_and_count_for_history_restore(self):
        with patch("app.threading.Thread") as thread_cls:
            resp = self.client.post(
                "/api/generate",
                json={
                    "mode": "free",
                    "prompts": ["A blue glass sculpture"],
                    "free_prompt": "A blue glass sculpture",
                    "free_image_count": 3,
                    "provider": "t8star",
                },
            )

        self.assertEqual(resp.status_code, 200)
        job_id = resp.json["job_id"]
        self.addCleanup(lambda: app_module.history.delete(job_id))
        detail = self.client.get(f"/api/history/{job_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json["free_prompt"], "A blue glass sculpture")
        self.assertEqual(detail.json["free_image_count"], 3)
        item = next(x for x in self.client.get("/api/history").json["items"] if x["job_id"] == job_id)
        self.assertEqual(item["mode"], "free")
        self.assertEqual(item["free_prompt"], "A blue glass sculpture")
        self.assertEqual(item["free_image_count"], 3)
        thread_cls.assert_called_once()

    def test_synvow_generate_uses_configured_base_url(self):
        captured = {}

        def fake_upload(api_key, image_b64, base_url=None):
            captured.setdefault("upload_base_urls", []).append(base_url)
            return "https://cdn.example.test/ref.webp"

        def fake_submit(image_b64, prompt, api_key, model=None, size="1024x1360",
                        base_url=None, image_b64_list=None, image_urls=None):
            captured["submit_base_url"] = base_url
            captured["image_urls"] = image_urls
            return {"success": True, "b64": "eA=="}

        with patch("services.synvow._upload_image", fake_upload), patch("app.synvow_submit", fake_submit):
            resp = self.client.post(
                "/api/generate",
                json={
                    "base64": "iVBORw0KGgo_primary",
                    "base64_list": ["iVBORw0KGgo_primary", "/9j/second"],
                    "prompts": ["prompt"],
                    "provider": "synvow",
                },
            )
            deadline = time.time() + 2
            while "submit_base_url" not in captured and time.time() < deadline:
                time.sleep(0.02)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(captured["submit_base_url"], app_module.config.SYNVOW_BASE_URL)
        self.assertTrue(captured["upload_base_urls"])
        self.assertEqual(set(captured["upload_base_urls"]), {app_module.config.SYNVOW_BASE_URL})
        self.assertEqual(captured["image_urls"], ["https://cdn.example.test/ref.webp", "https://cdn.example.test/ref.webp"])

    def test_generate_rejects_too_many_prompts(self):
        resp = self.client.post(
            "/api/generate",
            json={
                "base64": "iVBORw0KGgo_primary",
                "prompts": [f"提示词{i}" for i in range(app_module.MAX_GENERATE_PROMPTS + 1)],
                "provider": "t8star",
            },
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("最多生成", resp.json["error"])

    def test_listing_endpoint(self):
        with patch(
            "app.doubao_cp_generate_listing",
            return_value={
                "zh": {"title": "", "description": "中文描述", "search_terms": ""},
                "target": {"title": "", "description": "Target desc", "search_terms": ""},
            },
        ) as listing_mock:
            resp = self.client.post(
                "/api/listing",
                json={
                    "base64": "iVBORw0KGgoabc",
                    "platform": "ozon",
                    "lang": "ru",
                    "langLabel": "俄语",
                    "listing_keywords": "壁灯,室内壁灯",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["listing"]["zh"]["description"], "中文描述")
        self.assertEqual(listing_mock.call_args.kwargs["target_keywords"], "壁灯,室内壁灯")

    def test_upload_validates_images_and_reports_mime(self):
        buf = BytesIO()
        Image.new("RGB", (8, 8), (255, 0, 0)).save(buf, format="PNG")
        buf.seek(0)

        resp = self.client.post(
            "/api/upload",
            data={"image": (buf, "product.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json["ok"])
        self.assertEqual(resp.json["mime"], "image/png")
        self.created_files.append(os.path.join(app_module.config.UPLOAD_FOLDER, resp.json["filename"]))

        bad = self.client.post(
            "/api/upload",
            data={"image": (BytesIO(b"not image"), "bad.txt")},
            content_type="multipart/form-data",
        )
        self.assertEqual(bad.status_code, 400)

    def test_stitch_local_generated_images(self):
        path_a = os.path.join(app_module.GENERATED_FOLDER, "unit_a.png")
        path_b = os.path.join(app_module.GENERATED_FOLDER, "unit_b.png")
        Image.new("RGB", (10, 10), (255, 0, 0)).save(path_a)
        Image.new("RGB", (10, 20), (0, 255, 0)).save(path_b)
        self.created_files.extend([path_a, path_b])

        resp = self.client.post("/api/stitch", json={"filenames": ["unit_a.png", "unit_b.png"]})
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json["ok"])
        out_name = resp.json["stitched_url"].rsplit("/", 1)[-1]
        self.created_files.append(os.path.join(app_module.GENERATED_FOLDER, out_name))

    def test_history_endpoints_and_status_fallback(self):
        job_id = "unit_history_job"
        other_job_id = "unit_history_other_job"
        self.addCleanup(lambda: app_module.history.delete(job_id))
        self.addCleanup(lambda: app_module.history.delete(other_job_id))
        now = time.time()
        app_module.history.upsert(job_id, {
            "status": "done",
            "results": [{"success": True, "url": "/generated/unit_history.png"}],
            "done": 1,
            "failed": 0,
            "total": 1,
            "provider": "synvow",
            "mode": "set",
            "product_name": "Unit Product",
            "platform": "shopee",
            "platform_label": "Shopee",
            "country": "MY",
            "country_label": "马来西亚",
            "lang": "en",
            "lang_label": "英语",
            "created_at": now,
            "completed_at": now,
        })
        app_module.history.upsert(other_job_id, {
            "status": "generating",
            "results": [None],
            "done": 0,
            "failed": 0,
            "total": 1,
            "provider": "synvow",
            "mode": "set",
            "product_name": "Other Product",
            "platform": "ozon",
            "platform_label": "Ozon",
            "country": "RU",
            "country_label": "俄罗斯",
            "lang": "ru",
            "lang_label": "俄语",
            "prompts": ["unit-filter-backpack-42 lifestyle"],
            "created_at": now - 86400 * 3,
        })

        status = self.client.get(f"/api/status/{job_id}")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.json["done"], 1)
        self.assertEqual(status.json["lang_label"], "英语")
        self.assertIn("prompts", status.json)

        listing = self.client.get("/api/history")
        self.assertEqual(listing.status_code, 200)
        item = next(item for item in listing.json["items"] if item["job_id"] == job_id)
        self.assertEqual(item["platform_label"], "Shopee")
        self.assertEqual(item["country_label"], "马来西亚")
        self.assertEqual(item["lang_label"], "英语")

        filtered = self.client.get("/api/history?product_name=Unit&target=英语&status=done")
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual([item["job_id"] for item in filtered.json["items"]], [job_id])

        keyword_filtered = self.client.get("/api/history?keyword=unit-filter-backpack-42")
        self.assertEqual(keyword_filtered.status_code, 200)
        self.assertEqual([item["job_id"] for item in keyword_filtered.json["items"]], [other_job_id])

        date_filtered = self.client.get(
            f"/api/history?created_from={time.strftime('%Y-%m-%d', time.localtime(now - 86400))}"
        )
        self.assertEqual(date_filtered.status_code, 200)
        self.assertIn(job_id, [item["job_id"] for item in date_filtered.json["items"]])
        self.assertNotIn(other_job_id, [item["job_id"] for item in date_filtered.json["items"]])

        detail = self.client.get(f"/api/history/{job_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json["product_name"], "Unit Product")

        deleted = self.client.delete(f"/api/history/{job_id}")
        self.assertEqual(deleted.status_code, 200)
        self.assertTrue(deleted.json["ok"])
        self.client.delete(f"/api/history/{other_job_id}")

    def test_storage_list_download_and_delete(self):
        path = os.path.join(app_module.GENERATED_FOLDER, "unit_storage.png")
        Image.new("RGB", (6, 6), (0, 0, 255)).save(path)
        self.created_files.append(path)

        stats = self.client.get("/api/storage")
        self.assertEqual(stats.status_code, 200)
        self.assertIn("generated", stats.json)

        files = self.client.get("/api/storage/generated")
        self.assertEqual(files.status_code, 200)
        self.assertTrue(any(item["name"] == "unit_storage.png" for item in files.json["items"]))

        packed = self.client.post(
            "/api/storage/download",
            json={"area": "generated", "filenames": ["unit_storage.png"]},
        )
        self.assertEqual(packed.status_code, 200)
        self.assertTrue(packed.json["download_url"].endswith(".zip"))
        zip_name = packed.json["download_url"].rsplit("/", 1)[-1]
        self.created_files.append(os.path.join(app_module.STORAGE_ZIP_FOLDER, zip_name))

        deleted = self.client.delete(
            "/api/storage/generated",
            json={"filenames": ["unit_storage.png"]},
        )
        self.assertEqual(deleted.status_code, 200)
        self.assertIn("unit_storage.png", deleted.json["deleted"])
        self.created_files.remove(path)


if __name__ == "__main__":
    unittest.main()
