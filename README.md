# Duck-image · AI 商品套图工作台

基于 Flask 的电商商品图 AI 生成与图片翻译工具，覆盖 **Amazon、Ozon、Wildberries、Shopee、Coupang、淘宝/天猫、拼多多、抖音、京东、1688、小红书** 11 大平台与多国语言本地化审美，支持套图、详情页长图、多 SKU 同风与图片翻译。

> ### 💡 不想折腾 Python 环境与接口配置？
>
> **加 QQ：`1831158694` 付费获取「Windows 免安装点开即用版」（兼容 Win7 / Win10 / Win11）**
>
> - 双击 `.exe` 直接打开，无需装 Python、无需配依赖
> - 已内置国内直连生图与分析通道预设，填入 Key 即可出图，附赠新手保姆级拿 Key 指引
> - **支持工作流定制与公司内部使用版**：如需定制专属电商生图/采集/审核工作流、多账号内部部署版或私有化二开，均可联系 QQ 详谈

## 快速开始

```bash
pip install -r requirements.txt
python app.py
```

浏览器打开 `http://127.0.0.1:28963`。端口可通过环境变量 `PORT` 或 `settings.json` 调整。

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

启动服务并打开页面后，点击右上角 **⚙ 设置** 面板直接填写即可（无需手动配置环境变量）：

1. **分析来源（LLM）**：在预置的 `DeepSeek` 卡片填入 API Key（点击「前往充值」可直达官方控制台）
2. **生图来源**：在预置的国内直连通道（优口生图 / Synvow / 金贝贝）任选其一填入 API Key，点「测试连接」验证通过后点「保存设置」即可开画
3. **进阶扩展**：支持在设置页自行接入符合 OpenAI 兼容协议的自定义分析或生图接口

> **配置存储说明**：API Key 仅保存在本机 `settings.json`（Windows 免安装版自动持久化至 `%APPDATA%\DuckImage\settings.json`，升级版本无需重填），且已列入 `.gitignore`，不会进入 Git 历史。

## 核心功能

- **11 大电商平台 + 国家本地化审美**：跨境支持 Amazon（美/英/德/日/法/西/意/加/澳/墨）、Ozon、Wildberries、Shopee（含墨西哥）、Coupang（韩国）；国内支持淘宝/天猫、拼多多、抖音电商、京东、1688、小红书
- **7 类电商图自由分配 + 快捷套图**：主图、卖点图、场景图、尺寸图、信息图、**对比图（智能分屏对比）**、**配件清单图（平铺/分格清单）**，内置 `1张主图 / 5张套图 / 8张详情` 一键配比
- **逐图 / 逐模块独立微调 + 主体保真防串台**：套图与详情页长图支持逐张设置装修风格、画面文案、对比焦点等偏好；内置通用主体外观保真与环境边界约束，防止商品纹理/图案误画为背景
- **省 Token 精细控制**：支持独立开关「关键词参与生图」与「生成标题与简介（默认关闭，开启后额外调用 LLM 生成，关闭可省约 50% 分析 Token）」
- **多图上传智能主辅参考 + 单图弹窗直出**：点击缩略图切换主图（绿色高亮为主图，其余作辅助信息参考）；提示词弹窗点生成即刻关闭回画布查看加载进度
- **多引擎异步并发 + 升级不丢配置**：内置 DeepSeek 分析、优口（`youkou_async`）、Synvow（`synvow_async`）、金贝贝等国内直连与通用 OpenAI 兼容协议，支持零扣费连通测试；打包版配置自动持久化至 `%APPDATA%\DuckImage\settings.json`，更新版本无需重填密钥
- **异步生成 + 实时进度 + 历史恢复 + 文件夹级图片翻译导出**

## 项目结构

源码边界、运行时目录和构建产物说明见 [`docs/project-structure.md`](docs/project-structure.md)，日常维护与重构规范见 [`docs/maintenance-guide.md`](docs/maintenance-guide.md)。

根目录的 `app.py` 是唯一开发启动入口；`professional_routes.py`、`spu_routes.py` 和 `translation_routes.py` 通过 Blueprint 分别注册专业模式、SPU 模式与图片翻译接口。外部服务适配和任务状态管理集中在 `services/`。

## 打包

Windows 7 构建必须使用 Python 3.8.x 与 PyInstaller 5.13.2，详见 [`docs/win7-build.md`](docs/win7-build.md)。
