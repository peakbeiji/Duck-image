# 长期维护与演进指南

本文档用于规范本项目的日常维护、安全基线管理、回归验证与渐进式重构。

## 1. 安全基线与分支规范

- **接手基线标签**：`baseline-takeover-20261123`（提交记录包含 156 项 Python 测试 + 8 项 Node 测试全绿的完整源码与文档）。
- **回滚方式**：如后续改造出现不可控问题，可随时对比或切回该标签：
  ```powershell
  git diff baseline-takeover-20261123..HEAD --stat
  ```
- **分支策略**：
  - `master` 保持随时可运行、测试全绿。
  - 新功能或重构均从 `master` 拉出独立分支（如 `feat/xxx`、`refactor/xxx`、`fix/xxx`），验证通过后再合并。
- **敏感信息红线**：
  - `settings.json`、`账号密码.txt`、`app/APIKEY.txt`、`backups/` 均已列入 `.gitignore`，严禁强制 `git add -f`。
  - 禁止在源码中硬编码 API Key，新增配置项需同步更新 `settings.example.json`。

## 2. 源码边界（改什么 / 别改什么）

**唯一有效源码目录**：
- 后端入口与路由：`app.py`、`professional_routes.py`、`spu_routes.py`、`translation_routes.py`
- 后端配置：`config.py`、`detail_config.py`
- 服务层：`services/*.py`
- 前端：`templates/`、`static/js/`、`static/css/`、`static/assets/`
- 测试与脚本：`tests/`、`scripts/`

**严禁当作源码修改的目录**：
- `dist_clean/`：历史打包副本（非当前源码）。
- `backups/`、`release/`、`app/`、`build/`：本地备份与构建产物。
- `uploads/`、`generated/`、`history/`、`storage/`、`storage_zips/`、`logs/`：运行时数据。
- `static/data/awesome-gpt-image-2/images/`：157MB 外部参考图片集（仅保留本地，不入 Git）。

## 3. 日常开发与回归验证

### 一键运行全量回归测试

每次提交或重构前后，统一运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\test_all.ps1
```

该脚本自动处理：
1. 优先使用本机 `venv38\Scripts\python.exe` 运行 `pytest`。
2. 自动指定 `--basetemp=.pytest_tmp`（避免 Windows 中文用户目录 Temp 权限报错）并在结束后清理。
3. 执行 `tests/test_translation_*.cjs` 前端单测。

> 注：本地 `venv38_new` 已损坏（指向不存在的解释器），请勿使用；日常开发与测试统一使用 `venv38`。

### 启动本地服务

```powershell
powershell -ExecutionPolicy Bypass -File .\start_service.ps1
```

或直接双击根目录 `启动AI图片服务.bat`。

## 4. Python 3.8 / Win7 兼容红线

如仍需交付 Windows 7 单文件 EXE（参见 `docs/win7-build.md`）：
- **禁止**在未声明 `from __future__ import annotations` 的文件中使用 Python 3.9+ 类型语法（如 `list[str]`、`dict[str, Any]`、`X | Y`）。
- **禁止**使用 Python 3.10+ 语法（如 `match / case`）。
- 打包环境固定为 `Python 3.8.x + PyInstaller 5.13.2`（依赖见 `requirements-win7-build.txt`）。

## 5. 长期重构路线图（渐进式，小步提交）

遵循 `docs/system_module_boundary_map.md` 的设计，每完成一步都必须保证 `scripts/test_all.ps1` 全绿：

1. **阶段一（低风险止血）**：
   - 清理 `tests/` 中 `ResourceWarning: unclosed file` 警告。
   - 同步更新过时文档（如 `docs/image-generation-handoff.md` 中旧的 `doubao`/`qwen`/`mimo` 命名与当前 `config.py` 对齐）。
2. **阶段二（后端减重 — 收拢 `professional_*` 与 `spu_*` 双份实现）**：
   - 第一刀：抽取共享 Prompt 编译器与 Design Plan 归一化层，模式差异下沉为 profile 配置。
   - 第二刀：合并 `professional_routes.py` 与 `spu_routes.py` 重复的图片输入解析与校验。
   - 第三刀：用命名空间合并 `professional_jobs.py` / `spu_jobs.py` 与 `professional_history.py` / `spu_history.py`。
3. **阶段三（前端解耦）**：
   - 新功能一律沿用 `static/js/translation*.js` 的独立模块化方式，不再继续向 5,800+ 行的 `static/js/app.js` 和 6,100+ 行的 `static/css/style.css` 追加大块代码。
   - 逐步将 `app.js` 按功能域（设置面板、历史记录、提示词库、专业/SPU 模式）拆分为独立脚本文件。
