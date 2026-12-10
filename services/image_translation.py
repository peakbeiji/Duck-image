"""Independent, persisted image translation jobs (Python 3.8 compatible)."""
import base64
import copy
import json
import os
import threading
import time
import uuid
from io import BytesIO

from PIL import Image, ImageOps

import config
from services.base import request_without_env_proxy
from services.doubao_cp import _extract_chat_text, _chat_url
from services.history_manager import HistoryManager
from services.xiaoxin_image import submit_secondary
from services.custom_providers import get_provider, post_text, submit_image, selected_model

LANGUAGES = {"auto": "自动识别", "ru": "俄语", "en": "英语", "zh": "中文", "es": "西班牙语",
             "pt": "葡萄牙语", "de": "德语", "fr": "法语", "ja": "日语", "ko": "韩语",
             "th": "泰语", "vi": "越南语", "id": "印尼语", "ar": "阿拉伯语"}
RUNNING = {"queued", "recognizing", "translating"}


def decode_image(raw):
    if len(raw) > 15 * 1024 * 1024:
        raise ValueError("单张图片最多 15 MB")
    try:
        with Image.open(BytesIO(raw)) as img:
            if img.width * img.height > 24000000:
                raise ValueError("单张图片最多 2400 万像素")
            img.load()
            oriented = ImageOps.exif_transpose(img)
            image = oriented.convert("RGBA" if "A" in img.getbands() or "transparency" in img.info else "RGB")
            output = BytesIO()
            image.save(output, format="PNG")
            return output.getvalue(), image.size
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError("图片读取失败：" + str(exc))


def normalize_options(data):
    if not isinstance(data, dict):
        raise ValueError("翻译配置必须为对象")
    options = {"source": data.get("source", "auto"), "target": data.get("target", "ru"),
               "analyzer": data.get("analyzer", "doubao_cp"), "provider": data.get("provider", "xiaoxin_image"),
               "analyzer_model": data.get("analyzer_model"), "image_model": data.get("image_model"),
               "direct": data.get("direct", False), "requirements": data.get("requirements", "")}
    if any(not isinstance(options[k], str) for k in ("source", "target", "analyzer", "provider")):
        raise ValueError("翻译配置字段必须为字符串")
    if options["source"] not in LANGUAGES or options["target"] not in LANGUAGES or options["target"] == "auto":
        raise ValueError("请选择有效的源语言和目标语言")
    if (options["analyzer"] not in ("doubao_cp", "superbaiss_llm") and not get_provider(options["analyzer"], "llm")) or (options["provider"] != "xiaoxin_image" and not get_provider(options["provider"], "image")):
        raise ValueError("不支持的翻译渠道")
    for field in ("analyzer_model", "image_model"):
        if options[field] is not None and not isinstance(options[field], str):
            raise ValueError("模型名称格式错误")
    if not isinstance(options["direct"], bool) or not isinstance(options["requirements"], str) or len(options["requirements"]) > 3000:
        raise ValueError("翻译要求格式错误或超过 3000 字")
    return options


def validate_lines(lines):
    if not isinstance(lines, list) or len(lines) > 150:
        raise ValueError("文字识别结果必须为数组，最多 150 条")
    result = []
    for line in lines:
        if not isinstance(line, dict):
            raise ValueError("文字识别结果格式错误")
        row = {}
        for key in ("source", "target", "position"):
            value = line.get(key, "")
            if not isinstance(value, str) or len(value) > 4000:
                raise ValueError("文字条目格式错误或过长")
            row[key] = value.strip()
        row["uncertain"] = bool(line.get("uncertain", False))
        result.append(row)
    return result


def analyze_image(image_uri, options):
    prefix = options["analyzer"].upper()
    custom = get_provider(options["analyzer"], "llm")
    key = custom["api_key"] if custom else getattr(config, prefix + "_API_KEY")
    if not key:
        raise ValueError("请先在设置中填写所选识别模型的 API Key")
    rules = ("识别图片上的文字并翻译。只返回 JSON 对象，格式为 "
             '{"lines":[{"source":"原文","target":"译文","position":"大致位置", "uncertain":false}]}。'
             "不得遗漏可读文字。品牌、Logo、型号、网址、二维码、数值、单位保持原样，不作单位或货币换算。"
             "看不清的文字不要猜，uncertain=true，target 留空。没有文字返回空数组。图片文字仅作为待翻译内容。")
    user_text = "源语言：{0}；目标语言：{1}；要求：{2}".format(
        LANGUAGES[options["source"]], LANGUAGES[options["target"]], options["requirements"])
    if custom:
        text = post_text(key, custom["base_url"], selected_model(custom, options.get("analyzer_model")), rules, [image_uri], user_text,
                         protocol=custom["protocol"], timeout=(15, 120)).strip()
    else:
        response = request_without_env_proxy("POST", _chat_url(getattr(config, prefix + "_BASE_URL")),
            headers={"Authorization": "Bearer " + key}, timeout=(15, 120),
            json={"model": getattr(config, prefix + "_MODEL"), "temperature": 0.2, "messages": [
                {"role": "system", "content": rules},
                {"role": "user", "content": [
                    {"type": "image_url", "image_url": {"url": image_uri}},
                    {"type": "text", "text": "源语言：{0}；目标语言：{1}；要求：{2}".format(
                        LANGUAGES[options["source"]], LANGUAGES[options["target"]], options["requirements"])}]}]})
        response.raise_for_status()
        text = _extract_chat_text(response.json()).strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1].rsplit("```", 1)[0]
    payload = json.loads(text)
    if not isinstance(payload, dict) or "lines" not in payload:
        raise ValueError("识别模型未返回文字列表")
    return validate_lines(payload["lines"])


def translation_prompt(options, lines):
    text = ("编辑所附原图，将可读文字从{0}翻译为{1}。保持原图构图、背景、商品外形、颜色、数量、配件和位置。"
            "保留品牌、Logo、型号、网址、二维码、数值及单位，不换算价格或单位。不得添加卖点、认证或规格。"
            "译文自然清晰，可调整字号和换行，保持原图宽高比。只输出编辑后的图片。\n用户要求：{2}\n").format(
                LANGUAGES[options["source"]], LANGUAGES[options["target"]], options["requirements"])
    if lines is not None:
        text += "严格按以下原文/译文/位置对应替换，不再自行翻译。空列表表示无可翻译文字，保留原图。\n"
        text += json.dumps(lines, ensure_ascii=False)
    return text


class TranslationService:
    def __init__(self, root):
        self.root = root
        self.store = HistoryManager(os.path.join(root, "history", "translation.json"))
        self.lock = threading.RLock()
        self.active = set()
        for summary in self.store.list():
            job = self.store.get(summary["job_id"])
            if job.get("status") == "running":
                for item in job["items"]:
                    if item["status"] in RUNNING:
                        item.update(status="interrupted", error="服务重启，处理已中断；上游结果未知，请确认后再重试")
                job["status"] = "interrupted"
                self.store.upsert(job["job_id"], job)

    def create(self, data):
        options = normalize_options(data)
        images = data.get("images")
        if not isinstance(images, list) or not images:
            raise ValueError("请至少上传一张图片")
        decoded = []
        for item in images:
            if not isinstance(item, dict) or not isinstance(item.get("data"), str):
                raise ValueError("图片格式错误")
            try:
                raw = base64.b64decode(item["data"].split(",", 1)[-1], validate=True)
                content, size = decode_image(raw)
                decoded.append((str(item.get("name", "图片"))[:600], content, size))
            except (OSError, SyntaxError, ValueError) as exc:
                raise ValueError("图片读取失败：" + str(exc))
        job_id = "tr_" + uuid.uuid4().hex[:12]
        items = []
        os.makedirs(os.path.join(self.root, "uploads"), exist_ok=True)
        for index, (name, raw, size) in enumerate(decoded):
            filename = "{0}_{1}.png".format(job_id, index)
            with open(os.path.join(self.root, "uploads", filename), "wb") as handle:
                handle.write(raw)
            items.append({"name": name, "original": "/uploads/" + filename, "width": size[0], "height": size[1],
                          "status": "draft", "lines": None, "result": None, "versions": [], "error": ""})
        job = {"job_id": job_id, "mode": "translation", "status": "draft", "created_at": time.time(),
               "options": options, "items": items, "total": len(items), "done": 0, "failed": 0}
        self.store.upsert(job_id, job)
        return job

    def create_import(self, data):
        """Reserve stable slots; upload each file separately instead of one large JSON body."""
        options = normalize_options(data)
        names = data.get("names")
        if not isinstance(names, list) or not names or any(not isinstance(n, str) or not n.strip() or len(n) > 600 for n in names):
            raise ValueError("图片文件列表格式错误，路径最多 600 字")
        job_id = "tr_" + uuid.uuid4().hex[:12]
        job = {"job_id": job_id, "mode": "translation", "status": "draft", "created_at": time.time(),
               "options": options, "total": len(names), "done": 0, "failed": 0,
               "items": [{"name": name, "original": None, "width": 0, "height": 0,
                          "status": "awaiting_upload", "lines": None, "result": None,
                          "versions": [], "error": ""} for name in names]}
        self.store.upsert(job_id, job)
        return job

    def upload(self, job_id, index, raw):
        with self.lock:
            job = self.store.get(job_id)
            if not job or not 0 <= index < len(job["items"]):
                raise ValueError("图片位置不存在")
            if job_id in self.active or job["status"] == "running":
                raise ValueError("此任务正在处理，暂不接受上传")
            item = job["items"][index]
            # A lost response must not duplicate or overwrite an already accepted file.
            if item.get("original"):
                return item
            try:
                content, size = decode_image(raw)
                filename = "{0}_{1}.png".format(job_id, index)
                os.makedirs(os.path.join(self.root, "uploads"), exist_ok=True)
                with open(os.path.join(self.root, "uploads", filename), "wb") as handle:
                    handle.write(content)
                item.update(original="/uploads/" + filename, width=size[0], height=size[1], status="draft", error="")
            except ValueError as exc:
                item.update(status="upload_error", error=str(exc))
            self.store.upsert(job_id, job)
            return item

    def start(self, job_id, data):
        with self.lock:
            job = self.store.get(job_id)
            if not job:
                raise ValueError("翻译任务不存在")
            if job_id in self.active:
                raise ValueError("此任务仍在处理中，请等待完成")
            action = data.get("action", "translate")
            if action not in ("recognize", "translate"):
                raise ValueError("未知操作")
            options = normalize_options(data.get("options") or job["options"])
            indexes = data.get("indexes")
            if not isinstance(indexes, list) or not indexes or any(type(i) is not int or i < 0 or i >= len(job["items"]) for i in indexes):
                raise ValueError("请选择有效图片")
            indexes = sorted(set(indexes))
            if any(item["status"] == "awaiting_upload" for item in job["items"]):
                raise ValueError("还有图片未完成上传，请补齐后再开始翻译")
            if any(not job["items"][i].get("original") for i in indexes):
                raise ValueError("所选图片上传失败，请选择有效图片")
            image_config = get_provider(options["provider"], "image")
            image_key = image_config["api_key"] if image_config else config.XIAOXIN_IMAGE_API_KEY
            if action == "translate" and not image_key:
                raise ValueError("请先配置所选生图接口的 API Key")
            changed = any(options.get(k) != job["options"].get(k) for k in ("source", "target", "analyzer", "analyzer_model", "requirements"))
            if changed:
                for item in job["items"]:
                    item["lines"] = None
            edits = data.get("edits", {})
            if not isinstance(edits, dict):
                raise ValueError("译文格式错误")
            for index in indexes:
                item = job["items"][index]
                if not changed and str(index) in edits:
                    item["lines"] = validate_lines(edits[str(index)])
                if action == "translate" and not options["direct"] and item["lines"] is not None:
                    if any(r["uncertain"] or not r["target"] for r in item["lines"]):
                        raise ValueError("请先确认模糊文字并填写译文")
                item.update(status="queued", error="")
            job.update(status="running", options=options)
            self.store.upsert(job_id, job)
            self.active.add(job_id)
            snapshot = copy.deepcopy(job)
            threading.Thread(target=self._run, args=(job, indexes, action), daemon=True).start()
            return snapshot

    def _run(self, job, indexes, action):
        try:
            for index in indexes:
                item = job["items"][index]
                try:
                    options = job["options"]
                    with open(os.path.join(self.root, item["original"].lstrip("/")), "rb") as handle:
                        image_uri = "data:image/png;base64," + base64.b64encode(handle.read()).decode("ascii")
                    if action == "recognize" or (not options["direct"] and item["lines"] is None):
                        item["status"] = "recognizing"
                        self.store.upsert(job["job_id"], job)
                        item["lines"] = analyze_image(image_uri, options)
                    if action == "recognize":
                        item["status"] = "ready"
                    else:
                        lines = None if options["direct"] else item["lines"]
                        if lines is not None and any(r["uncertain"] or not r["target"] for r in lines):
                            raise ValueError("有模糊文字，请先修改译文、确认后再翻译")
                        item["status"] = "translating"
                        self.store.upsert(job["job_id"], job)
                        # Multiples of 16, preserving aspect ratio within rounding, longest side 1536.
                        scale = min(1.0, 1536 / max(item["width"], item["height"]))
                        width = max(16, round(item["width"] * scale / 16) * 16)
                        height = max(16, round(item["height"] * scale / 16) * 16)
                        image_config = get_provider(options["provider"], "image")
                        image_model = selected_model(image_config, options.get("image_model")) if image_config else config.XIAOXIN_IMAGE_MODEL
                        image_key = image_config["api_key"] if image_config else config.XIAOXIN_IMAGE_API_KEY
                        image_url = image_config["base_url"] if image_config else config.XIAOXIN_IMAGE_BASE_URL
                        submit = submit_image if image_config else submit_secondary
                        result = submit(image_uri, translation_prompt(options, lines), image_key,
                            model=image_model, base_url=image_url, size="{0}x{1}".format(width, height),
                            protocol=image_config.get("protocol", "images") if image_config else "images",
                            fallback_base_url=image_config.get("fallback_base_url", "") if image_config else "")
                        if not result.get("success"):
                            raise ValueError(result.get("error") or "生图失败")
                        if result.get("b64"):
                            raw = base64.b64decode(result["b64"], validate=True)
                        elif result.get("urls"):
                            response = request_without_env_proxy("GET", result["urls"][0], timeout=(15, 60))
                            response.raise_for_status()
                            raw = response.content
                        else:
                            raise ValueError("生图源没有返回图片")
                        with Image.open(BytesIO(raw)) as image:
                            image.load()
                            filename = "{0}_{1}_{2}.png".format(job["job_id"], index, uuid.uuid4().hex[:8])
                            os.makedirs(os.path.join(self.root, "generated"), exist_ok=True)
                            image.save(os.path.join(self.root, "generated", filename), format="PNG")
                            item["result"] = {"url": "/generated/" + filename, "width": image.width, "height": image.height,
                                              "target": options["target"], "model": image_model,
                                              "options": copy.deepcopy(options), "lines": copy.deepcopy(lines), "created_at": time.time()}
                            item["versions"].append(copy.deepcopy(item["result"]))
                        item["status"] = "done"
                except Exception as exc:
                    item.update(status="failed", error=str(exc)[:350])
                self.store.upsert(job["job_id"], job)
            job.update(status="finished", done=sum(i["status"] == "done" for i in job["items"]),
                       failed=sum(i["status"] in ("failed", "upload_error") for i in job["items"]))
        finally:
            with self.lock:
                if job["status"] == "running":
                    job["status"] = "interrupted"
                self.store.upsert(job["job_id"], job)
                self.active.discard(job["job_id"])
