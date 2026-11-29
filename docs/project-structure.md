# 项目结构说明

## 当前开发边界

项目采用 Flask 单体后端 + 原生 HTML/CSS/JavaScript 前端。根目录保留启动入口，便于本地运行和 PyInstaller 打包；业务逻辑按服务模块拆分。

```text
app.py                         Flask 入口、路由、任务调度和文件空间接口
config.py                      配置加载、API 服务配置、平台映射
detail_config.py               详情页模式模板和平台风格
professional_routes.py         专业模式 API 蓝图
spu_routes.py                  SPU 模式 API 蓝图
translation_routes.py          图片翻译 API 蓝图
settings.example.json          配置模板（复制为 settings.json 使用）
services/                      外部模型适配、自定义渠道、任务管理、历史记录和提示词构建
templates/index.html           单页应用 HTML 壳
templates/translation_controls.html 图片翻译面板模板
static/css/style.css           主界面样式
static/css/translation.css     图片翻译模块样式
static/js/app.js               主前端交互、轮询和下载逻辑
static/js/translation*.js      图片翻译导入、交互与目录导出逻辑
tests/                         pytest 与 Node 单元测试
scripts/                       测试、构建和流程检查脚本（含 test_all.ps1）
docs/                          构建、交接、维护和当前结构文档
Requirement/                   需求记录
report/                        实现报告和历史审查材料
```

## 运行时目录

以下目录由程序运行或构建时生成，不属于业务源码：

- `uploads/`、`generated/`、`history/`、`storage/`、`storage_zips/`、`logs/`：本地运行数据。
- `build/`、`release/`、`dist_clean/`、`backups/`、`app/*.exe`：打包、发布和备份产物。
- `venv38/`、`venv38_new/`、`tools/`：本机 Python/打包工具环境。
- `static/data/awesome-gpt-image-2/images/`：外部大型案例图片集（仅保留本地，不纳入 Git）。
- `temp_*/`、`__pycache__/`、`.pytest_cache/`、`.pytest_tmp/`：临时文件和缓存。

这些目录已在 `.gitignore` 中声明。迁移项目时只需准备源码、模板、静态资源、依赖清单和自己的 `settings.json`。

## 启动与验证

```powershell
python -m pip install -r requirements.txt
python app.py
```

开发环境运行全量回归（Python + Node）：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_all.ps1
```

详细维护与重构规范见 [maintenance-guide.md](maintenance-guide.md)。

Windows 7 打包必须使用 Python 3.8.x 和 PyInstaller 5.13.2，命令见 [win7-build.md](win7-build.md)。
