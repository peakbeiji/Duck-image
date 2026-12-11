import importlib
import inspect
import json
import os
import tempfile
import unittest
import uuid
from unittest.mock import Mock, patch

import app as app_module
import professional_routes
from PIL import Image


def _load_professional_functions():
    try:
        design_plan = importlib.import_module("services.professional_design_plan")
    except ModuleNotFoundError as exc:
        raise unittest.SkipTest("services.professional_design_plan is not implemented yet") from exc

    try:
        prompt_builder = importlib.import_module("services.professional_prompt_builder")
    except ModuleNotFoundError:
        prompt_builder = design_plan

    required = {
        "parse_design_plan": getattr(design_plan, "parse_design_plan", None),
        "normalize_design_plan": getattr(design_plan, "normalize_design_plan", None),
        "build_generation_prompts_from_plan": getattr(
            prompt_builder,
            "build_generation_prompts_from_plan",
            getattr(design_plan, "build_generation_prompts_from_plan", None),
        ),
    }
    missing = [name for name, func in required.items() if not callable(func)]
    if missing:
        raise unittest.SkipTest(f"professional service functions missing: {', '.join(missing)}")
    return required


def _call_with_supported_kwargs(func, **kwargs):
    signature = inspect.signature(func)
    if any(param.kind == inspect.Parameter.VAR_KEYWORD for param in signature.parameters.values()):
        return func(**kwargs)
    supported = {key: value for key, value in kwargs.items() if key in signature.parameters}
    return func(**supported)


def _sample_design_plan():
    return {
        "design_specs": "Clean marketplace set, consistent soft light.",
        "is_complex_product": True,
        "design_feature_anchoring": "Keep exact shape, ports, logo, material, color, and proportions.",
        "images": [
            {
                "title": "Main",
                "image_type": "main",
                "description": "Hero product view.",
                "design_content": "Center the product on a clean background.",
                "text_content": {"headline": "Wireless Headphones", "subtitle": "Long battery", "body": ""},
            },
            {
                "title": "Scene",
                "image_type": "scene",
                "description": "Lifestyle usage.",
                "design_content": "Show the product in a premium desk scene.",
                "text_content": {"headline": "Work Anywhere", "subtitle": "", "body": ""},
            },
        ],
    }


def _text_content_is_empty(value):
    if value in (None, "", {}, []):
        return True
    if isinstance(value, dict):
        return all(not str(item or "").strip() for item in value.values())
    return False


class ProfessionalDesignPlanTests(unittest.TestCase):
    def setUp(self):
        funcs = _load_professional_functions()
        self.parse_design_plan = funcs["parse_design_plan"]
        self.normalize_design_plan = funcs["normalize_design_plan"]
        self.build_generation_prompts_from_plan = funcs["build_generation_prompts_from_plan"]

    def test_parse_design_plan_accepts_plain_json(self):
        raw = json.dumps(_sample_design_plan())
        plan = self.parse_design_plan(raw)
        self.assertEqual(plan["design_specs"], "Clean marketplace set, consistent soft light.")
        self.assertEqual(len(plan["images"]), 2)

    def test_parse_design_plan_accepts_markdown_wrapped_json(self):
        raw = "```json\n" + json.dumps(_sample_design_plan()) + "\n```"
        plan = self.parse_design_plan(raw)
        self.assertTrue(plan["is_complex_product"])
        self.assertEqual(plan["images"][0]["design_content"], "Center the product on a clean background.")

    def test_parse_design_plan_rejects_invalid_json(self):
        with self.assertRaises(ValueError):
            self.parse_design_plan("not json and not a design plan")

    def test_normalize_design_plan_fills_minimum_fields_and_image_count(self):
        plan = {"images": [{"design_content": "Single minimum design."}]}
        normalized = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=plan,
            image_count=3,
            text_enabled=True,
        )

        self.assertIsInstance(normalized.get("design_specs"), str)
        self.assertTrue(normalized["design_specs"].strip())
        self.assertEqual(len(normalized["images"]), 3)
        for image in normalized["images"]:
            self.assertTrue(str(image.get("design_content", "")).strip())

    def test_normalize_design_plan_text_disabled_clears_text_content(self):
        plan = _sample_design_plan()
        normalized = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=plan,
            image_count=2,
            text_enabled=False,
        )

        self.assertEqual(len(normalized["images"]), 2)
        for image in normalized["images"]:
            self.assertTrue(_text_content_is_empty(image.get("text_content")))

    def test_build_generation_prompts_from_plan_contains_required_constraints(self):
        plan = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=_sample_design_plan(),
            image_count=2,
            text_enabled=True,
        )
        prompts = _call_with_supported_kwargs(
            self.build_generation_prompts_from_plan,
            plan=plan,
            ratio="3:4",
            size="1024x1360",
            product_name="Wireless Headphones",
            platform="tmall",
            lang="en",
            text_enabled=True,
        )

        self.assertEqual(len(prompts), 2)
        combined = "\n".join(prompts)
        self.assertTrue(any(term in combined for term in ("product restoration", "reference image", "产品还原", "参考图")))
        self.assertTrue(any(term in combined for term in ("Markdown", "JSON", "hex", "字段名")))
        self.assertIn("Wireless Headphones", combined)

    def test_build_generation_prompts_text_disabled_does_not_expand_copy(self):
        plan = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=_sample_design_plan(),
            image_count=2,
            text_enabled=False,
        )
        prompts = _call_with_supported_kwargs(
            self.build_generation_prompts_from_plan,
            plan=plan,
            ratio="3:4",
            size="1024x1360",
            product_name="Wireless Headphones",
            platform="tmall",
            lang="en",
            text_enabled=False,
        )

        self.assertEqual(len(prompts), 2)
        combined = "\n".join(prompts)
        self.assertIn("不新增营销文案", combined)
        self.assertIn("商品本体", combined)
        self.assertNotIn("禁止中文", combined)
        self.assertNotIn("非中文", combined)
        self.assertNotIn("no Chinese", combined)

    def test_schema_responsibility_fields_are_normalized_and_used(self):
        plan = _sample_design_plan()
        plan["images"][0].update({
            "primary_message": "Show the real LED count visible from product materials.",
            "evidence_source": "User input and visible product label.",
            "must_not_claim": ["medical effect", "certified waterproof"],
        })
        normalized = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=plan,
            image_count=2,
            text_enabled=True,
        )

        first = normalized["images"][0]
        self.assertEqual(first["primary_message"], "Show the real LED count visible from product materials.")
        self.assertEqual(first["evidence_source"], "User input and visible product label.")
        self.assertEqual(first["must_not_claim"], ["medical effect", "certified waterproof"])

        prompts = _call_with_supported_kwargs(
            self.build_generation_prompts_from_plan,
            plan=normalized,
            ratio="3:4",
            size="1024x1360",
            product_name="UV Lamp",
            platform="wildberries",
            lang="俄语",
            text_enabled=True,
        )

        combined = "\n".join(prompts)
        self.assertIn("【本图信息职责】", combined)
        self.assertIn("Show the real LED count", combined)
        self.assertIn("User input and visible product label", combined)
        self.assertIn("medical effect", combined)
        self.assertIn("统一使用目标语言「俄语」", combined)
        self.assertIn("语义稿", combined)

    def test_design_plan_prompt_keeps_operator_report_chinese(self):
        module = importlib.import_module("services.professional_design_plan")
        prompt = module.build_design_plan_system_prompt(
            ratio="3:4",
            platform="Wildberries",
            lang="俄语",
            product_name="吊灯",
            image_count=3,
            type_counts={"主图": 1, "卖点图": 1, "场景图": 1},
            text_enabled=True,
            extra_info="自然材质",
        )

        self.assertIn("简体中文", prompt)
        self.assertIn("中文运营人员", prompt)
        self.assertIn("text_content 使用目标语言「俄语」", prompt)
        self.assertIn("目标语言只用于最终画面可见文字", prompt)

    def test_detail_mode_design_plan_prompt_uses_detail_segments_only(self):
        module = importlib.import_module("services.professional_design_plan")
        prompt = module.build_design_plan_system_prompt(
            ratio="9:16",
            platform="Ozon",
            lang="俄语",
            mode="detail",
            product_name="吊灯",
            image_count=2,
            type_counts={"主图": 1, "卖点图": 1},
            text_enabled=True,
        )

        self.assertIn('"title": "详情页上半段"', prompt)
        self.assertIn('"image_type": "detail"', prompt)
        self.assertIn('"detail_modules"', prompt)
        self.assertIn("第 1 张 title 填写「详情页上半段」", prompt)
        self.assertIn("第 2 张 title 填写「详情页下半段」", prompt)
        self.assertIn("每张 9:16 分段都必须规划为纵向详情页版式", prompt)
        self.assertIn("首屏海报区、核心卖点区、场景价值区", prompt)
        self.assertNotIn("main/selling_point/scene", prompt)
        self.assertNotIn("- 主图", prompt)
        self.assertNotIn("- 卖点图", prompt)
        self.assertNotIn("- 场景图", prompt)

    def test_background_strategy_is_chinese_positive_reference_guidance(self):
        plan = {
            "design_specs": "统一高级电商视觉，强调真实光影和品牌色块。",
            "images": [{
                "title": "详情页上半段",
                "image_type": "detail",
                "description": "开场价值说明",
                "design_content": "产品置于有材质层次的展示场景中。",
                "text_content": {"headline": "Premium Light", "subtitle": "", "body": ""},
            }],
        }
        normalized = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=plan,
            image_count=1,
            text_enabled=True,
        )
        prompts = _call_with_supported_kwargs(
            self.build_generation_prompts_from_plan,
            plan=normalized,
            ratio="9:16",
            size="1024x1792",
            product_name="吊灯",
            platform="Ozon",
            lang="俄语",
            text_enabled=True,
        )

        combined = "\n".join(prompts)
        self.assertIn("背景策略：参考图仅用于锁定产品主体、结构、材质、颜色、比例和关键细节", normalized["design_specs"])
        self.assertIn("最终背景根据整体设计规范和本图场景规划生成", combined)
        self.assertIn("专业视觉方向", combined)
        self.assertNotIn("Professional " + "background strategy", combined)
        self.assertNotIn("Professional " + "visual direction", combined)
        self.assertNotIn("Detail " + "page segment", combined)

    def test_detail_generation_prompts_show_upper_and_lower_segments(self):
        plan = {
            "design_specs": "详情页统一视觉。",
            "images": [
                {
                    "title": "详情页上半段",
                    "image_type": "detail",
                    "description": "开场视觉",
                    "design_content": "展示产品价值和核心卖点。",
                    "text_content": {"headline": "", "subtitle": "", "body": ""},
                },
                {
                    "title": "详情页下半段",
                    "image_type": "detail",
                    "description": "细节说明",
                    "design_content": "展示细节、参数和使用场景。",
                    "text_content": {"headline": "", "subtitle": "", "body": ""},
                },
            ],
        }
        prompts = _call_with_supported_kwargs(
            self.build_generation_prompts_from_plan,
            plan=plan,
            ratio="9:16",
            size="1024x1792",
            product_name="吊灯",
            platform="Ozon",
            lang="俄语",
            text_enabled=True,
        )

        self.assertEqual(len(prompts), 2)
        self.assertIn("详情页分段：详情页上半段", prompts[0])
        self.assertIn("【详情页长图版式】", prompts[0])
        self.assertIn("自上而下拆成至少 3 个清晰模块", prompts[0])
        self.assertIn("模块1", prompts[0])
        self.assertIn("首屏海报区", prompts[0])
        self.assertIn("模块2", prompts[0])
        self.assertIn("核心卖点区", prompts[0])
        self.assertIn("模块3", prompts[0])
        self.assertIn("场景价值区", prompts[0])
        self.assertIn("标题：详情页上半段", prompts[0])
        self.assertIn("类型：detail", prompts[0])
        self.assertIn("详情页分段：详情页下半段", prompts[1])
        self.assertIn("模块4", prompts[1])
        self.assertIn("细节解析区", prompts[1])
        self.assertIn("模块5", prompts[1])
        self.assertIn("参数尺寸区", prompts[1])
        self.assertIn("模块6", prompts[1])
        self.assertIn("场景收束区", prompts[1])
        self.assertIn("标题：详情页下半段", prompts[1])
        self.assertIn("类型：detail", prompts[1])

    def test_detail_mode_normalization_overrides_model_set_types(self):
        plan = {
            "design_specs": "详情页统一视觉。",
            "images": [
                {"title": "主图", "image_type": "main", "design_content": "开场视觉。"},
                {"title": "卖点图", "image_type": "selling_point", "design_content": "细节参数。"},
            ],
        }
        normalized = _call_with_supported_kwargs(
            self.normalize_design_plan,
            plan=plan,
            image_count=2,
            type_counts={"主图": 1, "卖点图": 1},
            text_enabled=True,
            mode="detail",
        )

        self.assertEqual([img["image_type"] for img in normalized["images"]], ["detail", "detail"])
        self.assertEqual(normalized["images"][0]["title"], "详情页上半段")
        self.assertEqual(normalized["images"][1]["title"], "详情页下半段")
        self.assertEqual(len(normalized["images"][0]["detail_modules"]), 3)
        self.assertEqual(len(normalized["images"][1]["detail_modules"]), 3)


class ProfessionalCopyCheckTests(unittest.TestCase):
    def setUp(self):
        try:
            module = importlib.import_module("services.professional_copy_check")
        except ModuleNotFoundError as exc:
            raise unittest.SkipTest("services.professional_copy_check is not implemented yet") from exc
        self.check_professional_copy = module.check_professional_copy

    def test_copy_check_reports_text_language_claim_and_prompt_pollution(self):
        plan = _sample_design_plan()
        plan["images"][0]["text_content"]["headline"] = '{"headline": "超强 waterproof #fff"}'
        plan["images"][0]["must_not_claim"] = ["waterproof"]
        plan["images"][0]["primary_message"] = "waterproof everyday use"

        report = self.check_professional_copy(
            design_plan=plan,
            prompts=['Use text_content.headline exactly, no JSON block.'],
            lang="ru",
            lang_label="Russian",
            text_enabled=True,
        )

        codes = {issue["code"] for issue in report["issues"]}
        self.assertFalse(report["ok"])
        self.assertIn("text_content_field_pollution", codes)
        self.assertIn("text_content_style_token_pollution", codes)
        self.assertIn("target_language_cjk_mixed", codes)
        self.assertIn("must_not_claim_in_positive_copy", codes)
        self.assertIn("prompt_field_name_pollution", codes)
        self.assertGreaterEqual(report["warning_count"], 5)

    def test_copy_check_skips_visible_copy_language_when_text_disabled(self):
        plan = _sample_design_plan()
        plan["images"][0]["text_content"]["headline"] = "中文"

        report = self.check_professional_copy(
            design_plan=plan,
            prompts=["clean professional product prompt"],
            lang="ru",
            lang_label="Russian",
            text_enabled=False,
        )

        self.assertTrue(report["ok"])
        self.assertEqual(report["issues"], [])


class ProfessionalWriteOptionsTests(unittest.TestCase):
    def test_generate_write_options_keeps_json_example_and_user_context(self):
        module = importlib.import_module("services.professional_write_options")
        captured = {}

        class Response:
            def raise_for_status(self):
                return None

            def json(self):
                return {
                    "output": [{
                        "role": "assistant",
                        "content": [{
                            "type": "output_text",
                            "text": json.dumps({
                                "options": [
                                    {
                                        "title": "方案1",
                                        "style_name": "Natural",
                                        "platform": "Ozon",
                                        "product_name": "吊灯",
                                        "visual_style": "自然木质家居场景",
                                        "core_selling_point": "温暖氛围",
                                        "scenes": ["客厅"],
                                    },
                                    {"title": "方案2", "style_name": "Premium", "content": "高端质感方案"},
                                    {"title": "方案3", "style_name": "Detail", "content": "细节展示方案"},
                                ],
                            }, ensure_ascii=False),
                        }],
                    }]
                }

        class Session:
            trust_env = True

            def post(self, url, **kwargs):
                captured["url"] = url
                captured["kwargs"] = kwargs
                return Response()

        with patch("services.professional_write_options.requests.Session", return_value=Session()):
            options = module.generate_write_options(
                analyzer="doubao_cp",
                image_urls=["data:image/png;base64,iVBORw0KGgo="],
                api_key="key",
                base_url="https://write.example.test",
                model="write-model",
                platform="Ozon",
                lang="俄语",
                product_name="吊灯",
                extra_info="自然风格，适合客厅",
            )

        self.assertEqual(len(options), 3)
        payload = captured["kwargs"]["json"]
        system_text = payload["messages"][0]["content"]
        user_text = payload["messages"][1]["content"][-1]["text"]
        combined = system_text + "\n" + user_text
        self.assertIn('"options"', system_text)
        self.assertIn("Simplified Chinese", system_text)
        self.assertIn("简体中文", user_text)
        self.assertIn("目标语言只作为最终画面文字语言说明", user_text)
        self.assertIn("Ozon", combined)
        self.assertIn("俄语", combined)
        self.assertIn("吊灯", combined)
        self.assertIn("自然风格，适合客厅", combined)


class ProfessionalEndpointRegressionTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self._history_tmp = tempfile.TemporaryDirectory()
        self._professional_history_module = importlib.import_module("services.professional_history")
        self._professional_jobs_module = importlib.import_module("services.professional_jobs")
        self._old_professional_history_path = self._professional_history_module.professional_history.path
        self._professional_history_module.professional_history.path = os.path.join(
            self._history_tmp.name,
            "professional_jobs.json",
        )
        self._professional_history_module.professional_history.clear()
        with self._professional_jobs_module.professional_jobs._lock:
            self._professional_jobs_module.professional_jobs._jobs.clear()

    def tearDown(self):
        self._professional_history_module.professional_history.clear()
        self._professional_history_module.professional_history.path = self._old_professional_history_path
        with self._professional_jobs_module.professional_jobs._lock:
            self._professional_jobs_module.professional_jobs._jobs.clear()
        self._history_tmp.cleanup()

    def test_professional_design_plan_endpoint_uses_professional_backend_only(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/design-plan" not in routes:
            self.skipTest("/api/professional/design-plan is not registered yet")

        analyze_design_plan = Mock(return_value=_sample_design_plan())
        backend = {
            "name": "doubao_cp",
            "analyze_design_plan": analyze_design_plan,
            "api_key": "professional-key",
            "base_url": "https://professional.example.test",
            "model": "professional-model",
        }

        with patch("professional_routes._professional_backend", return_value=backend):
            resp = self.client.post(
                "/api/professional/design-plan",
                json={
                    "base64": "iVBORw0KGgo=",
                    "analyzer": "doubao_cp",
                    "ratio": "3:4",
                    "platform": "tmall",
                    "lang": "en",
                    "product_name": "Wireless Headphones",
                    "image_count": 2,
                    "text_enabled": False,
                    "extra_info": "Premium desk scene",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "doubao_cp")
        self.assertEqual(resp.json["design_plan"]["design_specs"], _sample_design_plan()["design_specs"])
        analyze_design_plan.assert_called_once()
        call_kwargs = analyze_design_plan.call_args.kwargs
        self.assertEqual(call_kwargs["api_key"], "professional-key")
        self.assertEqual(call_kwargs["model"], "professional-model")
        self.assertEqual(call_kwargs["image_count"], 2)
        self.assertFalse(call_kwargs["text_enabled"])

    def test_professional_design_plan_endpoint_rejects_removed_analyzer(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/design-plan" not in routes:
            self.skipTest("/api/professional/design-plan is not registered yet")

        resp = self.client.post(
            "/api/professional/design-plan",
            json={"base64": "iVBORw0KGgo=", "analyzer": "mimo"},
        )

        self.assertEqual(resp.status_code, 400)

    def test_professional_design_plan_endpoint_accepts_doubao_cp_backend(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/design-plan" not in routes:
            self.skipTest("/api/professional/design-plan is not registered yet")

        with patch("services.professional_doubao_cp.analyze_design_plan", return_value=_sample_design_plan()) as mocked:
            resp = self.client.post(
                "/api/professional/design-plan",
                json={
                    "base64": "iVBORw0KGgo=",
                    "analyzer": "doubao_cp",
                    "ratio": "3:4",
                    "platform": "ozon",
                    "lang": "ru",
                    "product_name": "Wall Clock",
                    "image_count": 1,
                    "text_enabled": True,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "doubao_cp")
        mocked.assert_called_once()
        self.assertEqual(mocked.call_args.kwargs["model"], app_module.config.DOUBAO_CP_MODEL)
        self.assertEqual(mocked.call_args.kwargs["base_url"], app_module.config.DOUBAO_CP_BASE_URL)

    def test_professional_design_plan_endpoint_accepts_superbaiss_llm_backend(self):
        with patch("services.professional_doubao_cp.analyze_design_plan", return_value=_sample_design_plan()) as mocked:
            resp = self.client.post(
                "/api/professional/design-plan",
                json={
                    "base64": "iVBORw0KGgo=",
                    "analyzer": "superbaiss_llm",
                    "ratio": "3:4",
                    "platform": "ozon",
                    "lang": "ru",
                    "image_count": 1,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "superbaiss_llm")
        self.assertEqual(mocked.call_args.kwargs["model"], app_module.config.SUPERBAISS_LLM_MODEL)
        self.assertEqual(mocked.call_args.kwargs["base_url"], app_module.config.SUPERBAISS_LLM_BASE_URL)

    def test_professional_prompts_endpoint_patches_professional_builder(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/prompts" not in routes:
            self.skipTest("/api/professional/prompts is not registered yet")

        with patch(
            "services.professional_prompt_builder.build_generation_prompts_from_plan",
            return_value=["professional no text prompt A", "professional no text prompt B"],
        ) as build_prompts:
            resp = self.client.post(
                "/api/professional/prompts",
                json={
                    "design_plan": _sample_design_plan(),
                    "ratio": "3:4",
                    "size": "1024x1360",
                    "platform": "tmall",
                    "lang": "en",
                    "product_name": "Wireless Headphones",
                    "text_enabled": False,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["prompts"], ["professional no text prompt A", "professional no text prompt B"])
        self.assertEqual(resp.json["design_plan"]["design_specs"], _sample_design_plan()["design_specs"])
        build_prompts.assert_called_once()
        self.assertFalse(build_prompts.call_args.kwargs["text_enabled"])
        self.assertTrue(any("text" in prompt.lower() or "文字" in prompt for prompt in resp.json["prompts"]))

    def test_professional_copy_check_endpoint_returns_report(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/copy-check" not in routes:
            self.skipTest("/api/professional/copy-check is not registered yet")

        plan = _sample_design_plan()
        plan["images"][0]["text_content"]["headline"] = "中文"
        resp = self.client.post(
            "/api/professional/copy-check",
            json={
                "design_plan": plan,
                "prompts": ["clean prompt"],
                "lang": "ru",
                "langLabel": "Russian",
                "text_enabled": True,
            },
        )

        self.assertEqual(resp.status_code, 200)
        self.assertFalse(resp.json["ok"])
        self.assertEqual(resp.json["warning_count"], 1)
        self.assertEqual(resp.json["issues"][0]["code"], "target_language_cjk_mixed")

    def test_professional_write_options_endpoint_uses_isolated_service(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/write-options" not in routes:
            self.skipTest("/api/professional/write-options is not registered yet")

        backend = {
            "name": "doubao_cp",
            "analyze_design_plan": Mock(),
            "api_key": "professional-write-key",
            "base_url": "https://professional-write.example.test",
            "model": "professional-write-model",
        }
        options = [
            {"title": "方案1", "style_name": "Style A", "content": "可编辑需求方案 A"},
            {"title": "方案2", "style_name": "Style B", "content": "可编辑需求方案 B"},
            {"title": "方案3", "style_name": "Style C", "content": "可编辑需求方案 C"},
        ]

        with patch("professional_routes._professional_backend", return_value=backend), patch(
            "services.professional_write_options.generate_write_options",
            return_value=options,
        ) as generate_options:
            resp = self.client.post(
                "/api/professional/write-options",
                json={
                    "base64": "iVBORw0KGgo=",
                    "analyzer": "doubao_cp",
                    "platformLabel": "Ozon",
                    "langLabel": "俄语",
                    "product_name": "吊灯",
                    "extra_info": "自然风格",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "doubao_cp")
        self.assertEqual(resp.json["options"], options)
        self.assertEqual(len(resp.json["options"]), 3)
        generate_options.assert_called_once()
        call_kwargs = generate_options.call_args.kwargs
        self.assertEqual(call_kwargs["api_key"], "professional-write-key")
        self.assertEqual(call_kwargs["model"], "professional-write-model")
        self.assertEqual(call_kwargs["platform"], "Ozon")
        self.assertIn("product_name", call_kwargs)
        self.assertIn("extra_info", call_kwargs)
        self.assertTrue(call_kwargs["product_name"])
        self.assertTrue(call_kwargs["extra_info"])
        self.assertEqual(call_kwargs["lang"], "俄语")

    def test_professional_write_options_endpoint_accepts_doubao_cp_backend(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/write-options" not in routes:
            self.skipTest("/api/professional/write-options is not registered yet")

        options = [{"title": "Plan 1", "style_name": "Plan 1", "content": "CP plan"}]
        with patch(
            "services.professional_write_options.generate_write_options",
            return_value=options,
        ) as generate_options:
            resp = self.client.post(
                "/api/professional/write-options",
                json={
                    "base64": "iVBORw0KGgo=",
                    "analyzer": "doubao_cp",
                    "platformLabel": "Ozon",
                    "langLabel": "Russian",
                    "product_name": "Wall Clock",
                    "extra_info": "Natural style",
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "doubao_cp")
        call_kwargs = generate_options.call_args.kwargs
        self.assertEqual(call_kwargs["analyzer"], "doubao_cp")
        self.assertEqual(call_kwargs["model"], app_module.config.DOUBAO_CP_MODEL)
        self.assertEqual(call_kwargs["base_url"], app_module.config.DOUBAO_CP_BASE_URL)

    def test_professional_stitch_endpoint_is_isolated(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/stitch" not in routes:
            self.skipTest("/api/professional/stitch is not registered yet")

        names = ["professional_unit_a.png", "professional_unit_b.png"]
        paths = [os.path.join(professional_routes.GENERATED_FOLDER, name) for name in names]
        try:
            Image.new("RGB", (16, 24), "red").save(paths[0])
            Image.new("RGB", (16, 24), "blue").save(paths[1])
            resp = self.client.post("/api/professional/stitch", json={"filenames": names})
            self.assertEqual(resp.status_code, 200)
            self.assertTrue(resp.json["ok"])
            self.assertTrue(resp.json["stitched_url"].startswith("/generated/professional_stitch_"))
        finally:
            for path in paths:
                if os.path.exists(path):
                    os.remove(path)

    def test_professional_routes_are_isolated_from_legacy_prompts_route(self):
        routes = {
            (rule.rule, method): rule.endpoint
            for rule in app_module.app.url_map.iter_rules()
            for method in (rule.methods - {"HEAD", "OPTIONS"})
        }

        self.assertEqual(routes.get(("/api/prompts", "POST")), "api_prompts")
        self.assertEqual(routes.get(("/api/professional/design-plan", "POST")), "professional.design_plan")
        self.assertEqual(routes.get(("/api/professional/prompts", "POST")), "professional.prompts")
        self.assertEqual(routes.get(("/api/professional/copy-check", "POST")), "professional.copy_check")
        self.assertEqual(routes.get(("/api/professional/write-options", "POST")), "professional.write_options")
        self.assertEqual(routes.get(("/api/professional/generate", "POST")), "professional.generate")
        self.assertEqual(routes.get(("/api/professional/stitch", "POST")), "professional.stitch")
        self.assertEqual(routes.get(("/api/professional/job/<job_id>", "GET")), "professional.job_status")
        self.assertEqual(routes.get(("/api/professional/history", "GET")), "professional.history_list")
        self.assertEqual(routes.get(("/api/professional/history", "DELETE")), "professional.history_clear")
        self.assertEqual(routes.get(("/api/professional/history/<job_id>", "GET")), "professional.history_detail")
        self.assertEqual(routes.get(("/api/professional/history/<job_id>", "DELETE")), "professional.history_delete")
        self.assertIs(professional_routes.professional_bp, app_module.professional_bp)

    def test_professional_generate_and_job_use_isolated_job_manager(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/generate" not in routes:
            self.skipTest("/api/professional/generate is not registered yet")

        tiny_png_b64 = "iVBORw0KGgo="
        product_name = "Unit Professional Product {0}".format(uuid.uuid4().hex[:8])
        edited_plan = _sample_design_plan()
        edited_plan["design_specs"] = "User edited professional design plan."
        edited_plan["images"][0]["design_content"] = "Use the user's edited main image composition."
        with patch("services.professional_jobs._submit_professional_generation_job", return_value=None):
            resp = self.client.post(
                "/api/professional/generate",
                json={
                    "base64": tiny_png_b64,
                    "base64_list": [tiny_png_b64],
                    "prompts": ["professional prompt"],
                    "design_plan": edited_plan,
                    "provider": "synvow",
                    "size": "1024x1360",
                    "ratio": "3:4",
                    "platform": "tmall",
                    "lang": "en",
                    "langLabel": "English",
                    "product_name": product_name,
                    "text_enabled": True,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.json["job_id"].startswith("professional_"))
        self.assertEqual(resp.json["status"], "queued")

        legacy_status = self.client.get(f"/api/status/{resp.json['job_id']}")
        self.assertEqual(legacy_status.status_code, 404)

        professional_status = self.client.get(f"/api/professional/job/{resp.json['job_id']}")
        self.assertEqual(professional_status.status_code, 200)
        self.assertEqual(professional_status.json["mode"], "professional")
        self.assertEqual(professional_status.json["total"], 1)
        self.assertEqual(professional_status.json["prompts"], ["professional prompt"])
        self.assertEqual(professional_status.json["design_plan"]["design_specs"], edited_plan["design_specs"])
        self.assertEqual(
            professional_status.json["design_plan"]["images"][0]["design_content"],
            edited_plan["images"][0]["design_content"],
        )

        history_detail = self.client.get(f"/api/professional/history/{resp.json['job_id']}")
        self.assertEqual(history_detail.status_code, 200)
        self.assertEqual(history_detail.json["product_name"], product_name)
        self.assertEqual(history_detail.json["design_plan"]["design_specs"], edited_plan["design_specs"])

        history_list = self.client.get(f"/api/professional/history?keyword={product_name}")
        self.assertEqual(history_list.status_code, 200)
        self.assertEqual([item["job_id"] for item in history_list.json["items"]], [resp.json["job_id"]])

        delete_resp = self.client.delete(f"/api/professional/history/{resp.json['job_id']}")
        self.assertEqual(delete_resp.status_code, 200)
        self.assertTrue(delete_resp.json["ok"])
        deleted_detail = self.client.get(f"/api/professional/history/{resp.json['job_id']}")
        self.assertEqual(deleted_detail.status_code, 404)

    def test_professional_generate_rejects_unknown_provider(self):
        resp = self.client.post(
            "/api/professional/generate",
            json={
                "base64": "iVBORw0KGgo=",
                "prompts": ["professional prompt"],
                "provider": "removed-provider",
            },
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("未知生图源", resp.json["error"])

    def test_professional_history_clear_isolated_from_legacy_history(self):
        routes = {rule.rule for rule in app_module.app.url_map.iter_rules()}
        if "/api/professional/history" not in routes:
            self.skipTest("/api/professional/history is not registered yet")

        tiny_png_b64 = "iVBORw0KGgo="
        product_name = "Clear Professional Product {0}".format(uuid.uuid4().hex[:8])
        with patch("services.professional_jobs._submit_professional_generation_job", return_value=None):
            resp = self.client.post(
                "/api/professional/generate",
                json={
                    "base64": tiny_png_b64,
                    "prompts": ["professional prompt"],
                    "design_plan": _sample_design_plan(),
                    "provider": "synvow",
                    "size": "1024x1360",
                    "product_name": product_name,
                },
            )

        self.assertEqual(resp.status_code, 200)
        clear_resp = self.client.delete("/api/professional/history")
        self.assertEqual(clear_resp.status_code, 200)
        self.assertTrue(clear_resp.json["ok"])
        history_list = self.client.get(f"/api/professional/history?keyword={product_name}")
        self.assertEqual(history_list.status_code, 200)
        self.assertEqual(history_list.json["items"], [])

    def test_legacy_prompts_contract_is_unchanged_by_professional_tests(self):
        with patch("app.doubao_cp_analyze", return_value=["legacy prompt"]), patch(
            "app.doubao_cp_generate_listing",
            return_value={
                "zh": {"title": "", "description": "zh desc", "search_terms": ""},
                "target": {"title": "", "description": "target desc", "search_terms": ""},
            },
        ):
            resp = self.client.post(
                "/api/prompts",
                json={
                    "base64": "iVBORw0KGgoabc",
                    "platform": "ozon",
                    "lang": "en",
                    "langLabel": "English",
                    "image_count": 1,
                    "generate_listing": True,
                },
            )

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(set(resp.json.keys()), {"prompts", "listing", "analyzer"})
        self.assertEqual(resp.json["prompts"], ["legacy prompt"])
        self.assertEqual(resp.json["listing"]["target"]["description"], "target desc")
        self.assertNotIn("design_plan", resp.json)


if __name__ == "__main__":
    unittest.main()
