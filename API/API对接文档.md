# AI Image 系统 — 第三方 API 对接文档

## 系统架构总览

本系统是一个电商图片生成流水线，对接了 **1 个视觉分析 API**（豆包）和 **4 个图片生成 API**（SynVow、T8Star、T8Star URL、APImart）。

```
用户上传产品图
    │
    ▼
┌─────────────────┐
│  豆包 VL (分析)  │  ← 分析产品图，生成生图提示词 + 商品简介
└────────┬────────┘
         │ 返回提示词
         ▼
┌─────────────────────────────────────────┐
│          图片生成（四选一）               │
│  SynVow │ T8Star │ T8Star URL │ APImart │
└─────────────────────────────────────────┘
         │
         ▼ 返回生成图片
```

---

## 一、豆包 VL（Volcengine Ark / 火山方舟）

**用途**: 产品图片分析 → 生成电商生图提示词 + 双语商品简介

### 1.1 配置信息

| 项目 | 值 |
|------|-----|
| 配置文件 | `config.py:53-57`、`settings.json` → `doubao` 节点 |
| 环境变量 | `DOUBAO_API_KEY` |
| settings.json 字段 | `doubao.api_key`、`doubao.model`、`doubao.base_url`、`doubao.custom_template` |
| 默认模型 | `doubao-seed-2-0-lite-260428` |
| 当前使用模型 | `doubao-seed-2-0-pro-260215` |
| 实现文件 | `services/doubao_vl.py` |

### 1.2 对接地址

| 项目 | 值 |
|------|-----|
| Base URL | `https://ark.cn-beijing.volces.com/api/v3/responses` |
| 请求方式 | `POST` |
| Content-Type | `application/json` |

### 1.3 认证方式

```
Authorization: Bearer {api_key}
```

### 1.4 接口 1: 产品图分析（生成生图提示词）

**函数**: `analyze()` — `doubao_vl.py:169-253`

**请求体**:

```json
{
  "model": "doubao-seed-2-0-pro-260215",
  "input": [
    {
      "role": "system",
      "content": [
        {
          "type": "input_text",
          "text": "<动态构建的系统提示词>"
        }
      ]
    },
    {
      "role": "user",
      "content": [
        {
          "type": "input_image",
          "image_url": "data:image/jpeg;base64,/9j/..."
        },
        {
          "type": "input_text",
          "text": "分析这个产品图，按规则生成电商提示词..."
        }
      ]
    }
  ]
}
```

**系统提示词构建** (`build_system_prompt()`, `doubao_vl.py:93-166`):
- 从模板文件加载基础提示词: `生图固定版本.txt`（主图模式）或 `生图固定版本-详情图版.txt`（详情模式）
- 替换占位符: `[比例]`、`[目标平台]`、`[语言]`、`[国家]`、`((name))`
- 根据 `type_counts` 或 `image_count` 追加图片数量约束
- 根据 `platform_styles` 追加平台视觉规范
- 根据 `detail_styles` 追加详情页模块规范
- 追加 `extra_info`（额外信息）和 `custom_rules`（自定义规则）

**响应格式**:

```json
{
  "output": [
    {
      "role": "assistant",
      "content": [
        {
          "type": "output_text",
          "text": "提示词1\n提示词2\n提示词3..."
        }
      ]
    }
  ]
}
```

**系统处理方式**: 解析 `output_text` 后按换行分割，每行作为一张图片的提示词返回。

### 1.5 接口 2: 生成商品简介

**函数**: `generate_listing()` — `doubao_vl.py:256-298`

**请求体**:

```json
{
  "model": "doubao-seed-2-0-pro-260215",
  "input": [
    {
      "role": "system",
      "content": [
        {
          "type": "input_text",
          "text": "你是一个专业的跨境电商商品运营专家..."
        }
      ]
    },
    {
      "role": "user",
      "content": [
        { "type": "input_image", "image_url": "data:image/jpeg;base64,..." },
        { "type": "input_text", "text": "请根据图片生成电商商品简介，只输出JSON。" }
      ]
    }
  ]
}
```

**响应格式**: JSON 字符串，解析为:

```json
{
  "zh": {
    "title": "中文标题",
    "description": "中文描述",
    "search_terms": "中文搜索词"
  },
  "target": {
    "title": "目标语言标题",
    "description": "目标语言描述",
    "search_terms": "目标语言搜索词"
  }
}
```

### 1.6 模板文件

| 文件 | 用途 |
|------|------|
| `生图固定版本.txt` | 主图/卖点图/场景图/尺寸图/信息图提示词模板 |
| `生图固定版本-详情图版.txt` | 详情页长图提示词模板 |
| `商品简介模板.txt` | 双语商品简介生成模板 |

---

## 二、SynVow（图片生成）

**用途**: 图片到图片生成（默认提供商）

### 2.1 配置信息

| 项目 | 值 |
|------|-----|
| 配置文件 | `config.py:59-61`、`settings.json` → `synvow` 节点 |
| 环境变量 | `SYNVOW_API_KEY` |
| settings.json 字段 | `synvow.api_key`、`synvow.model` |
| 默认模型 | `gpt-image-2-1k-2605` |
| 实现文件 | `services/synvow.py` |

### 2.2 对接地址

| 项目 | 值 |
|------|-----|
| Base URL | `https://service.synvow.com/api/v1` |

### 2.3 认证方式

```
X-API-Key: {api_key}
```

### 2.4 接口 1: 上传图片

**函数**: `_upload_image()` — `synvow.py:27-47`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://service.synvow.com/api/v1/api/upload/images` |
| Content-Type | `multipart/form-data` |

**请求**:

```
Headers:
  X-API-Key: {api_key}

Body (multipart/form-data):
  files: image.jpg (binary)
```

**响应**:

```json
{
  "code": 200,
  "data": {
    "urls": ["https://cdn.synvow.com/uploads/xxx.jpg"]
  }
}
```

### 2.5 接口 2: 提交图片生成任务

**函数**: `_submit_internal()` / `submit()` — `synvow.py:50-120`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://service.synvow.com/api/v1/api/models/image/edit?async=true` |
| Content-Type | `application/json` |

**请求体**:

```json
{
  "model": "gpt-image-2-1k-2605",
  "prompt": "A professional product photo of...",
  "replyType": "async",
  "aspectRatio": "3:4",
  "quality": "auto",
  "images": ["https://cdn.synvow.com/uploads/xxx.jpg"]
}
```

> 注: 如果图片上传失败，会降级使用 `image` 字段传 data URI: `"image": "data:image/jpeg;base64,..."`

**响应（异步）**:

```json
{
  "data": {
    "task_id": "task_xxx",
    "sourceData": {
      "status": "pending"
    }
  },
  "consumption_id": "cons_xxx"
}
```

**响应（同步成功）**:

```json
{
  "data": {
    "sourceData": {
      "status": "succeeded",
      "results": [{"url": "https://..."}]
    }
  }
}
```

### 2.6 接口 3: 轮询任务状态

**函数**: `poll()` — `synvow.py:154-192`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://service.synvow.com/api/v1/api/models/tasks` |
| Content-Type | `application/json` |

**请求体**:

```json
{
  "task_id": "task_xxx",
  "model": "gpt-image-2-1k-2605",
  "consumption_id": "cons_xxx"
}
```

**响应**:

```json
{
  "data": {
    "status": "SUCCESS",
    "results": [{"url": "https://cdn.synvow.com/results/xxx.png"}]
  }
}
```

**状态值**:
- `SUCCESS` / `success` / `completed` / `done` / `finished` / `succeeded` → 任务完成，下载图片
- `FAILURE` / `failed` / `error` / `EXCEPTION` → 任务失败

### 2.7 尺寸映射

| 比例 | 尺寸 |
|------|------|
| 1:1 | 1024x1024 |
| 16:9 | 1536x1024 |
| 9:16 | 1024x1536 |
| 4:3 | 1360x1024 |
| 3:4 | 1024x1360 |
| 5:4 | 1280x1024 |
| 4:5 | 1024x1280 |
| 3:2 | 1152x768 |
| 2:3 | 768x1152 |

---

## 三、T8Star（图片生成）

**用途**: 图片到图片生成（使用 base64 data URI 传图）

### 3.1 配置信息

| 项目 | 值 |
|------|-----|
| 配置文件 | `config.py:63-66`、`settings.json` → `t8star` 节点 |
| 环境变量 | `T8STAR_API_KEY` |
| settings.json 字段 | `t8star.api_key`、`t8star.model`、`t8star.base_url` |
| 默认模型 | `gpt-image-2` |
| 实现文件 | `services/t8star.py` |

### 3.2 对接地址

| 项目 | 值 |
|------|-----|
| Base URL | `https://ai.t8star.cn` |

### 3.3 认证方式

```
Authorization: Bearer {api_key}
```

### 3.4 接口 1: 提交图片生成任务

**函数**: `submit()` — `t8star.py:11-44`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://ai.t8star.cn/v1/images/generations?async=true` |
| Content-Type | `application/json` |

**请求体**:

```json
{
  "model": "gpt-image-2",
  "prompt": "A professional product photo of...",
  "size": "1024x1360",
  "image": ["data:image/jpeg;base64,/9j/..."]
}
```

**响应**:

```json
{
  "data": {
    "task_id": "task_xxx"
  }
}
```

### 3.5 接口 2: 轮询任务状态

**函数**: `poll()` → `poll_t8star()` — `t8star.py:87-89` / `base.py:66-125`

| 项目 | 值 |
|------|-----|
| 完整 URL | `GET https://ai.t8star.cn/v1/images/tasks/{task_id}` |

**请求头**:

```
Authorization: Bearer {api_key}
```

**响应**:

```json
{
  "data": {
    "status": "SUCCESS",
    "progress": "100",
    "finish_time": 1234567890,
    "data": {
      "data": [
        {
          "url": "https://cdn.t8star.cn/results/xxx.png"
        }
      ]
    }
  }
}
```

> 也支持返回 `b64_json` 字段直接包含 base64 图片数据。

### 3.6 二次创作接口

**函数**: `submit_secondary()` — `t8star.py:47-84`

与 `submit()` 相同端点，区别:
- 不传 `size`，特殊尺寸 `1024x1792` 时使用 `aspect_ratio: "9:16"`
- `image` 字段传入已有的 Data URI

---

## 四、T8Star URL（图片生成 + scdn.io CDN）

**用途**: 图片到图片生成（先上传到 scdn.io CDN，再用 URL 提交）

### 4.1 配置信息

| 项目 | 值 |
|------|-----|
| 配置文件 | `config.py:68-71`、`settings.json` → `t8star_url` 节点 |
| 环境变量 | `T8STAR_URL_API_KEY` |
| settings.json 字段 | `t8star_url.api_key`、`t8star_url.model`、`t8star_url.base_url` |
| 默认模型 | `gpt-image-2` |
| 实现文件 | `services/t8star_url.py` |

### 4.2 对接地址

| 项目 | 值 |
|------|-----|
| API Base URL | `https://ai.t8star.cn` |
| CDN 上传 URL | `https://img.scdn.io/api/v1.php` |

### 4.3 认证方式

- T8Star API: `Authorization: Bearer {api_key}`
- scdn.io CDN: 无需认证（公开上传端点）

### 4.4 接口 1: 上传到 scdn.io CDN

**函数**: `_upload_to_scdn()` — `t8star_url.py:12-32`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://img.scdn.io/api/v1.php` |
| Content-Type | `multipart/form-data` |

**请求**:

```
Body (multipart/form-data):
  image: image.jpg (binary)
  cdn_domain: "img.scdn.io"
```

**响应**:

```json
{
  "success": true,
  "url": "https://img.scdn.io/xxx.jpg"
}
```

### 4.5 接口 2: 提交图片生成任务

**函数**: `submit()` — `t8star_url.py:35-73`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://ai.t8star.cn/v1/images/generations?async=true` |
| Content-Type | `application/json` |

**请求体**:

```json
{
  "model": "gpt-image-2",
  "prompt": "A professional product photo of...",
  "size": "1024x1360",
  "image": ["https://img.scdn.io/xxx.jpg"]
}
```

> 与 T8Star 的区别: `image` 数组中使用 CDN URL 而非 base64 data URI。

### 4.6 接口 3: 轮询任务状态

**函数**: `poll()` → `poll_t8star()` — `t8star_url.py:126-128` / `base.py:66-125`

与 T8Star 完全相同，使用同一个轮询端点和解析逻辑。

---

## 五、APImart（图片生成）

**用途**: 图片到图片生成（使用 APImart 自有上传端点）

### 5.1 配置信息

| 项目 | 值 |
|------|-----|
| 配置文件 | `config.py:73-76`、`settings.json` → `apimart` 节点 |
| 环境变量 | `APIMART_API_KEY` |
| settings.json 字段 | `apimart.api_key`、`apimart.model`、`apimart.base_url` |
| 默认模型 | `gpt-image-2` |
| 实现文件 | `services/apimart.py` |

### 5.2 对接地址

| 项目 | 值 |
|------|-----|
| Base URL | `https://api.apimart.ai` |

### 5.3 认证方式

```
Authorization: Bearer {api_key}
```

### 5.4 接口 1: 上传图片

**函数**: `_upload_image()` — `apimart.py:21-41`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://api.apimart.ai/v1/uploads/images` |
| Content-Type | `multipart/form-data` |

**请求**:

```
Headers:
  Authorization: Bearer {api_key}

Body (multipart/form-data):
  file: image.jpg (binary)
```

**响应**:

```json
{
  "url": "https://cdn.apimart.ai/uploads/xxx.jpg"
}
```

### 5.5 接口 2: 提交图片生成任务

**函数**: `submit()` — `apimart.py:44-85`

| 项目 | 值 |
|------|-----|
| 完整 URL | `POST https://api.apimart.ai/v1/images/generations` |
| Content-Type | `application/json` |

**请求体**:

```json
{
  "model": "gpt-image-2",
  "prompt": "A professional product photo of...",
  "size": "3:4",
  "resolution": "1k",
  "n": 1,
  "image_urls": ["https://cdn.apimart.ai/uploads/xxx.jpg"]
}
```

> 注意: APImart 不使用 `?async=true` 参数，提交即为异步。

**响应**:

```json
{
  "data": [
    {
      "task_id": "task_xxx"
    }
  ]
}
```

### 5.6 接口 3: 轮询任务状态

**函数**: `poll()` — `apimart.py:137-179`

| 项目 | 值 |
|------|-----|
| 完整 URL | `GET https://api.apimart.ai/v1/tasks/{task_id}` |

**请求头**:

```
Authorization: Bearer {api_key}
```

**响应**:

```json
{
  "data": {
    "status": "completed",
    "result": {
      "images": [
        {
          "url": ["https://cdn.apimart.ai/results/xxx.png"]
        }
      ]
    }
  }
}
```

**状态值**:
- `completed` → 任务完成，下载图片
- `failed` → 任务失败

### 5.7 尺寸映射

| 尺寸 | 比例 |
|------|------|
| 1024x1024 | 1:1 |
| 1536x1024 | 16:9 |
| 1024x1792 | 9:16 |
| 1360x1024 | 4:3 |
| 1024x1360 | 3:4 |
| 1280x1024 | 5:4 |
| 1024x1280 | 4:5 |
| 1152x768 | 3:2 |
| 768x1152 | 2:3 |

---

## 六、系统路由机制

### 6.1 Provider 选择

用户在 UI 下拉框选择 provider，后端通过 `PROVIDER_SUBMIT` 映射表路由（`app.py:538-542`）:

```python
PROVIDER_SUBMIT = {
    "t8star":     (t8star_submit, t8star_submit_secondary, "T8STAR_API_KEY", "T8STAR_MODEL", "T8STAR_BASE_URL"),
    "t8star_url": (t8star_url_submit, t8star_url_submit_secondary, "T8STAR_URL_API_KEY", "T8STAR_URL_MODEL", "T8STAR_URL_BASE_URL"),
    "apimart":    (apimart_submit, apimart_submit_secondary, "APIMART_API_KEY", "APIMART_MODEL", "APIMART_BASE_URL"),
    "synvow":     (synvow_submit, synvow_submit_secondary, "SYNVOW_API_KEY", "SYNVOW_MODEL", None),
}
```

每个 provider 对应:
- `submit_normal`: 首次生图提交函数
- `submit_secondary`: 二次创作提交函数
- `key_attr`: config 中的 API Key 属性名
- `model_attr`: config 中的 Model 属性名
- `base_url_attr`: config 中的 Base URL 属性名（SynVow 为 None，使用模块内常量）

### 6.2 轮询路由

```python
PROVIDER_POLL = {
    "t8star":     t8star_poll,
    "t8star_url": t8star_url_poll,
    "synvow":     synvow_poll,
    "apimart":    apimart_poll,
}
```

### 6.3 工作流程

```
1. 用户上传产品图 → base64 编码
2. 调用豆包 VL API 分析产品，返回提示词列表
3. 用户选择 provider（synvow/t8star/t8star_url/apimart）
4. 根据 provider 路由到对应 submit 函数:
   a. SynVow: 先上传图片到 SynVow CDN → 提交任务 → 轮询
   b. T8Star: 直接 base64 data URI 提交 → 轮询
   c. T8Star URL: 先上传到 scdn.io → URL 提交 → 轮询
   d. APImart: 先上传到 APImart → URL 提交 → 轮询
5. 前端定时轮询 /api/poll/{task_id} 获取状态
6. 任务完成后返回图片数据
```

---

## 七、配置优先级

API Key 解析优先级（从高到低）:

1. **环境变量**: `DOUBAO_API_KEY`、`SYNVOW_API_KEY`、`T8STAR_API_KEY`、`APIMART_API_KEY`、`T8STAR_URL_API_KEY`
2. **settings.json**: 运行时配置，可通过 UI `/api/settings` 接口修改
3. **config.py 硬编码默认值**: 最低优先级

---

## 八、共享工具函数（base.py）

**文件**: `services/base.py`

| 函数 | 用途 |
|------|------|
| `split_data_uri()` | 解析 data URI，返回 (base64, mime_type) |
| `detect_mime()` | 从 base64 头部检测 MIME 类型（/9j/=jpg, iVBOR=png, UklGR=webp） |
| `make_data_uri()` | 构建正确的 data URI 格式 |
| `extract_task_id()` | 从各种 API 响应格式中提取 task_id |
| `poll_t8star()` | T8Star 兼容 API 的共享轮询逻辑 |
