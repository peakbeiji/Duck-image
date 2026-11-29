import unittest
from unittest.mock import patch

import app as app_module
import services.spu_history as spu_history_module
import services.spu_jobs as spu_jobs_module
import services.spu_prompt_builder as spu_prompt_builder_module
from services.professional_history import PROFESSIONAL_HISTORY_PATH
from services.professional_jobs import professional_jobs as professional_jobs_manager
from services.spu_history import SPU_HISTORY_PATH
from services.spu_design_plan import build_design_plan_system_prompt, normalize_spu_skus
from services.spu_prompt_builder import build_spu_prompt_groups_from_plan
from services.spu_write_options import _build_system_prompt as build_spu_write_prompt


class SpuModeEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = app_module.app.test_client()
        self.sample_b64 = (
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO6X1n0AAAAASUVORK5CYII="
        )

    def test_spu_routes_are_registered(self):
        self.assertEqual(self.client.get("/api/spu/design-plan").status_code, 405)
        self.assertEqual(self.client.get("/api/spu/prompts").status_code, 405)
        self.assertEqual(self.client.get("/api/spu/generate").status_code, 405)

    def test_spu_design_plan_endpoint_uses_spu_backend(self):
        payload = {
            "analyzer": "doubao_cp",
            "base64": self.sample_b64,
            "ratio": "3:4",
            "image_count": 1,
            "text_enabled": True,
            "product_name": "Sample Product",
            "extra_info": "sports category",
            "spu_id": "SPU-1",
            "skus": [
                {"sku_id": "one", "sku_label": "Single pack", "sku_delta": "1-pack"},
                {"sku_id": "two", "sku_label": "Pair pack", "sku_delta": "set of 2"},
            ],
            "sku_image_policy": "sku images are authoritative",
        }

        with patch("services.spu_doubao_cp.analyze_design_plan", return_value={
            "design_specs": "SPU visual strategy",
            "spu_visual_master": "shared master",
            "sku_delta_rules": "sku delta",
            "category_visual_strategy": "category strategy",
            "images": [],
        }) as mocked:
            resp = self.client.post("/api/spu/design-plan", json=payload)

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["analyzer"], "doubao_cp")
        self.assertEqual(data["design_plan"]["spu_visual_master"], "shared master")
        self.assertTrue(mocked.called)
        call_extra = mocked.call_args.kwargs["extra_info"]
        self.assertIn("sports category", call_extra)
        self.assertIn("SPU ID: SPU-1", call_extra)
        self.assertIn("Single pack", call_extra)
        self.assertIn("locked package quantity: 1", call_extra)
        self.assertIn("Pair pack", call_extra)
        self.assertIn("locked package quantity: 2", call_extra)
        self.assertIn("sku images are authoritative", call_extra)

    def test_spu_design_plan_endpoint_rejects_removed_analyzer(self):
        payload = {
            "analyzer": "mimo",
            "base64": self.sample_b64,
            "ratio": "3:4",
            "image_count": 1,
            "text_enabled": True,
            "product_name": "Sample Product",
        }

        resp = self.client.post("/api/spu/design-plan", json=payload)

        self.assertEqual(resp.status_code, 400)

    def test_spu_design_plan_endpoint_accepts_superbaiss_llm_backend(self):
        with patch("services.spu_doubao_cp.analyze_design_plan", return_value={
            "design_specs": "SPU visual strategy",
            "spu_visual_master": "shared master",
            "sku_delta_rules": "sku delta",
            "category_visual_strategy": "category strategy",
            "images": [],
        }) as mocked:
            resp = self.client.post("/api/spu/design-plan", json={
                "analyzer": "superbaiss_llm",
                "base64": self.sample_b64,
                "ratio": "3:4",
                "image_count": 1,
            })

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json["analyzer"], "superbaiss_llm")
        self.assertEqual(mocked.call_args.kwargs["model"], app_module.config.SUPERBAISS_LLM_MODEL)
        self.assertEqual(mocked.call_args.kwargs["base_url"], app_module.config.SUPERBAISS_LLM_BASE_URL)

    def test_spu_design_plan_endpoint_accepts_doubao_cp_backend(self):
        payload = {
            "analyzer": "doubao_cp",
            "base64": self.sample_b64,
            "ratio": "3:4",
            "image_count": 1,
            "text_enabled": True,
            "product_name": "Sample Product",
        }

        with patch("services.spu_doubao_cp.analyze_design_plan", return_value={
            "design_specs": "Doubao CP SPU visual strategy",
            "spu_visual_master": "shared master",
            "sku_delta_rules": "sku delta",
            "category_visual_strategy": "category strategy",
            "images": [],
        }) as mocked:
            resp = self.client.post("/api/spu/design-plan", json=payload)

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["analyzer"], "doubao_cp")
        self.assertEqual(data["design_plan"]["spu_visual_master"], "shared master")
        self.assertTrue(mocked.called)
        self.assertEqual(mocked.call_args.kwargs["model"], app_module.config.DOUBAO_CP_MODEL)
        self.assertEqual(mocked.call_args.kwargs["base_url"], app_module.config.DOUBAO_CP_BASE_URL)

    def test_spu_design_plan_prompt_states_series_constraints(self):
        prompt = build_design_plan_system_prompt(product_name="Sample Product", platform="Amazon")

        self.assertIn("这是 SPU 模式", prompt)
        self.assertIn("不要输出全平台固定模板", prompt)
        self.assertIn("spu_visual_master 必须锁定", prompt)
        self.assertIn("sku_delta_rules 必须明确只允许 SKU 本身差异变化", prompt)
        self.assertIn("参数真实性锁定", prompt)
        self.assertIn("同图型版式绑定", prompt)

    def test_spu_write_prompt_keeps_sku_reference_rules(self):
        prompt = build_spu_write_prompt(
            platform="Amazon",
            lang="English",
            product_name="Wall Clock",
            extra_info="30cm",
            spu_id="AL-599949895671",
            skus=[
                {"sku_id": "sku_1", "sku_label": "A (13 inch)", "sku_delta": "light wood face"},
                {"sku_id": "sku_2", "sku_label": "B (13 inch)", "sku_delta": "dark wood face"},
            ],
            sku_reference_note="Ungrouped angle images are SPU-level references only.",
        )

        self.assertIn("SPU-level visual master + SKU-level delta generation", prompt)
        self.assertIn("A (13 inch): light wood face", prompt)
        self.assertIn("B (13 inch): dark wood face", prompt)
        self.assertIn("Do not guess exact SKU ownership", prompt)
        self.assertIn("Ungrouped angle images are SPU-level references only.", prompt)
        self.assertIn('"layout_pairing_rules"', prompt)
        self.assertIn('"parameter_truth_lock"', prompt)
        self.assertIn("Do not convert, approximate, upscale, or replace it with another number", prompt)

    def test_spu_write_prompt_uses_category_adaptive_restoration(self):
        prompt = build_spu_write_prompt(
            platform="Amazon",
            lang="English",
            product_name="Generic Product",
            extra_info="two color variants",
            spu_id="generic_spu",
            skus=[
                {"sku_id": "sku_1", "sku_label": "SKU 1", "sku_delta": "variant one"},
                {"sku_id": "sku_2", "sku_label": "SKU 2", "sku_delta": "variant two"},
            ],
        )

        self.assertIn("category-adaptive product restoration", prompt)
        self.assertIn("core identifying features", prompt)
        for forbidden in ["clock hands", "scales", "lampshades", "chains", "handles", "buttons", "ports"]:
            self.assertNotIn(forbidden, prompt)

    def test_spu_write_options_endpoint_passes_sku_reference_metadata(self):
        payload = {
            "analyzer": "doubao_cp",
            "base64": self.sample_b64,
            "platform": "amazon",
            "platformLabel": "Amazon",
            "product_name": "Wall Clock",
            "spu_id": "AL-599949895671",
            "skus": [{"sku_id": "sku_1", "sku_label": "A (13 inch)", "sku_delta": "light wood"}],
            "sku_image_policy": "uploaded_images_are_spu_level_references_unless_explicitly_grouped",
            "sku_reference_note": "Do not infer exact SKU ownership from ungrouped angle images.",
        }

        with patch("services.spu_write_options.generate_write_options", return_value=[{
            "title": "方案1",
            "style_name": "方案1",
            "content": "SPU plan",
        }]) as mocked:
            resp = self.client.post("/api/spu/write-options", json=payload)

        self.assertEqual(resp.status_code, 200)
        kwargs = mocked.call_args.kwargs
        self.assertEqual(kwargs["spu_id"], "AL-599949895671")
        self.assertEqual(kwargs["skus"][0]["sku_label"], "A (13 inch)")
        self.assertEqual(kwargs["sku_image_policy"], "uploaded_images_are_spu_level_references_unless_explicitly_grouped")
        self.assertIn("Do not infer exact SKU ownership", kwargs["sku_reference_note"])

    def test_spu_write_options_endpoint_accepts_doubao_cp_backend(self):
        payload = {
            "analyzer": "doubao_cp",
            "base64": self.sample_b64,
            "platform": "amazon",
            "platformLabel": "Amazon",
            "product_name": "Wall Clock",
            "spu_id": "AL-599949895671",
            "skus": [{"sku_id": "sku_1", "sku_label": "A (13 inch)", "sku_delta": "light wood"}],
        }

        with patch("services.spu_write_options.generate_write_options", return_value=[{
            "title": "Plan 1",
            "style_name": "Plan 1",
            "content": "CP SPU plan",
        }]) as mocked:
            resp = self.client.post("/api/spu/write-options", json=payload)

        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.get_json()["analyzer"], "doubao_cp")
        kwargs = mocked.call_args.kwargs
        self.assertEqual(kwargs["analyzer"], "doubao_cp")
        self.assertEqual(kwargs["model"], app_module.config.DOUBAO_CP_MODEL)
        self.assertEqual(kwargs["base_url"], app_module.config.DOUBAO_CP_BASE_URL)

    def test_spu_generate_rejects_unknown_provider(self):
        resp = self.client.post(
            "/api/spu/generate",
            json={
                "base64": self.sample_b64,
                "prompts": ["spu prompt"],
                "provider": "removed-provider",
            },
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("未知生图源", resp.get_json()["error"])

    def test_spu_generate_rejects_blank_prompt_without_shifting_sku_indexes(self):
        resp = self.client.post(
            "/api/spu/generate",
            json={
                "base64": self.sample_b64,
                "prompts": ["sku one", ""],
                "provider": "synvow",
                "skus": [
                    {"sku_id": "one", "sku_label": "One", "sku_delta": "one"},
                    {"sku_id": "two", "sku_label": "Two", "sku_delta": "two"},
                ],
                "prompt_groups": [
                    {"sku_id": "one", "prompt_indexes": [0]},
                    {"sku_id": "two", "prompt_indexes": [1]},
                ],
            },
        )

        self.assertEqual(resp.status_code, 400)
        self.assertIn("提示词", resp.get_json()["error"])

    def test_spu_sku_normalization_accepts_attribute_variants(self):
        skus = normalize_spu_skus([
            {"id": "red", "attributes": {"color": "red", "size": "M"}},
            "blue / L",
        ])

        self.assertEqual(skus[0]["sku_id"], "red")
        self.assertEqual(skus[0]["sku_label"], "red / M")
        self.assertEqual(skus[0]["sku_delta"], "color: red；size: M")
        self.assertEqual(skus[1]["sku_id"], "sku_2")
        self.assertEqual(skus[1]["sku_delta"], "blue / L")

    def test_spu_sku_normalization_detects_package_quantity(self):
        skus = normalize_spu_skus([
            {"sku_id": "single", "sku_label": "A 单支装", "sku_delta": "1支装"},
            {"sku_id": "pair", "sku_label": "B two pack", "sku_delta": "set of 2"},
        ])

        self.assertEqual(skus[0]["critical_facts"]["package_quantity"], "1")
        self.assertEqual(skus[1]["critical_facts"]["package_quantity"], "2")

    def test_spu_prompts_endpoint_uses_spu_prompt_builder(self):
        plan = {
            "design_specs": "SPU visual strategy",
            "spu_visual_master": "shared master",
            "sku_delta_rules": "sku delta",
            "category_visual_strategy": "category strategy",
            "images": [{"title": "SKU 1", "image_type": "main", "design_content": "Keep it consistent."}],
        }

        with patch("services.spu_prompt_builder.build_generation_prompts_from_plan", return_value=["prompt A"]) as mocked:
            resp = self.client.post("/api/spu/prompts", json={
                "design_plan": plan,
                "ratio": "3:4",
                "size": "1024x1360",
                "model": "gpt-image-2",
                "text_enabled": True,
                "product_name": "Sample Product",
                "platform": "amazon",
                "lang": "en",
                "mode": "spu",
            })

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["prompts"], ["prompt A"])
        self.assertTrue(mocked.called)

    def test_spu_prompts_endpoint_builds_sku_groups(self):
        plan = {
            "design_specs": "Use one adaptive SPU visual system.",
            "spu_visual_master": "same background, camera, lighting, scale",
            "sku_delta_rules": "only color and size may change",
            "category_visual_strategy": "category-specific display strategy",
            "images": [
                {"title": "Main", "image_type": "main", "design_content": "same composition"},
                {"title": "Scene", "image_type": "scene", "design_content": "same scene"},
            ],
        }
        skus = [
            {"sku_id": "red_m", "sku_label": "Red / M", "sku_delta": "red color, M size"},
            {"sku_id": "blue_l", "sku_label": "Blue / L", "sku_delta": "blue color, L size"},
        ]

        resp = self.client.post("/api/spu/prompts", json={
            "design_plan": plan,
            "skus": skus,
            "ratio": "3:4",
            "size": "1024x1360",
            "product_name": "Sample Product",
            "platform": "amazon",
            "lang": "en",
            "extra_info": "AI write option: premium sports retail system",
        })

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(len(data["prompts"]), 4)
        self.assertEqual(data["spu_context"]["sku_count"], 2)
        self.assertEqual(data["spu_context"]["image_count_per_sku"], 2)
        self.assertEqual(data["prompt_groups"][0]["sku_id"], "red_m")
        self.assertIn("[SPU VISUAL MASTER]", data["prompts"][0])
        self.assertIn("[LAYOUT SLOT LOCK] slot 1", data["prompts"][0])
        self.assertIn("[LAYOUT SLOT LOCK] slot 1", data["prompts"][2])
        self.assertIn("[LAYOUT SLOT LOCK] slot 2", data["prompts"][1])
        self.assertIn("[LAYOUT SLOT LOCK] slot 2", data["prompts"][3])
        self.assertIn("[REFERENCE ROLE SEPARATION]", data["prompts"][0])
        self.assertIn("not automatically a layout template", data["prompts"][0])
        self.assertIn("参数真实性锁定", data["prompts"][0])
        self.assertIn("不得自动换算", data["prompts"][0])
        self.assertIn("current SKU: Red / M", data["prompts"][0])
        self.assertIn("[CURRENT SKU PROMPT SET]", data["prompts"][0])
        self.assertIn("[SKU CONTENT LOCK]", data["prompts"][0])
        self.assertIn("[USER / AI WRITE OPTION] AI write option: premium sports retail system", data["prompts"][0])
        self.assertIn("高转化电商设计方向", data["prompts"][0])
        self.assertIn("图型高转化强化", data["prompts"][0])
        self.assertIn("首屏吸引力", data["prompts"][0])
        self.assertIn("真实使用语境", data["prompts"][1])
        self.assertIn("same background, camera, lighting, scale", data["prompts"][2])
        self.assertEqual(data["spu_context"]["layout_slots"][0]["title"], "Main")

    def test_spu_prompt_group_builder_keeps_one_master_across_skus(self):
        plan = {
            "design_specs": "One series look.",
            "spu_visual_master": "fixed marble surface and left soft light",
            "sku_delta_rules": "only SKU material color changes",
            "category_visual_strategy": "jewelry macro strategy",
            "images": [{"title": "Main", "image_type": "main", "design_content": "center product"}],
        }

        batch = build_spu_prompt_groups_from_plan(
            plan,
            [
                {"sku_id": "gold", "attributes": {"color": "gold"}, "sku_delta": "gold finish"},
                {"sku_id": "silver", "attributes": {"color": "silver"}, "sku_delta": "silver finish"},
            ],
        )

        self.assertEqual(batch["spu_context"]["total_prompt_count"], 2)
        self.assertEqual(len(batch["prompt_groups"]), 2)
        self.assertIn("fixed marble surface and left soft light", batch["prompts"][0])
        self.assertIn("fixed marble surface and left soft light", batch["prompts"][1])
        self.assertIn("current SKU: gold", batch["prompts"][0])
        self.assertIn("current SKU: silver", batch["prompts"][1])
        self.assertIn("[LAYOUT SLOT LOCK] slot 1", batch["prompts"][0])
        self.assertIn("[LAYOUT SLOT LOCK] slot 1", batch["prompts"][1])
        self.assertIn("Only the current SKU's own product appearance", batch["prompts"][0])
        self.assertIn("[CURRENT SKU PROMPT SET]", batch["prompts"][0])
        self.assertIn("参数真实性锁定", batch["prompts"][0])
        self.assertIn("【品类自适应产品还原】", batch["prompts"][0])
        self.assertIn("核心可识别特征", batch["prompts"][0])

    def test_spu_prompt_group_builder_carries_spu_reference_policy(self):
        plan = {
            "design_specs": "One series look.",
            "spu_visual_master": "fixed marble surface and left soft light",
            "sku_delta_rules": "only SKU material color changes",
            "category_visual_strategy": "jewelry macro strategy",
            "images": [{"title": "Main", "image_type": "main", "design_content": "center product"}],
        }

        batch = build_spu_prompt_groups_from_plan(
            plan,
            [{"sku_id": "gold", "sku_label": "Gold", "sku_delta": "gold finish"}],
            spu_id="spu-123",
            sku_image_policy="uploaded_images_are_spu_level_references_unless_explicitly_grouped",
            sku_reference_note="Do not guess exact SKU ownership for ungrouped multi-angle images.",
        )

        self.assertEqual(batch["spu_context"]["spu_id"], "spu-123")
        self.assertEqual(
            batch["spu_context"]["sku_image_policy"],
            "uploaded_images_are_spu_level_references_unless_explicitly_grouped",
        )
        self.assertIn("Do not guess exact SKU ownership", batch["spu_context"]["sku_reference_note"])
        self.assertIn("[SPU ID] spu-123", batch["prompts"][0])
        self.assertIn("[SKU IMAGE POLICY] uploaded_images_are_spu_level_references_unless_explicitly_grouped", batch["prompts"][0])
        self.assertIn("[SKU REFERENCE NOTE] Do not guess exact SKU ownership", batch["prompts"][0])

    def test_spu_prompt_group_builder_locks_sku_package_quantity(self):
        plan = {
            "design_specs": "One series look.",
            "spu_visual_master": "fixed court background and soft side light",
            "sku_delta_rules": "only SKU package quantity changes",
            "category_visual_strategy": "sports equipment strategy",
            "images": [{"title": "Main", "image_type": "main", "design_content": "center product"}],
        }

        batch = build_spu_prompt_groups_from_plan(
            plan,
            [
                {"sku_id": "single", "sku_label": "A 单支装", "sku_delta": "1支装"},
                {"sku_id": "pair", "sku_label": "B 双支装", "sku_delta": "2支装"},
            ],
        )

        self.assertIn("exactly 1 product unit", batch["prompts"][0])
        self.assertIn("exactly 2 product unit", batch["prompts"][1])

    def test_spu_generate_endpoint_uses_spu_jobs(self):
        request_data = {
            "provider": "synvow",
            "base64": self.sample_b64,
            "prompts": ["prompt A", "prompt B"],
            "design_plan": {"images": []},
            "platform": "amazon",
            "platformLabel": "Amazon",
            "country": "us",
            "countryLabel": "United States",
            "lang": "en",
            "langLabel": "English",
            "ratio": "3:4",
            "size": "1024x1360",
            "product_name": "Sample Product",
            "text_enabled": True,
        }

        with patch("services.spu_jobs.submit_spu_generation", return_value={
            "job_id": "spu_test_job",
            "total": 2,
            "status": "queued",
        }) as mocked:
            resp = self.client.post("/api/spu/generate", json=request_data)

        self.assertEqual(resp.status_code, 200)
        data = resp.get_json()
        self.assertEqual(data["job_id"], "spu_test_job")
        self.assertTrue(mocked.called)

    def test_spu_generate_job_persists_sku_metadata(self):
        spu_jobs_module.clear_spu_history()
        prompt_groups = [{
            "sku_id": "red_m",
            "sku_label": "Red / M",
            "prompt_start": 0,
            "prompt_count": 1,
            "prompt_indexes": [0],
        }]

        try:
            with patch("services.spu_jobs._submit_spu_generation_job", return_value=None):
                result = spu_jobs_module.submit_spu_generation({
                    "provider": "synvow",
                    "base64": self.sample_b64,
                    "prompts": ["prompt A"],
                    "spu_id": "spu_sample",
                    "skus": [{"sku_id": "red_m", "sku_label": "Red / M", "sku_delta": "red color"}],
                    "sku_images": [{
                        "sku_id": "red_m",
                        "sku_label": "Red / M",
                        "base64_list": [self.sample_b64],
                        "image_names": ["red-main.png"],
                    }],
                    "prompt_groups": prompt_groups,
                    "design_plan": {"spu_visual_master": "shared", "images": []},
                    "platform": "amazon",
                    "lang": "en",
                    "ratio": "3:4",
                    "size": "1024x1360",
                    "product_name": "Sample Product",
                    "text_enabled": True,
                })

            snapshot = spu_jobs_module.get_spu_job_snapshot(result["job_id"])
            self.assertEqual(snapshot["spu_id"], "spu_sample")
            self.assertEqual(snapshot["skus"][0]["sku_id"], "red_m")
            self.assertEqual(snapshot["sku_images"][0]["image_count"], 1)
            self.assertEqual(snapshot["sku_images"][0]["image_names"], ["red-main.png"])
            self.assertEqual(snapshot["reference_image_count"], 1)
            self.assertEqual(snapshot["prompt_groups"], prompt_groups)
            self.assertEqual(snapshot["reference_manifest"]["public_reference_count"], 1)
            self.assertEqual(snapshot["reference_manifest"]["sku_references"][0]["sku_id"], "red_m")
            self.assertTrue(snapshot["reference_manifest"]["prompt_references"][0]["uses_sku_reference"])
            self.assertIn("not an automatic layout template", snapshot["reference_manifest"]["sku_reference_role"])
            self.assertIn("Layout must come from design_plan", snapshot["reference_manifest"]["layout_source_role"])
        finally:
            spu_jobs_module.clear_spu_history()

    def test_spu_prompt_prefix_carries_reference_policy(self):
        prefix = spu_jobs_module._build_prompt_prefix({
            "spu_id": "spu-123",
            "product_name": "Sample Product",
            "platformLabel": "Amazon",
            "countryLabel": "United States",
            "langLabel": "English",
            "text_enabled": True,
            "ratio": "3:4",
            "sku_image_policy": "uploaded_images_are_spu_level_references_unless_explicitly_grouped",
            "sku_reference_note": "Do not guess exact SKU ownership for ungrouped multi-angle images.",
        }, "1024x1360")

        self.assertIn("SKU image policy: uploaded_images_are_spu_level_references_unless_explicitly_grouped", prefix)
        self.assertIn("SKU reference note: Do not guess exact SKU ownership for ungrouped multi-angle images.", prefix)

    def test_spu_history_list_includes_memory_jobs_when_file_is_empty(self):
        spu_jobs_module.clear_spu_history()
        try:
            with patch("services.spu_jobs._submit_spu_generation_job", return_value=None):
                result = spu_jobs_module.submit_spu_generation({
                    "provider": "synvow",
                    "base64": self.sample_b64,
                    "prompts": ["prompt A"],
                    "spu_id": "spu_memory_only",
                    "skus": [{"sku_id": "red_m", "sku_label": "Red / M", "sku_delta": "red color"}],
                    "prompt_groups": [{
                        "sku_id": "red_m",
                        "sku_label": "Red / M",
                        "prompt_start": 0,
                        "prompt_count": 1,
                        "prompt_indexes": [0],
                    }],
                    "platform": "amazon",
                    "lang": "en",
                    "ratio": "3:4",
                    "size": "1024x1360",
                    "product_name": "Memory SPU Product",
                    "text_enabled": True,
                })

            spu_history_module.spu_history.clear()
            items = spu_jobs_module.list_spu_history(filters={"keyword": "Memory SPU Product"})
            self.assertEqual([item["job_id"] for item in items], [result["job_id"]])
            self.assertEqual(items[0]["skus"][0]["sku_id"], "red_m")
        finally:
            spu_jobs_module.clear_spu_history()

    def test_spu_generate_requires_prompt_groups_for_multi_sku(self):
        spu_jobs_module.clear_spu_history()
        try:
            with self.assertRaisesRegex(ValueError, "prompt_groups"):
                spu_jobs_module.submit_spu_generation({
                    "provider": "synvow",
                    "base64": self.sample_b64,
                    "prompts": ["prompt A", "prompt B"],
                    "spu_id": "spu_missing_groups",
                    "skus": [
                        {"sku_id": "red_m", "sku_label": "Red / M", "sku_delta": "red color"},
                        {"sku_id": "blue_l", "sku_label": "Blue / L", "sku_delta": "blue color"},
                    ],
                    "platform": "amazon",
                    "lang": "en",
                    "ratio": "3:4",
                    "size": "1024x1360",
                    "product_name": "Grouped SPU Product",
                    "text_enabled": True,
                })
        finally:
            spu_jobs_module.clear_spu_history()

    def test_spu_generation_references_prioritize_current_sku_images(self):
        prompt_to_sku = {0: "sku_a", 1: "sku_b"}
        sku_images = {
            "sku_a": ["sku-a-main", "sku-a-detail"],
            "sku_b": ["sku-b-main"],
        }
        public_images = ["public-series", "sku-b-main"]

        refs_a = spu_jobs_module._reference_images_for_prompt(
            0, "fallback", public_images, prompt_to_sku, sku_images
        )
        refs_b = spu_jobs_module._reference_images_for_prompt(
            1, "fallback", public_images, prompt_to_sku, sku_images
        )

        self.assertEqual(refs_a[:2], ["sku-a-main", "sku-a-detail"])
        self.assertIn("public-series", refs_a)
        self.assertNotIn("sku-b-main", refs_a)
        self.assertEqual(refs_b[0], "sku-b-main")
        self.assertIn("public-series", refs_b)
        self.assertEqual(refs_b.count("sku-b-main"), 1)

    def test_spu_state_isolated_from_professional_state(self):
        self.assertNotEqual(SPU_HISTORY_PATH, PROFESSIONAL_HISTORY_PATH)
        self.assertIsNot(spu_jobs_module.spu_jobs, professional_jobs_manager)
        self.assertEqual(spu_history_module.spu_history.path, SPU_HISTORY_PATH)
        self.assertTrue(SPU_HISTORY_PATH.endswith("spu_jobs.json"))


if __name__ == "__main__":
    unittest.main()
