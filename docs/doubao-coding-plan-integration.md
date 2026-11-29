# 豆包 Coding Plan 分析节点接入说明

本文档用于把“豆包CP分析”快速接入到本项目的其他版本中。核心目标是新增一个独立分析节点，而不是替换原有“豆包 VL”节点。

## 1. 接入结论

新增分析器 ID 建议统一使用：

```text
doubao_cp
```

前端显示名：

```text
豆包CP分析
```

默认配置：

```text
模型: doubao-seed-2.0-code
Base URL: https://ark.cn-beijing.volces.com/api/coding/v3
API Key: 复用当前豆包 API Key
```

可用模型名：

```text
doubao-seed-2.0-code
doubao-seed-2.0-pro
doubao-seed-2.0-lite
doubao-seed-code
minimax-m2.7
minimax-m3
glm-5.1
deepseek-v4-flash
deepseek-v4-pro
kimi-k2.6
```

## 2. 为什么不能直接替换旧豆包地址和模型

原“豆包 VL”节点使用 Ark Responses API 协议，典型请求结构是：

```json
{
  "model": "doubao-seed-2-0-lite-260428",
  "input": [
    {
      "role": "system",
      "content": [{"type": "input_text", "text": "..."}]
    },
    {
      "role": "user",
      "content": [
        {"type": "input_image", "image_url": "data:image/jpeg;base64,..."},
        {"type": "input_text", "text": "..."}
      ]
    }
  ]
}
```

豆包 Coding Plan 的 OpenAI 兼容地址应按 chat/completions 协议调用，典型请求结构是：

```json
{
  "model": "doubao-seed-2.0-code",
  "messages": [
    {"role": "system", "content": "..."},
    {
      "role": "user",
      "content": [
        {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64,..."}},
        {"type": "text", "text": "..."}
      ]
    }
  ],
  "temperature": 0.1
}
```

所以只改 `base_url` 和 `model` 不会生效，因为旧节点仍然向新地址发送 `input/input_image/input_text` 格式。

## 3. 协议地址选择

火山方舟给了两类 Base URL：

```text
Anthropic 兼容工具: https://ark.cn-beijing.volces.com/api/coding
OpenAI 兼容工具:   https://ark.cn-beijing.volces.com/api/coding/v3
```

本系统已有 Qwen/MIMO 一类 OpenAI-compatible 分析适配器，所以这里使用：

```text
https://ark.cn-beijing.volces.com/api/coding/v3
```

如果已有工具函数会自动拼接 `/chat/completions`，最终请求地址应为：

```text
https://ark.cn-beijing.volces.com/api/coding/v3/chat/completions
```

## 4. 最小接入方案

如果目标版本已经有 Qwen 或 MIMO 这种 OpenAI-compatible 视觉分析适配器，优先复用它，不要新增整套豆包 CP 脚本。

推荐结构：

```text
doubao      -> 旧豆包 Responses API，保持不变
qwen        -> OpenAI-compatible chat/completions
mimo        -> 复用 OpenAI-compatible chat/completions
doubao_cp   -> 复用 OpenAI-compatible chat/completions，但读取豆包 CP 配置
```

## 5. 配置层改动

在配置读取中新增 `doubao_cp` 段：

```python
_doubao = _all_settings["doubao"]
_doubao_cp = _all_settings["doubao_cp"]

DOUBAO_API_KEY = os.environ.get("DOUBAO_API_KEY", _doubao.get("api_key", ""))
DOUBAO_MODEL = _doubao.get("model", "doubao-seed-2-0-lite-260428")
DOUBAO_BASE_URL = _doubao.get("base_url", "https://ark.cn-beijing.volces.com/api/v3/responses")

DOUBAO_CP_DEFAULT_MODEL = "doubao-seed-2.0-code"
DOUBAO_CP_DEFAULT_BASE_URL = "https://ark.cn-beijing.volces.com/api/coding/v3"
DOUBAO_CP_API_KEY = os.environ.get("DOUBAO_CP_API_KEY", _doubao_cp.get("api_key") or DOUBAO_API_KEY)
DOUBAO_CP_MODEL = _doubao_cp.get("model") or DOUBAO_CP_DEFAULT_MODEL
DOUBAO_CP_BASE_URL = _doubao_cp.get("base_url") or DOUBAO_CP_DEFAULT_BASE_URL
```

设置接口字段中加入：

```python
"_SERVICE_FIELDS" = {
    "doubao": ["api_key", "model", "base_url", "custom_template"],
    "doubao_cp": ["api_key", "model", "base_url"],
    ...
}
```

如果前端不让用户填 CP key，保存设置后需要保证：

```python
if not s.get("doubao_cp", {}).get("api_key"):
    config.DOUBAO_CP_API_KEY = config.DOUBAO_API_KEY
```

## 6. Analyzer 校验

所有统一校验 analyzer 的地方都要加入：

```python
{"doubao", "doubao_cp", "qwen", "mimo"}
```

如果有公共工具函数，建议只改公共函数，例如：

```python
DEFAULT_ALLOWED_ANALYZERS = {"doubao", "doubao_cp", "qwen", "mimo"}
```

## 7. 普通模式分析接入

如果普通模式有 `_analysis_backend(data)` 或类似分流函数，新增：

```python
if analyzer == "doubao_cp":
    return {
        "name": "doubao_cp",
        "analyze": qwen_analyze,
        "listing": qwen_generate_listing,
        "api_key": config.DOUBAO_CP_API_KEY,
        "base_url": config.DOUBAO_CP_BASE_URL,
        "model": config.DOUBAO_CP_MODEL,
    }
```

这里复用 `qwen_analyze` 是因为它本质上是 OpenAI-compatible chat/completions 适配器，不是强绑定千问协议。

## 8. 专业模式接入

设计方案接口分流：

```python
if analyzer == "doubao_cp":
    from services.professional_qwen_vl import analyze_design_plan

    return {
        "name": "doubao_cp",
        "analyze_design_plan": analyze_design_plan,
        "api_key": config.DOUBAO_CP_API_KEY,
        "base_url": config.DOUBAO_CP_BASE_URL,
        "model": config.DOUBAO_CP_MODEL,
    }
```

写作方案推荐接口也要支持 `doubao_cp`，不要只改 design-plan。它应该走 OpenAI-compatible payload：

```python
if analyzer in ("doubao_cp", "qwen", "mimo"):
    payload = {
        "model": model or default_model,
        "messages": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": openai_compatible_user_content},
        ],
        "temperature": 0.45,
    }
```

## 9. SPU 模式接入

SPU 的设计方案接口同样新增：

```python
if analyzer == "doubao_cp":
    from services.spu_qwen_vl import analyze_design_plan

    return {
        "name": "doubao_cp",
        "analyze_design_plan": analyze_design_plan,
        "api_key": config.DOUBAO_CP_API_KEY,
        "base_url": config.DOUBAO_CP_BASE_URL,
        "model": config.DOUBAO_CP_MODEL,
    }
```

SPU 的 write-options 也要加入 `doubao_cp`，并且继续走 `messages + image_url + text`，不要走旧豆包 `input`。

## 10. 前端接入

分析器下拉框新增：

```html
<option value="doubao_cp">豆包CP分析</option>
```

设置弹窗建议只露出模型和 Base URL，因为 key 复用豆包：

```html
<div class="settings-section">
  <h4 class="settings-section-title">豆包CP分析（Coding Plan / OpenAI 兼容）</h4>
  <div class="settings-row">
    <div class="form-group" style="flex:1">
      <label>模型</label>
      <input type="text" id="sDoubaoCpModel" placeholder="doubao-seed-2.0-code">
    </div>
    <div class="form-group" style="flex:1">
      <label>Base URL</label>
      <input type="text" id="sDoubaoCpUrl" placeholder="https://ark.cn-beijing.volces.com/api/coding/v3">
    </div>
  </div>
</div>
```

加载设置：

```javascript
$("#sDoubaoCpModel").value = s.doubao_cp_model || "";
$("#sDoubaoCpUrl").value = s.doubao_cp_base_url || "";
```

保存设置：

```javascript
doubao_cp: {
  model: $("#sDoubaoCpModel").value.trim(),
  base_url: $("#sDoubaoCpUrl").value.trim()
}
```

## 11. OpenAI-compatible 请求工具要求

如果目标版本没有可复用的 Qwen 适配器，需要提供等价工具函数：

```python
def _chat_url(base_url):
    api_base = (base_url or "").rstrip("/")
    if api_base.endswith("/chat/completions"):
        return api_base
    return api_base + "/chat/completions"


def _extract_chat_text(data):
    choices = data.get("choices") or []
    if not choices:
        return ""
    message = choices[0].get("message") or {}
    content = message.get("content", "")
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        return "".join(
            item.get("text", "") if isinstance(item, dict) else str(item)
            for item in content
        ).strip()
    return ""
```

请求时注意：

```python
session = requests.Session()
session.trust_env = False
resp = session.post(
    _chat_url(base_url),
    headers={
        "Authorization": "Bearer {0}".format(api_key),
        "Content-Type": "application/json",
    },
    json=payload,
    timeout=90,
)
resp.raise_for_status()
```

## 12. 验收测试点

至少覆盖以下测试：

```text
1. 普通 /api/prompts analyzer=doubao_cp 能返回 analyzer=doubao_cp
2. 专业 /api/professional/design-plan analyzer=doubao_cp 能进入 OpenAI-compatible 适配器
3. 专业 /api/professional/write-options analyzer=doubao_cp 能携带 CP model/base_url
4. SPU /api/spu/design-plan analyzer=doubao_cp 能进入 OpenAI-compatible 适配器
5. SPU /api/spu/write-options analyzer=doubao_cp 能携带 CP model/base_url
6. 非法 analyzer 仍返回 invalid_analyzer
7. settings GET 能返回 doubao_cp_model / doubao_cp_base_url
8. settings POST 保存空 CP model/base_url 时，运行时仍 fallback 到 CP 默认值
```

推荐命令：

```powershell
python -m py_compile app.py config.py professional_routes.py spu_routes.py services\*.py
python -m unittest discover -s .\tests -p "test_*.py" -q
```

## 13. 常见问题

### 请求 404

检查最终 URL 是否是：

```text
https://ark.cn-beijing.volces.com/api/coding/v3/chat/completions
```

如果系统没有自动拼接 `/chat/completions`，需要补上。

### 请求 400 或提示 body schema 不对

大概率仍在用旧豆包 Responses API payload。检查是否还在发送：

```text
input / input_image / input_text
```

CP 节点应该发送：

```text
messages / image_url / text
```

### CP 节点跑到了千问默认地址

说明 `doubao_cp` 的 model/base_url 为空后，底层复用的 Qwen 适配器回退到了 Qwen 默认值。需要在配置层提供：

```python
DOUBAO_CP_MODEL = _doubao_cp.get("model") or DOUBAO_CP_DEFAULT_MODEL
DOUBAO_CP_BASE_URL = _doubao_cp.get("base_url") or DOUBAO_CP_DEFAULT_BASE_URL
```

### 只有设计方案成功，推荐方案失败

说明只改了 design-plan，忘了 write-options。专业模式和 SPU 模式的 write-options 都要加入 `doubao_cp`。

### 模型不识别图片

当前接入按 OpenAI-compatible 多模态 `image_url` 写法发送图片。如果某个 Coding Plan 模型实际只支持文本，会返回模型能力相关错误。此时应换支持图片输入的模型，或在调用前把图片分析改为独立视觉模型，再把文本分析结果交给 CP 模型。

## 14. 当前版本落地文件参考

当前项目已按上述方式落地，主要改动点：

```text
config.py
app.py
professional_routes.py
spu_routes.py
services/request_utils.py
services/professional_write_options.py
services/spu_write_options.py
templates/index.html
static/js/app.js
tests/test_core.py
tests/test_professional_mode.py
tests/test_spu_mode.py
```

关键原则：

```text
保留旧豆包 VL。
新增 doubao_cp。
复用 OpenAI-compatible 适配层。
API Key 复用豆包。
模型和 Base URL 独立配置。
普通 / 专业 / SPU / write-options 都要接上。
```
