"""Detail page mode — platform style mappings and template config."""

import os
import sys

# ── Detail template file ──

def _load_detail_template():
    if getattr(sys, "frozen", False):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(base, "生图固定版本-详情图版.txt")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception:
        return ""

DETAIL_TEMPLATE = _load_detail_template()

# ── Detail mode: per-platform style mappings ──
# Structure: 整体规范 + per-module (首屏海报/功能解析/细节展示/使用场景/参数服务)
# 细节展示 is exclusive to detail mode (not in set mode's 5 image types)

DETAIL_PLATFORM_STYLES = {
    "ozon": {
        "整体规范": "重信息流、强调参数、实用主义。模块间分割线硬朗清晰。",
        "首屏海报": "大标题标注核心品名，四周环绕主要技术参数。高对比黑白文字块，穿插高饱和品牌色。",
        "功能解析": "直击功能参数，工程制图感。采用线框与准星引导线客观标注，禁止功能堆砌与夸张修饰。",
        "细节展示": "工业/制造质感，冷色调，极简参数名词说明。",
        "使用场景": "空间比例绝对真实，严谨还原产品在真实环境中的使用状态与光影逻辑。",
        "参数服务": "采用标准刻度线与数字，信息矩阵罗列对齐。",
    },
    "wildberries": {
        "整体规范": "重视觉美感、时尚化、沉浸式。模块间采用自然渐变或实景虚化过渡，弱化硬性分割边界。",
        "首屏海报": "字体较细，字数极度克制，不破坏画面整体美感。强调产品在真实空间中的整体美学。",
        "功能解析": "时尚杂志排版感。文字自然融入环境，禁止大色块遮挡产品主体。",
        "细节展示": "注重光影质感与材质高级感呈现，侧逆光布光。",
        "使用场景": "展示全景效果，强调生活氛围与家居/使用整体调性，突出产品与环境的融合度。",
        "参数服务": "标注线细致优雅，摒弃生硬纯色底。排版优雅，文字自然融入。",
    },
    "shopee": {
        "整体规范": "高饱和度、强引导性、促销导向。模块间通过高对比色块强硬区分，节奏快。",
        "首屏海报": "大字号卖点，强视觉冲击力。四周预留平台活动贴纸/标签空间。",
        "功能解析": "痛点解决与强视觉刺激。文字占比大，采用色块分割排版与放大镜视觉效果。",
        "细节展示": "鲜艳色块高亮关键部位，配以强引导性图标。",
        "使用场景": "展示全景效果，强调生活氛围与家居/使用整体调性，突出产品与环境的融合度。",
        "参数服务": "移动端快速阅读适配，字体极大，关键数据加粗变色，结构紧凑。",
    },
}
