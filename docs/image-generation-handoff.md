# 生图流程与接口交接文档

本文档面向“另一个负责接入的 agent / 服务”，目标是快速看清这个项目当前的生图链路：

- 有哪些模式
- 每个模式按什么顺序调用内部接口
- 每个内部接口最后会打到哪些外部分析 / 生图服务
- 任务状态、历史记录、结果文件怎么查

当前本地服务默认端口：`28960`

示例基地址：

```text
http://127.0.0.1:28960
```

## 1. 总体结构

当前系统分成 3 条生图链路 + 1 条独立的图片翻译链路：

1. 快速模式
   内部接口前缀：`/api/*`
2. 专业模式
   内部接口前缀：`/api/professional/*`
3. SPU 模式
   内部接口前缀：`/api/spu/*`
4. 图片翻译（独立任务与历史，详见 `docs/image-translation.md`）
   内部接口前缀：`/api/translation/*`

三条链路共享上传、平台配置、设置接口，但任务状态、历史记录、提示词组织方式并不完全一样。

其中：

- 快速模式是旧的主链路，直接“分析图片 -> 出 prompts -> 提交生图任务”
- 专业模式是“先出 design_plan，再由 design_plan 产出 prompts，再生图”
- SPU 模式是在专业模式基础上扩展出“SPU 视觉母版 + SKU 差分生成”

## 2. 通用公共接口

这些接口三个模式都可能会用到。

### `POST /api/upload`

用途：
上传图片文件，服务端返回 `base64`，前端后续把这个 `base64` 继续传给分析 / 生图接口。

请求：

- `multipart/form-data`
- 字段名：`image`

响应核心字段：

```json
{
  "ok": true,
  "filename": "xxx.png",
  "base64": "...",
  "mime": "image/png"
}
```

说明：

- 如果你的接入方自己已经持有 base64，也可以跳过这个接口，直接调用后续接口
- 绝大部分分析 / 生图接口都接受 `base64` 或 `base64_list`

### `GET /api/settings`

用途：
读取当前分析模型、生图 provider 和自定义渠道的配置状态（密钥会脱敏返回）。

当前内置分析服务：

- `doubao_cp`（豆包 Coding Plan）
- `superbaiss_llm`（Superbaiss OpenAI 兼容 LLM）

当前内置生图 provider：

- `synvow`
- `t8star`
- `xiaoxin_image`（小新生图，同步返回）

此外支持通过 `custom_providers` 配置任意 OpenAI 兼容的自定义 LLM / 生图渠道（详见 `docs/custom-providers.md`）。

> 说明：早期的 `doubao`、`qwen`、`mimo`、`t8star_url`、`apimart`、`packy`、`superbaiss_image` 已从当前内置设置入口下线，仅在本地旧配置中保留兼容。

### `POST /api/settings`

用途：
热更新服务配置，不需要重启。

可写字段结构：

```json
{
  "doubao_cp": { "api_key": "", "model": "", "base_url": "", "custom_template": "" },
  "superbaiss_llm": { "api_key": "", "model": "", "base_url": "" },
  "synvow": { "api_key": "", "model": "", "base_url": "" },
  "t8star": { "api_key": "", "model": "", "base_url": "" },
  "xiaoxin_image": { "api_key": "", "model": "", "base_url": "" },
  "custom_providers": [],
  "platform_styles": {}
}
```

### `GET /api/platforms`

用途：
读取平台、国家、语言、平台视觉风格配置。

当前内置平台：

- `ozon`
- `wildberries`
- `shopee`

## 3. 快速模式链路

快速模式是最短路径，通常 2 步就能开始出图。

### 3.1 调用顺序

1. `POST /api/prompts`
2. `POST /api/generate`
3. `GET /api/status/<job_id>` 轮询结果

可选：

- `POST /api/listing`
- `GET /api/history`
- `POST /api/stitch`

### 3.2 `POST /api/prompts`

用途：
根据商品图生成提示词，并并行返回 listing 文案。

关键请求字段：

```json
{
  "base64": "...",
  "base64_list": ["..."],
  "image_url": "",
  "analyzer": "doubao",
  "platform": "ozon",
  "country": "russia",
  "lang": "ru",
  "countryLabel": "俄罗斯",
  "langLabel": "俄语",
  "ratio": "3:4",
  "mode": "set",
  "text_enabled": true,
  "product_name": "Wall Clock",
  "image_count": 6,
  "type_counts": {},
  "extra_info": "",
  "custom_rules": ""
}
```

响应核心字段：

```json
{
  "prompts": ["prompt 1", "prompt 2"],
  "listing": {
    "zh": { "title": "", "description": "", "search_terms": "" },
    "target": { "title": "", "description": "", "search_terms": "" }
  },
  "analyzer": "doubao"
}
```

说明：

- `base64_list` 可传多张参考图
- 服务端会把分析图压缩后再发给分析模型，但真正生图仍使用原始 base64
- `analyzer` 当前支持 `doubao / qwen / mimo`

### 3.3 `POST /api/generate`

用途：
提交快速模式生图任务。

关键请求字段：

```json
{
  "base64": "...",
  "base64_list": ["..."],
  "prompts": ["prompt 1", "prompt 2"],
  "provider": "synvow",
  "size": "1024x1360",
  "ratio": "3:4",
  "platform": "ozon",
  "platformLabel": "Ozon",
  "country": "russia",
  "countryLabel": "俄罗斯",
  "lang": "ru",
  "langLabel": "俄语",
  "product_name": "Wall Clock",
  "text_enabled": true,
  "mode": "set",
  "is_secondary_edit": false
}
```

响应：

```json
{
  "job_id": "abc123",
  "total": 6
}
```

约束：

- 单次最多 `30` 张图
- `base64` 必填
- `prompts` 必须是数组

### 3.4 `GET /api/status/<job_id>`

用途：
查询快速模式任务状态。

返回结构核心字段：

```json
{
  "status": "generating",
  "done": 2,
  "failed": 0,
  "total": 6,
  "results": [
    { "success": true, "url": "/generated/gen_xxx_0.webp", "width": 1024, "height": 1360 },
    null
  ]
}
```

## 4. 专业模式链路

专业模式不是直接生成 prompts，而是先生成结构化的 `design_plan`。

### 4.1 调用顺序

1. `POST /api/professional/design-plan`
2. `POST /api/professional/write-options`
3. `POST /api/professional/prompts`
4. `POST /api/professional/copy-check`
5. `POST /api/professional/generate`
6. `GET /api/professional/job/<job_id>`

可选：

- `GET /api/professional/history`
- `POST /api/professional/stitch`

### 4.2 `POST /api/professional/design-plan`

用途：
让分析模型先产出结构化设计方案，再由后续步骤展开。

关键请求字段：

```json
{
  "base64": "...",
  "base64_list": ["..."],
  "analyzer": "doubao",
  "ratio": "3:4",
  "platform": "ozon",
  "lang": "ru",
  "langLabel": "俄语",
  "mode": "set",
  "product_name": "Wall Clock",
  "image_count": 6,
  "type_counts": {},
  "text_enabled": true,
  "extra_info": ""
}
```

响应：

```json
{
  "design_plan": { "...": "..." },
  "analyzer": "doubao"
}
```

### 4.3 `POST /api/professional/write-options`

用途：
生成“AI 帮写”候选方案，给用户选择或二次编辑。

说明：

- 不直接生图
- 返回的是可编辑的方案文本，不是 prompts

### 4.4 `POST /api/professional/prompts`

用途：
把 `design_plan` 变成最终生图 prompts。

关键请求字段：

```json
{
  "design_plan": {},
  "ratio": "3:4",
  "size": "1024x1360",
  "text_enabled": true,
  "product_name": "Wall Clock",
  "platform": "ozon",
  "lang": "ru",
  "langLabel": "俄语",
  "mode": "set",
  "type_counts": {}
}
```

### 4.5 `POST /api/professional/generate`

用途：
提交专业模式的独立任务队列。

说明：

- 它不会走快速模式的 `jobs/history`
- 会走 `services/professional_jobs.py`
- 历史记录独立保存在 `history/professional_jobs.json`

响应：

```json
{
  "job_id": "professional_xxx",
  "total": 6,
  "status": "queued"
}
```

### 4.6 `GET /api/professional/job/<job_id>`

用途：
查询专业模式任务状态。

说明：

- 返回结构和快速模式类似
- 但会额外带回 `design_plan`

## 5. SPU 模式链路

SPU 模式是给“同一个 SPU 下多个 SKU 统一出图”用的，当前是独立模块，不侵入快速 / 专业模式原有逻辑。

### 5.1 调用顺序

1. `POST /api/spu/design-plan`
2. `POST /api/spu/write-options`
3. `POST /api/spu/prompts`
4. `POST /api/spu/copy-check`
5. `POST /api/spu/generate`
6. `GET /api/spu/job/<job_id>`

可选：

- `GET /api/spu/history`
- `POST /api/spu/stitch`

### 5.2 `POST /api/spu/design-plan`

用途：
产出 SPU 级设计方案。

支持三类图片输入：

- `base64`
  公共参考主图
- `base64_list`
  公共参考补充图
- `sku_images`
  SKU 专属图片组

请求示例：

```json
{
  "analyzer": "doubao",
  "base64": "...",
  "base64_list": ["..."],
  "sku_images": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood",
      "base64_list": ["..."]
    },
    {
      "sku_id": "sku_b",
      "sku_label": "B (13 inch)",
      "sku_delta": "dark wood",
      "base64_list": ["..."]
    }
  ],
  "ratio": "3:4",
  "platform": "ozon",
  "lang": "ru",
  "langLabel": "俄语",
  "product_name": "Wall Clock",
  "image_count": 4,
  "text_enabled": true
}
```

说明：

- SPU 设计方案分析时会把公共图和 SKU 图一起送去分析模型
- 目的不是猜 SKU 归属，而是生成系列级统一视觉方案

### 5.3 `POST /api/spu/write-options`

用途：
生成 SPU 模式的 AI 帮写候选方案。

它比专业模式多几个字段：

- `spu_id`
- `skus`
- `sku_image_policy`
- `sku_reference_note`

### 5.4 `POST /api/spu/prompts`

用途：
把 SPU 设计方案展开成最终 prompts。

关键特性：

- 如果传了 `skus`，返回的不只是 `prompts`
- 还会返回 `prompt_groups` 和 `spu_context`

响应核心字段：

```json
{
  "prompts": ["..."],
  "prompt_groups": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "prompt_start": 0,
      "prompt_count": 2,
      "prompt_indexes": [0, 1]
    }
  ],
  "spu_context": {
    "sku_count": 2,
    "image_count_per_sku": 2
  },
  "skus": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood"
    }
  ]
}
```

`prompt_groups` 是后续 SPU 生图必须保留并原样传回去的关键字段。

### 5.5 `POST /api/spu/generate`

用途：
提交 SPU 模式生图任务。

关键请求字段：

```json
{
  "base64": "...",
  "base64_list": ["..."],
  "base64_is_public_reference": true,
  "prompts": ["..."],
  "prompt_groups": [],
  "provider": "t8star",
  "size": "1024x1360",
  "ratio": "3:4",
  "product_name": "Wall Clock",
  "spu_id": "AL-599949895671",
  "skus": [
    { "sku_id": "sku_a", "sku_label": "A (13 inch)", "sku_delta": "light wood" }
  ],
  "sku_images": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood",
      "base64_list": ["..."],
      "image_names": ["a-main.png"]
    }
  ]
}
```

重点逻辑：

- `sku_images` 是每个 SKU 的专属蓝图
- `base64/base64_list` 是公共参考图
- 生成时优先使用当前 SKU 的专属图
- 公共图只作为系列风格、结构、信息层参考
- 如果当前 prompt 没匹配到 SKU 专属图，才退回公共图 / fallback 图

说明：

- SPU 模式历史记录独立保存在 `history/spu_jobs.json`
- 任务前缀是 `spu_`

## 6. 分析模型映射

内部 `analyzer` 字段当前支持：

- `doubao`
- `qwen`
- `mimo`

### 快速模式

- `doubao` -> [services/doubao_vl.py](../services/doubao_vl.py)
- `qwen` -> [services/qwen_vl.py](../services/qwen_vl.py)
- `mimo` -> [services/mimo_vl.py](../services/mimo_vl.py)

### 专业模式

- `doubao` -> [services/professional_doubao_vl.py](../services/professional_doubao_vl.py)
- `qwen` -> [services/professional_qwen_vl.py](../services/professional_qwen_vl.py)
- `mimo` -> 复用 `professional_qwen_vl` 的 OpenAI-compatible 调用方式，但读取 MIMO 配置

### SPU 模式

- `doubao` -> [services/spu_doubao_vl.py](../services/spu_doubao_vl.py)
- `qwen` -> [services/spu_qwen_vl.py](../services/spu_qwen_vl.py)
- `mimo` -> 复用 `spu_qwen_vl` 的 OpenAI-compatible 调用方式，但读取 MIMO 配置

## 7. 生图 provider 映射

内部 `provider` 字段当前支持：

- `synvow`
- `t8star`
- `t8star_url`
- `apimart`

### `synvow`

代码：
[services/synvow.py](../services/synvow.py)

外部接口：

- 上传参考图：`POST /api/upload/images`
- 提交生图：`POST /api/models/image/edit?async=true`
- 轮询任务：`POST /api/models/tasks`

特点：

- 会先把参考图上传成 URL
- 支持多参考图
- 返回可能是同步 URL，也可能是异步 `task_id`

### `t8star`

代码：
[services/t8star.py](../services/t8star.py)

外部接口：

- 提交生图：`POST /v1/images/generations?async=true`
- 轮询：走通用 `poll_t8star`

特点：

- 直接把 `image` 作为 data URI 数组提交
- 多参考图时，当前项目会串行提交以降低问题概率

### `t8star_url`

代码：
[services/t8star_url.py](../services/t8star_url.py)

外部接口：

- 先上传到 `https://img.scdn.io/api/v1.php`
- 再调 `POST /v1/images/generations?async=true`

特点：

- 和 `t8star` 的主要差别是：先把图片转成公共 URL 再提交

### `apimart`

代码：
[services/apimart.py](../services/apimart.py)

外部接口：

- 上传参考图：`POST /v1/uploads/images`
- 提交生图：`POST /v1/images/generations`
- 轮询：`GET /v1/tasks/{task_id}`

特点：

- 提交前会先上传所有参考图
- 任务完成后再下载最终图片到本地

## 8. 任务结果与文件落地

生成结果文件默认落地目录：

- 上传原图：`uploads/`
- 生成结果：`generated/`
- 快速模式历史：`history/jobs.json`
- 专业模式历史：`history/professional_jobs.json`
- SPU 模式历史：`history/spu_jobs.json`

返回结果里的 `url` 通常有两种：

- 本地缓存结果：`/generated/xxx.webp`
- 外部临时结果：第三方图片 URL

快速模式有一个后台缓存逻辑：

- 如果 provider 先返回外部 URL，接口会先把这个 URL 直接返回给前端
- 然后后台异步下载到本地 `generated/`
- 下载成功后，历史里的结果 URL 会替换成 `/generated/...`

## 9. 推荐给另一个 agent 的最小接入方案

如果只是“直接接内部接口完成出图”，建议按下面做：

### 快速模式

1. 上传图片拿 `base64`，或者自行准备 `base64`
2. 调 `POST /api/prompts`
3. 取返回的 `prompts`
4. 调 `POST /api/generate`
5. 轮询 `GET /api/status/<job_id>`

### 专业模式

1. 调 `POST /api/professional/design-plan`
2. 调 `POST /api/professional/prompts`
3. 调 `POST /api/professional/generate`
4. 轮询 `GET /api/professional/job/<job_id>`

### SPU 模式

1. 准备公共参考图和 `sku_images`
2. 调 `POST /api/spu/design-plan`
3. 调 `POST /api/spu/prompts`
4. 保留返回的 `prompt_groups`
5. 调 `POST /api/spu/generate`
6. 轮询 `GET /api/spu/job/<job_id>`

## 10. 接入时最容易踩坑的点

- `base64` 和 `base64_list` 传的是纯 base64 也可以，服务端会自己包成 data URI
- `sku_images` 里的 `base64_list` 必须是数组
- SPU 模式里 `prompt_groups` 不要自己重算，直接用 `/api/spu/prompts` 返回值
- `mimo` 的模型名当前应使用 `mimo-v2.5`，不要写成 `mimo-V2.5`
- 生图任务不是同步完成，提交后一定要轮询 job 接口
- 三种模式的 history 是分开的，不能混用查询接口

