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


DATA_DIR = _get_data_dir()
WRITABLE_DIR = _get_writable_dir()

SETTINGS_PATH = os.path.join(WRITABLE_DIR, "settings.json")
UPLOAD_FOLDER = os.path.join(WRITABLE_DIR, "uploads")


def _load_settings():
    candidate_paths = []
    for path in (SETTINGS_PATH, os.path.join(DATA_DIR, "settings.json")):
        if path not in candidate_paths:
            candidate_paths.append(path)

    for path in candidate_paths:
        try:
            with open(path, "r", encoding="utf-8") as f:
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

# # CDN upload (reserved)
# CDN_BASE_URL = os.environ.get("CDN_BASE_URL", "https://img.cdn1.vip")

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
        },
        "styles": {
            "主图": "高饱和度、强引导性、促销导向。根据产品品类灵活选择背景，突出促销氛围。大字号卖点，强视觉冲击力。高明度暖色调为主。主体物绝对居中，四周预留平台活动贴纸/标签空间。",
            "卖点图": "痛点解决与强视觉刺激。根据产品调性灵活选择背景，突出对比。文字占比大，采用色块分割排版与放大镜视觉效果，提炼核心升级点。",
            "场景图": "展示全景效果，强调生活氛围与家居/使用整体调性，突出产品与环境的融合度。",
            "尺寸图": "移动端快速阅读适配，字体极大，关键数据加粗变色，结构紧凑。背景根据产品品类灵活处理。",
            "信息图": "非尺寸类信息展示，信息层级分明，适配移动端快速阅读。背景根据产品品类灵活处理。",
        }
    }
}

def get_platform_styles(platform):
    """获取合并后的平台风格（默认+用户自定义）"""
    default_styles = PLATFORM_CONFIG.get(platform, {}).get("styles", {})
    try:
        with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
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
