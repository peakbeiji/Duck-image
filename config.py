"""API keys and configuration for AI image pipeline."""

import json
import os
import sys


def _get_data_dir():
    if getattr(sys, "frozen", False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))


def _get_writable_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(__file__))


def _get_persistent_settings_path():
    if getattr(sys, "frozen", False):
        appdata = os.environ.get("APPDATA") or os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(appdata, "DuckImage", "settings.json")
    return os.path.join(WRITABLE_DIR, "settings.json")


DATA_DIR = _get_data_dir()
WRITABLE_DIR = _get_writable_dir()

SETTINGS_PATH = _get_persistent_settings_path()
UPLOAD_FOLDER = os.path.join(WRITABLE_DIR, "uploads")


def _seed_or_merge_settings():
    """Ensure frozen builds persist user API keys in %APPDATA%\\DuckImage\\settings.json across EXE updates."""
    if not getattr(sys, "frozen", False):
        return
    bundle_candidates = [os.path.join(WRITABLE_DIR, "settings.json"), os.path.join(DATA_DIR, "settings.json")]
    bundle_data = {}
    for p in bundle_candidates:
        try:
            with open(p, "r", encoding="utf-8-sig") as f:
                bundle_data = json.load(f)
                if isinstance(bundle_data, dict):
                    break
        except Exception:
            continue
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    if not os.path.exists(SETTINGS_PATH):
        if bundle_data:
            with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                json.dump(bundle_data, f, ensure_ascii=False, indent=2)
        return
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            user_data = json.load(f)
        if not isinstance(user_data, dict):
            return
        user_cps = user_data.get("custom_providers")
        bundle_cps = bundle_data.get("custom_providers") if isinstance(bundle_data, dict) else None
        if isinstance(user_cps, list) and isinstance(bundle_cps, list):
            existing_ids = {p.get("id") for p in user_cps if isinstance(p, dict)}
            added = False
            for bp in bundle_cps:
                if isinstance(bp, dict) and bp.get("id") and bp.get("id") not in existing_ids:
                    user_cps.append(bp)
                    added = True
            if added:
                with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
                    json.dump(user_data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


_seed_or_merge_settings()


def _load_settings():
    candidate_paths = []
    for path in (SETTINGS_PATH, os.path.join(WRITABLE_DIR, "settings.json"), os.path.join(DATA_DIR, "settings.json")):
        if path not in candidate_paths:
            candidate_paths.append(path)

    for path in candidate_paths:
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                return json.load(f)
        except Exception:
            continue
    return {}


def _get_settings():
    s = _load_settings()
    return {
        "doubao_cp": s.get("doubao_cp", {}),
        "superbaiss_llm": s.get("superbaiss_llm", {}),
        "synvow": s.get("synvow", {}),
        "t8star": s.get("t8star", {}),
        "xiaoxin_image": s.get("xiaoxin_image", {}),
    }


_all_settings = _get_settings()
_doubao_cp = _all_settings["doubao_cp"]
_superbaiss_llm = _all_settings["superbaiss_llm"]
_synvow = _all_settings["synvow"]
_t8star = _all_settings["t8star"]
_xiaoxin_image = _all_settings["xiaoxin_image"]

# Doubao Coding Plan (OpenAI-compatible analysis)
DOUBAO_CP_DEFAULT_MODEL = "doubao-seed-2.0-code"
DOUBAO_CP_DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/coding/v3"
DOUBAO_CP_API_KEY = os.environ.get("DOUBAO_CP_API_KEY", _doubao_cp.get("api_key", ""))
DOUBAO_CP_MODEL = _doubao_cp.get("model") or DOUBAO_CP_DEFAULT_MODEL
DOUBAO_CP_BASE_URL = _doubao_cp.get("base_url") or DOUBAO_CP_DEFAULT_BASE_URL
DOUBAO_CP_CUSTOM_TEMPLATE = _doubao_cp.get("custom_template", "")

# Superbaiss OpenAI-compatible LLM (vision + text analysis)
SUPERBAISS_LLM_DEFAULT_MODEL = "gpt-5.6-sol"
SUPERBAISS_LLM_DEFAULT_BASE_URL = "https://superbaiss.duckdns.org/v1"
SUPERBAISS_LLM_API_KEY = os.environ.get("SUPERBAISS_LLM_API_KEY", _superbaiss_llm.get("api_key", ""))
SUPERBAISS_LLM_MODEL = _superbaiss_llm.get("model") or SUPERBAISS_LLM_DEFAULT_MODEL
SUPERBAISS_LLM_BASE_URL = os.environ.get(
    "SUPERBAISS_LLM_BASE_URL",
    _superbaiss_llm.get("base_url") or SUPERBAISS_LLM_DEFAULT_BASE_URL,
)

# SynVow GPT-Image-2 (image generation)
SYNVOW_DEFAULT_BASE_URL = "https://service.synvow.com/api/v1"
SYNVOW_API_KEY = os.environ.get("SYNVOW_API_KEY", _synvow.get("api_key", ""))
SYNVOW_MODEL = _synvow.get("model", "gpt-image-2-1k-2605")
SYNVOW_BASE_URL = os.environ.get("SYNVOW_BASE_URL", _synvow.get("base_url") or SYNVOW_DEFAULT_BASE_URL)

# T8Star OpenAI-compatible (image generation)
T8STAR_API_KEY = os.environ.get("T8STAR_API_KEY", _t8star.get("api_key", ""))
T8STAR_BASE_URL = _t8star.get("base_url", "https://ai.t8star.cn")
T8STAR_MODEL = _t8star.get("model", "gpt-image-2")

# Xiaoxin synchronous image generation and multipart image edits
XIAOXIN_IMAGE_DEFAULT_MODEL = "gpt-image-2.5-sunburst"
XIAOXIN_IMAGE_DEFAULT_BASE_URL = "https://nervgate.com/v1"
XIAOXIN_IMAGE_API_KEY = os.environ.get("XIAOXIN_API_KEY", _xiaoxin_image.get("api_key", ""))
XIAOXIN_IMAGE_MODEL = os.environ.get("XIAOXIN_MODEL", _xiaoxin_image.get("model") or XIAOXIN_IMAGE_DEFAULT_MODEL)
XIAOXIN_IMAGE_BASE_URL = os.environ.get(
    "XIAOXIN_BASE_URL", _xiaoxin_image.get("base_url") or XIAOXIN_IMAGE_DEFAULT_BASE_URL,
)

# App
_app_settings = _load_settings()
BIND_HOST = os.environ.get("AI_IMAGE_BIND_HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", _app_settings.get("port", 28963)))
DEBUG = os.environ.get("DEBUG", "1") == "1"
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", _app_settings.get("max_upload_bytes", 20 * 1024 * 1024)))
VERSION = "1.10"

# ── Platform → Country / Language / Style mapping ──

PLATFORM_CONFIG = {
    "ozon": {
        "label": "Ozon",
        "region": "俄罗斯",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": [
                "使用自然、简洁的俄语；先写商品品类，再写图片或用户资料能够确认的关键筛选属性",
                "关键词只自然融入一次，禁止逗号堆词、全大写和营销口号",
                "不写价格、折扣、配送、保证效果或无法从图片/资料确认的材质、尺寸、功率"
            ],
            "description_rules": [
                "先说明商品是什么和主要用途，再写可核实的颜色、结构、材质、尺寸和使用场景",
                "采用易扫描的短段落或短句，不输出标签、HTML、联系方式和外部链接"
            ],
            "keyword_rules": [
                "把关键词当作搜索意图参考，先本地化为俄语自然表达，不要原样复制关键词列表"
            ],
            "source": "Ozon Seller Education：商品卡片名称编写与审核要求（seller-edu.ozon.ru）"
        },
        "countries": {
            "russia": {"label": "俄罗斯", "lang": "俄语", "lang_code": "ru"}
        },
        "styles": {
            "主图": "重信息流、强调参数、实用主义。根据产品品类灵活选择背景，突出产品主体。大标题标注核心品名，四周环绕主要技术参数。高对比黑白文字块，穿插高饱和品牌色。主图即详情，第一眼需呈现最核心的规格、材质与关键性能。",
            "卖点图": "直击功能参数，工程制图感。根据产品品类灵活选择背景。单图单点拆分，采用线框与准星引导线客观标注，禁止功能堆砌与夸张修饰。",
            "场景图": "空间比例绝对真实，严谨还原产品在真实环境中的使用状态与光影逻辑。",
            "尺寸图": "采用标准刻度线与数字，信息矩阵罗列对齐。背景根据产品品类和平台风格灵活处理。",
            "信息图": "非尺寸类信息展示，数据罗列清晰，风格与整体统一，不包含尺码内容。",
            "对比图": "工程参数与做工对比分屏，一侧展示粗糙廉价普通品并带客观负向标识，另一侧严格锁定原图精致材质与结构并带正向优势标识，视觉反差清晰。",
            "配件清单图": "整齐平铺俯拍或分格展示商品主体与全部随附配件，严格核对并标注真实配件名称与数量，工程感清晰。",
        }
    },
    "wildberries": {
        "label": "Wildberries",
        "region": "俄罗斯",
        "listing_rules": {
            "hard_rules": ["标题最多 60 个字符"],
            "title_rules": [
                "最重要的品类和属性放在标题前部，因为目录中可能不会完整展示标题",
                "使用自然、语法正确的俄语，禁止重复堆叠关键词、夸张承诺、价格和促销词"
            ],
            "description_rules": [
                "信息完整且语法正确，先写用途和核心价值，再写可确认的规格细节",
                "适合移动端快速浏览，不输出无关内容、联系方式或外部链接"
            ],
            "keyword_rules": [
                "关键词只用于补充检索意图，必须自然融入标题或简介，不能单独输出关键词串"
            ],
            "source": "Wildberries Partners：商品卡片字段填写与商品名称要求（seller.wildberries.ru）"
        },
        "countries": {
            "russia": {"label": "俄罗斯", "lang": "俄语", "lang_code": "ru"}
        },
        "styles": {
            "主图": "重视觉美感、时尚化、沉浸式。根据产品调性和品类灵活选择背景，突出整体美感。字体较细，字数极度克制，不破坏画面整体美感。整体色调柔和低对比。强调产品在真实空间中的整体美学，图片高级感优先于参数罗列。",
            "卖点图": "时尚杂志排版感。根据产品调性灵活选择背景。文字自然融入环境，禁止大色块遮挡产品主体，维持整体构图完整性。",
            "场景图": "展示全景效果，强调生活氛围与家居/使用整体调性，突出产品与环境的融合度。",
            "尺寸图": "标注线细致优雅，摒弃生硬纯色底。背景根据产品品类和平台风格灵活处理。",
            "信息图": "非尺寸类信息展示，排版优雅，文字自然融入，风格与整体调性一致。",
            "对比图": "保持时尚杂志质感下的智能分屏对比，一侧呈现粗糙老旧普通同类品，另一侧严格保持原图高级质感与光影，对比克制高级。",
            "配件清单图": "高质感桌面整洁平铺或轻奢分格展示主体与随附配件，排版克制优雅。",
        }
    },
    "shopee": {
        "label": "Shopee",
        "region": "东南亚及拉美",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": [
                "使用所选站点的本地语言，先写品类，再写品牌/型号/关键变体（仅在可确认时）",
                "标题保持可读，避免无关搜索词、重复词、全大写和促销话术；不同站点的字段限制以卖家中心当前提示为准"
            ],
            "description_rules": [
                "用短段落或项目式短句说明用途、规格、包装内容和注意事项，但只写可核实信息",
                "不写价格、限时折扣、赠品承诺、联系方式或外部导流内容"
            ],
            "keyword_rules": [
                "关键词先翻译并本地化为目标站点常用表达，自然覆盖搜索意图，不输出关键词列表"
            ],
            "source": "Shopee Seller Education（各国家站点卖家教育页面，seller.shopee.*）"
        },
        "countries": {
            "thailand":    {"label": "泰国",     "lang": "泰语",   "lang_code": "th"},
            "philippines": {"label": "菲律宾",   "lang": "英语",   "lang_code": "en"},
            "singapore":   {"label": "新加坡",   "lang": "英语",   "lang_code": "en"},
            "malaysia":    {"label": "马来西亚", "lang": "英语",   "lang_code": "en"},
            "vietnam":     {"label": "越南",     "lang": "越南语", "lang_code": "vi"},
            "brazil":      {"label": "巴西",     "lang": "葡萄牙语", "lang_code": "pt"},
            "argentina":   {"label": "阿根廷",   "lang": "西班牙语", "lang_code": "es"},
            "mexico":      {"label": "墨西哥",   "lang": "西班牙语", "lang_code": "es"},
        },
        "styles": {
            "主图": "高饱和度、强引导性、促销导向。根据产品品类灵活选择背景，突出促销氛围。大字号卖点，强视觉冲击力。高明度暖色调为主。主体物绝对居中，四周预留平台活动贴纸/标签空间。",
            "卖点图": "痛点解决与强视觉刺激。根据产品调性灵活选择背景，突出对比。文字占比大，采用色块分割排版与放大镜视觉效果，提炼核心升级点。",
            "场景图": "展示全景效果，强调生活氛围与家居/使用整体调性，突出产品与环境的融合度。",
            "尺寸图": "移动端快速阅读适配，字体极大，关键数据加粗变色，结构紧凑。背景根据产品品类灵活处理。",
            "信息图": "非尺寸类信息展示，信息层级分明，适配移动端快速阅读。背景根据产品品类灵活处理。",
            "对比图": "强痛点高饱和分屏对比，一侧呈现粗糙破损或廉价普通款（带明显 ❌ 负向标识），另一侧严格保持原图精细质感（带明显 ✓ 正向标识），视觉冲击力强。",
            "配件清单图": "高明度整洁平铺或分格编号展示全套产品与配件清单，突出套装齐全感与真实数量。",
        }
    },
    "amazon": {
        "label": "Amazon",
        "region": "欧美日澳拉美",
        "listing_rules": {
            "hard_rules": ["主图纯白底无促销文字", "不使用虚假认证或保修承诺"],
            "title_rules": ["使用所选站点的自然本地语；先写核心品类，再写关键材质、规格或适用场景", "避免全大写、促销词和重复关键词堆砌"],
            "description_rules": ["分点清晰说明核心功能、材质、尺寸与包装内容，仅写可核实信息"],
            "keyword_rules": ["将关键词本地化为站点常用搜索词自然融入，不堆词"],
            "source": "Amazon Seller Central 产品图片与商品信息规范"
        },
        "countries": {
            "usa":       {"label": "美国",     "lang": "英语",     "lang_code": "en"},
            "uk":        {"label": "英国",     "lang": "英语",     "lang_code": "en"},
            "germany":   {"label": "德国",     "lang": "德语",     "lang_code": "de"},
            "japan":     {"label": "日本",     "lang": "日语",     "lang_code": "ja"},
            "france":    {"label": "法国",     "lang": "法语",     "lang_code": "fr"},
            "spain":     {"label": "西班牙",   "lang": "西班牙语", "lang_code": "es"},
            "italy":     {"label": "意大利",   "lang": "意大利语", "lang_code": "it"},
            "canada":    {"label": "加拿大",   "lang": "英语",     "lang_code": "en"},
            "australia": {"label": "澳大利亚", "lang": "英语",     "lang_code": "en"},
            "mexico":    {"label": "墨西哥",   "lang": "西班牙语", "lang_code": "es"},
        },
        "styles": {
            "主图": "纯白干净背景（#FFFFFF），商品主体占比约85%，边缘清晰无杂物、无牛皮癣促销字与水印。",
            "卖点图": "干净简洁的信息卡片与本地语标注，突出真实功能结构与使用优势，忌花哨色块。",
            "场景图": "贴合目标站点真实家居或办公环境的自然光实拍感，人物与空间比例写实。",
            "尺寸图": "极简细线尺寸标注与清晰的本地语单位说明，背景干净克制。",
            "信息图": "规整图标与参数矩阵展示材质、配件与核心特性，干净专业。",
            "对比图": "干净克制的智能分屏对比，一侧展示普通粗糙同类品并带简洁 ❌ 标识，另一侧严格保持原图精细质感与高级光影并带 ✓ 标识，无夸大促销字。",
            "配件清单图": "纯白或极简浅灰背景整齐平铺展示商品与所有随附配件（What's in the Box），清晰标注英文/本地语名称与数量，严禁虚构赠品。",
        }
    },
    "coupang": {
        "label": "Coupang",
        "region": "韩国",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["使用自然韩语，先写商品核心品类，再写材质、规格与适用场景", "避免无关堆词和夸张承诺"],
            "description_rules": ["按韩国移动端阅读习惯分点说明核心卖点、材质、尺寸和使用注意事项"],
            "keyword_rules": ["转化为韩语常用搜索表达自然融入"],
            "source": "Coupang Wing 商品详情规范"
        },
        "countries": {
            "korea": {"label": "韩国", "lang": "韩语", "lang_code": "ko"},
        },
        "styles": {
            "主图": "韩系高明度干净棚拍或浅色质感背景，主体居中突出，短促醒目的韩文卖点标签。",
            "卖点图": "韩系清爽卡片排版，柔和自然光影，突出细节做工与日常痛点解决。",
            "场景图": "韩式现代简约家居或轻生活场景，色调清新通透，比例自然。",
            "尺寸图": "干净舒适的韩文标注线与规格对照，适合手机端快速浏览。",
            "信息图": "轻量韩系信息卡片，材质与使用信息层级清楚、留白舒适。",
            "对比图": "韩系高明度智能分屏对比，一侧展示暗沉粗糙普通同类品（❌），另一侧严格保持原图精致质感（✓），反差干脆利落。",
            "配件清单图": "韩系高明度整洁平铺或分格展示主体与全套配件，标清韩文配件名称与数量。",
        }
    },
    "taobao": {
        "label": "淘宝 / 天猫",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["自然流畅的简体中文，突出核心品类、风格词、材质与关键属性，不堆砌违规极限词"],
            "description_rules": ["结构清晰说明卖点、材质、尺寸与适用场景，仅写可核实信息"],
            "keyword_rules": ["自然融入中文搜索热词"],
            "source": "淘宝/天猫商品主图与详情视觉规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "高颜值场景或精工棚拍，强首屏点击吸引力，核心卖点与品名大字醒目清晰。",
            "卖点图": "视觉质感与中文卖点标注兼顾，多角度拆解结构与工艺优势。",
            "场景图": "贴近中国现代家庭或办公日常的真实生活场景，光影自然。",
            "尺寸图": "清晰的中文尺寸标注线与规格对照表，手机端易读。",
            "信息图": "材质工艺、规格配置信息卡片排版精致，色调与全套统一。",
            "对比图": "高质感智能分屏对比，一侧展示粗糙廉价普通同类品（❌），另一侧严格保持原图精细工艺与高光质感（✓），直观突出升级体验。",
            "配件清单图": "质感台面或干净背景整齐平铺/分格展示主品与全套配件，清晰标注中文配件名称与数量。",
        }
    },
    "pinduoduo": {
        "label": "拼多多",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["直白接地气的简体中文，先写品类与核心解决痛点，再写规格材质"],
            "description_rules": ["短句直给核心卖点、耐用性与实拍细节，通俗易懂"],
            "keyword_rules": ["融入高频实用搜索词"],
            "source": "拼多多主图高点击视觉规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "主体放大居中，高饱和强对比底色与醒目中文大字卖点，首屏一眼看懂核心利益。",
            "卖点图": "痛点直击、强视觉对比，采用色块分区与放大镜特写突出耐用与用料。",
            "场景图": "接地气的中国居家/日常实用场景，真实亲切。",
            "尺寸图": "超大字号中文规格数据，加粗醒目，手机小屏一眼看清。",
            "信息图": "直白明了的中文卖点/参数卡，重点突出、不绕弯子。",
            "对比图": "强视觉冲击分屏对比，一侧展示粗糙易坏普通款并带明显 ❌，另一侧严格保持原图精致厚实做工并带明显 ✓，反差拉满。",
            "配件清单图": "醒目分格或平铺全家福展示全套配件，大字标注配件名称与数量，突出买到手全套齐全。",
        }
    },
    "douyin": {
        "label": "抖音电商",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["符合短视频种草语境的简体中文，突出场景痛点与核心使用体验"],
            "description_rules": ["节奏明快，突出使用前后反差、材质质感与真实场景体验"],
            "keyword_rules": ["融入抖音热搜场景词"],
            "source": "抖音电商图文与首屏吸睛规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "强情绪吸睛主视觉，高质感场景大片或强反差特写，瞬间留住划屏注意力。",
            "卖点图": "动态使用感与核心卖点大字结合，视觉冲击力强、节奏明快。",
            "场景图": "高颜值生活氛围实拍感，营造立刻想拥有的种草体验。",
            "尺寸图": "简洁醒目的中文尺寸标注，配合实物比例参照。",
            "信息图": "轻量化中文信息卡片，提炼1-2个记忆点，不堆砌冗长文字。",
            "对比图": "强种草反差分屏对比，一侧展示普通款痛点与粗糙质感（❌），另一侧严格保持原图高颜值精细质感（✓），适合竖屏秒懂。",
            "配件清单图": "高颜值开箱全家福平铺展示主体与随附配件，节奏明快、数量清晰。",
        }
    },
    "jd": {
        "label": "京东",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["严谨规范的简体中文品牌/品类表达，先写核心品名，再写材质、型号与关键参数"],
            "description_rules": ["客观严谨说明材质工艺、结构性能与标准参数，忌低质夸张用语"],
            "keyword_rules": ["融入规范参数词与品类词"],
            "source": "京东自营/POP商品视觉规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "品牌正规军质感，干净高端棚拍或稳重工业光影，主体清晰、标注克制专业。",
            "卖点图": "结构化拆解性能与工艺，线条规整、专业可信，忌廉价色块。",
            "场景图": "现代精致家居或专业办公环境，光影写实高级。",
            "尺寸图": "标准化工程感中文刻度线与参数矩阵，精准清晰。",
            "信息图": "规范的材质与性能信息卡，体现品质背书与严谨秩序。",
            "对比图": "专业工业级智能分屏对比，一侧展示普通粗制同类品（❌），另一侧严格保持原图精工细节与高标准质感（✓），客观可信。",
            "配件清单图": "规范工业级开箱清单平铺或标准分格矩阵，清晰标注各配件名称、规格与数量。",
        }
    },
    "1688": {
        "label": "1688",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["突出源头品类、材质用料、规格型号与适用场景的简体中文"],
            "description_rules": ["实在客观展示材质厚度、工艺细节、尺寸规格与配套信息，方便采购商核对"],
            "keyword_rules": ["融入批发采购常用属性词"],
            "source": "1688 源头厂货商品卡片规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "全貌清晰直观展示，背景干净，突出产品用料扎实与现货规整质感。",
            "卖点图": "硬核拆解用料、厚度、结构与工艺细节，文字直白实用。",
            "场景图": "常规实用摆放场景或整齐配套展示，真实不浮夸。",
            "尺寸图": "完整准确的中文规格尺寸标注，方便B端采购核对。",
            "信息图": "清晰罗列材质、克重/规格、工艺参数，信息一目了然。",
            "对比图": "实在硬核的智能分屏对比，一侧展示偷工减料粗糙款（❌），另一侧严格保持原图厚实用料与工整细节（✓）。",
            "配件清单图": "标准全套零件/配件平铺实拍图，清楚标明标配清单与数量，方便采购核对。",
        }
    },
    "xiaohongshu": {
        "label": "小红书",
        "region": "中国大陆",
        "listing_rules": {
            "hard_rules": [],
            "title_rules": ["自然克制的种草向简体中文，突出生活方式、审美调性与真实使用感受"],
            "description_rules": ["图文并茂的轻量种草表达，注重材质细节、氛围感与实用巧思"],
            "keyword_rules": ["自然融入生活场景与风格词"],
            "source": "小红书电商图文种草规范"
        },
        "countries": {
            "china": {"label": "中国大陆", "lang": "简体中文", "lang_code": "zh"},
        },
        "styles": {
            "主图": "杂志封面感自然光实拍，莫兰迪/自然柔和色调，留白呼吸感强，短标题克制高级。",
            "卖点图": "轻盈图文卡片排版，温柔展示核心巧思与材质质感，不破坏画面美感。",
            "场景图": "高颜值真实家居角落、桌面或户外生活方式场景，光影柔和自然。",
            "尺寸图": "精致细线中文尺寸标注，融合柔和背景不生硬。",
            "信息图": "轻量高颜值信息贴纸/卡片排版，简洁舒服。",
            "对比图": "干净高级的智能分屏对比，一侧展示普通粗糙款痛点（❌），另一侧严格保持原图精致生活美学与细腻质感（✓）。",
            "配件清单图": "高颜值开箱桌面平铺全家福，自然光影下展示主体与精致配件清单，排版清爽。",
        }
    },
}

COUNTRY_AESTHETIC_HINTS = {
    "俄罗斯": "俄罗斯审美：偏实用主义与参数明确感，室内偏好北欧/现代简约或略带冷调的高质感空间。",
    "美国": "美国审美：现代简约美式家居/工作室环境，构图大气干净、自然光写实、强调生活实用与品质感。",
    "英国": "英国审美：典雅克制英伦现代家居或整洁桌面，色调柔和自然，忌廉价浮夸。",
    "德国": "德国审美：极度严谨的工业精度与功能秩序感，空间整洁冷峻、参数与结构展示清晰可信。",
    "日本": "日本审美：原木极简、清爽留白、细节精致收纳感，光线柔和通透、文字排版克制优雅。",
    "法国": "法国审美：法式轻复古与优雅生活氛围，构图松弛高级、色彩柔和有艺术感。",
    "西班牙": "西班牙审美：温暖明快的南欧阳光居家氛围，画面通透有生活温度。",
    "意大利": "意大利审美：意式极简设计感与材质高级感，强调线条与光影质感。",
    "加拿大": "加拿大审美：现代自然舒适的北美居家与户外实用环境，光影写实。",
    "澳大利亚": "澳大利亚审美：阳光通透、自然轻松的现代家居与户外生活感。",
    "韩国": "韩国审美：韩系高明度奶油/极简现代家居风，留白干净、柔和自然光、配色温柔高级。",
    "墨西哥": "墨西哥审美：明亮温暖、色彩清晰有活力的现代拉美居家或实用生活场景，卖点直观。",
    "巴西": "巴西审美：高明度热情活力色彩，视觉冲击强、核心利益一目了然。",
    "阿根廷": "阿根廷审美：明快清晰的生活场景，兼顾实用卖点与对比视觉。",
    "泰国": "泰国审美：明亮通透的东南亚现代居家氛围，高饱和吸睛但不杂乱。",
    "菲律宾": "菲律宾审美：高明度清晰直观、强促销引导与痛点对比。",
    "新加坡": "新加坡审美：现代都市极简公寓或精致办公桌面，干净国际化。",
    "马来西亚": "马来西亚审美：明亮实用居家与高饱和清晰卖点展示。",
    "越南": "越南审美：高饱和吸睛、痛点直观、适合移动端快速阅读。",
    "中国大陆": "中国大陆审美：贴合国内现代家居/办公/实用场景，中文卖点清晰醒目、层次分明。",
}

def get_country_aesthetic_hint(country):
    return COUNTRY_AESTHETIC_HINTS.get(str(country or "").strip(), "")

def get_platform_styles(platform):
    """获取合并后的平台风格（默认+用户自定义）"""
    default_styles = PLATFORM_CONFIG.get(platform, {}).get("styles", {})
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8-sig") as f:
            s = json.load(f)
    except Exception:
        s = {}
    custom_styles = s.get("platform_styles", {}).get(platform, {})
    merged = {}
    for key in default_styles:
        merged[key] = custom_styles.get(key, default_styles[key])
    return merged


# Backward-compatible: first platform's first country as default
_DEFAULT_PLATFORM = list(PLATFORM_CONFIG.keys())[0]
_DEFAULT_COUNTRY = list(PLATFORM_CONFIG[_DEFAULT_PLATFORM]["countries"].keys())[0]
