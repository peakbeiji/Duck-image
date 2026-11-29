# AI 商品套图工作台

基于 Flask 的电商图片 AI 生成与翻译工具，支持 Ozon、Wildberries、Shopee，涵盖快速模式、专业模式、SPU 模式与图片翻译。

## 快速开始

```bash
pip install -r requirements.txt
python app.py
```

浏览器打开 `http://127.0.0.1:28960`。端口可通过环境变量 `PORT` 或 `settings.json` 调整。

开发测试环境（推荐运行全量回归脚本，含 Python + Node 单测）：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_all.ps1
```

或手动安装开发依赖后运行 pytest：

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

## 配置 API Key

三种方式（优先级从高到低）：

1. **环境变量**：`DOUBAO_CP_API_KEY` / `SUPERBAISS_LLM_API_KEY` / `SYNVOW_API_KEY` / `T8STAR_API_KEY` / `XIAOXIN_API_KEY`
2. **settings.json**：启动后在页面右上角 ⚙ 设置面板填写
3. **settings.example.json**：复制为 `settings.json` 后填写（适合首次部署）

`settings.json` 只保存在本机，不纳入版本管理。源码不再内置 API Key，避免密钥进入 Git 历史。

## 功能

- 套图模式 / 详情页模式 / 专业模式 / SPU 模式 / 图片翻译
- 平台级联选择（Ozon / Wildberries / Shopee → 国家 → 语言）
- AI 智能分析商品图生成提示词与商品简介
- 图类型自由分配（主图/卖点图/场景图/尺寸图/信息图）
- 多 LLM 分析源（豆包 CP、Superbaiss LLM 及自定义 OpenAI 兼容接口）
- 多生图引擎（SynVow、T8Star、小新生图及自定义 OpenAI Images 兼容接口）
- 异步生成 + 实时进度 + 历史恢复 + 文件夹级图片翻译导出

## 项目结构

源码边界、运行时目录和构建产物说明见 [`docs/project-structure.md`](docs/project-structure.md)，日常维护与重构规范见 [`docs/maintenance-guide.md`](docs/maintenance-guide.md)。

根目录的 `app.py` 是唯一开发启动入口；`professional_routes.py`、`spu_routes.py` 和 `translation_routes.py` 通过 Blueprint 分别注册专业模式、SPU 模式与图片翻译接口。外部服务适配和任务状态管理集中在 `services/`。

## 打包

Windows 7 构建必须使用 Python 3.8.x 与 PyInstaller 5.13.2，详见 [`docs/win7-build.md`](docs/win7-build.md)。
