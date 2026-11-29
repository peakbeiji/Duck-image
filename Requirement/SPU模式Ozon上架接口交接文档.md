# SPU 模式 Ozon 上架接口交接文档

本文档给负责 Ozon 上架的 Agent 使用，说明如何调用当前系统的 SPU 模式接口，为同一 SPU 下的多个 SKU 生成视觉统一的套图。

服务默认端口：`http://127.0.0.1:28960`

## 核心目标

SPU 模式不是快速模式，也不是专业模式的单 SKU 套图扩展。

它的目标是：

- 同一个 SPU 内部，多 SKU 共享同一套视觉母版。
- SKU 之间只变化 SKU 自身差异，比如颜色、款式、规格、局部材质。
- 背景、构图、光影、角度、商品比例、文字区、标注区、整体风格尽量保持一致。
- 不同 SPU 之间不套全平台固定模板，而是根据商品类型、材质、用途、目标平台和市场自动生成适合该商品的视觉方案。

## 推荐调用流程

1. 调 `/api/spu/write-options` 生成 3 套 SPU 视觉方案，供运营选择或给后续 `extra_info` 使用。
2. 调 `/api/spu/design-plan` 生成 SPU 视觉母版 `design_plan`。
3. 调 `/api/spu/prompts` 把 `design_plan` 拆成多 SKU 生图提示词。
4. 可选调 `/api/spu/copy-check` 做提示词/文案风险检查。
5. 调 `/api/spu/generate` 提交生图任务。
6. 轮询 `/api/spu/job/{job_id}` 获取结果。

## 图片输入规则

SPU 模式最重要的是 SKU 图分组。

### 公共图

公共图通过以下字段传入：

- `base64`
- `base64_list`

公共图只作为 SPU 级参考，用来提取系列结构、材质、尺寸、可见文字、信息层级和视觉方向。

注意：公共图里可能刚好是某个 SKU 的图片，但系统会把它当作公共参考，不会把它当成某个 SKU 的蓝图。

### SKU 图

SKU 专属图通过 `sku_images` 传入。生成某个 SKU 时，该 SKU 自己的图片是主蓝图。

`sku_images[].sku_id` 必须和 `skus[].sku_id` 对齐。

### SKU 数量/套装内容

如果同一 SPU 下存在“单只装 / 两只装 / 1-pack / set of 2 / pair / 套装”等差异，必须把这个差异写进对应 SKU 的 `sku_label`、`sku_delta` 或 `attributes`。

系统会把这些信息识别成 SKU 级关键事实，并在 `/api/spu/prompts` 阶段写入每个 SKU 的 `[SKU CONTENT LOCK]`：

- 单只装 SKU 只允许生成 1 个商品主体。
- 两只装或 set of 2 SKU 只允许生成 2 个商品主体。
- 公共图里的数量不能覆盖 SKU 自己的数量。
- SPU 视觉母版只统一背景、构图、光影、版式，不统一或混淆 SKU 的件数、套装内容、配件组合。

示例：

```json
{
  "skus": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood face with pale yellow frame, single pack"
    },
    {
      "sku_id": "sku_b",
      "sku_label": "B (13 inch)",
      "sku_delta": "dark wood face with dark brown frame, set of 2"
    }
  ],
  "sku_images": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood face with pale yellow frame, single pack",
      "base64_list": ["<SKU A image base64>"],
      "image_names": ["sku-a-main.jpg"]
    },
    {
      "sku_id": "sku_b",
      "sku_label": "B (13 inch)",
      "sku_delta": "dark wood face with dark brown frame, set of 2",
      "base64_list": ["<SKU B image base64>"],
      "image_names": ["sku-b-main.jpg"]
    }
  ]
}
```

## `/api/spu/write-options`

用途：AI 帮写 SPU 视觉方案。适合在不知道该商品应该用什么视觉风格时先调用。

方法：`POST`

关键入参：

```json
{
  "analyzer": "doubao",
  "platform": "ozon",
  "platformLabel": "Ozon",
  "lang": "ru",
  "langLabel": "Russian",
  "product_name": "挂钟",
  "spu_id": "AL-599949895671",
  "extra_info": "长宽都是30cm",
  "base64": "<optional public image base64>",
  "base64_list": ["<optional public reference base64>"],
  "skus": [],
  "sku_images": [],
  "sku_image_policy": "uploaded_images_are_spu_level_references_unless_explicitly_grouped",
  "sku_reference_note": "全局上传图作为 SPU 公共结构与风格参考；SKU 上传区图片归属对应 SKU。未分组图片不能自动断定属于某个 SKU。"
}
```

返回：

```json
{
  "analyzer": "doubao",
  "options": [
    {
      "title": "...",
      "style_name": "...",
      "content": "..."
    }
  ]
}
```

使用建议：把运营选中的 `content` 合并进后续 `/api/spu/design-plan` 的 `extra_info`。

## `/api/spu/design-plan`

用途：生成 SPU 级视觉母版。

方法：`POST`

关键入参：

```json
{
  "analyzer": "doubao",
  "ratio": "3:4",
  "platform": "Ozon",
  "lang": "Russian",
  "mode": "set",
  "product_name": "挂钟",
  "image_count": 4,
  "type_counts": {
    "main": 1,
    "selling_point": 1,
    "scene": 1,
    "size": 1
  },
  "text_enabled": true,
  "extra_info": "长宽都是30cm。每个SKU保持相同背景、构图、商品位置、光影和信息区，只替换SKU自身颜色。",
  "base64": "<optional public image base64>",
  "base64_list": [],
  "sku_images": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "base64_list": ["<SKU A image base64>"]
    },
    {
      "sku_id": "sku_b",
      "sku_label": "B (13 inch)",
      "base64_list": ["<SKU B image base64>"]
    }
  ]
}
```

返回：

```json
{
  "analyzer": "doubao",
  "design_plan": {
    "design_specs": "...",
    "spu_visual_master": "...",
    "sku_delta_rules": "...",
    "category_visual_strategy": "...",
    "images": []
  }
}
```

注意：

- `image_count` 是每个 SKU 要生成的图片数量，不是总图片数量。
- 总图数大约等于 `SKU 数量 × image_count`。
- 如果只是先做视觉小样，可以把 `image_count` 设为 2，并只分配 `main`、`selling_point`，确认风格后再跑完整套图。
- 后端会把 `spu_id`、`skus`、SKU 数量/套装差异、`sku_image_policy` 和 `sku_reference_note` 自动合并进分析阶段的 `extra_info`，让母版分析先知道这是一个多 SKU 系列。
- 如果前面调用过 `/api/spu/write-options`，把运营选中的方案文本放进这里的 `extra_info`。该内容会继续传到 `/api/spu/prompts`，参与最终生图提示词拼装。

## `/api/spu/prompts`

用途：把 `design_plan` 拆成最终生图提示词。

方法：`POST`

关键入参：

```json
{
  "design_plan": {},
  "skus": [
    {
      "sku_id": "sku_a",
      "sku_label": "A (13 inch)",
      "sku_delta": "light wood face with pale yellow frame"
    },
    {
      "sku_id": "sku_b",
      "sku_label": "B (13 inch)",
      "sku_delta": "dark wood face with dark brown frame"
    }
  ],
  "ratio": "3:4",
  "size": "1024x1360",
  "model": "gpt-image-2",
  "text_enabled": true,
  "product_name": "挂钟",
  "platform": "Ozon",
  "lang": "Russian",
  "mode": "set",
  "type_counts": {
    "main": 1,
    "selling_point": 1,
    "scene": 1,
    "size": 1
  }
}
```

返回：

```json
{
  "prompts": [],
  "prompt_groups": [],
  "spu_context": {
    "sku_count": 2,
    "image_count_per_sku": 4,
    "total_prompt_count": 8,
    "layout_slots": []
  },
  "skus": []
}
```

重要：后续调用 `/api/spu/generate` 时，必须把 `prompts`、`prompt_groups`、`skus` 原样传回去。

`prompt_groups` 决定每条 prompt 属于哪个 SKU。如果丢失或改错，系统就无法正确使用对应 SKU 的图片蓝图。

当前 prompt 生成逻辑是：

1. 使用同一个 `design_plan.spu_visual_master` 作为 SPU 级视觉母版。
2. 对每个 SKU 单独生成一组 prompt。
3. 每条 SKU prompt 都会拼入：
   - `[SPU VISUAL MASTER]`：统一背景、构图、光影、镜头、版式。
   - `[CURRENT SKU PROMPT SET]`：声明当前 prompt 只服务当前 SKU。
   - `[SKU CONTENT LOCK]`：锁定当前 SKU 的数量、套装内容、配件组合等关键事实。
   - `[USER / AI WRITE OPTION]`：来自 `extra_info` 的运营方案或 AI 帮写方案。

所以另一个 agent 不需要自己拼母版和 SKU 差分，只要按接口顺序传参即可。

## `/api/spu/copy-check`

用途：检查设计方案和提示词中的潜在文案风险。

方法：`POST`

入参：

```json
{
  "design_plan": {},
  "prompts": [],
  "lang": "ru",
  "langLabel": "Russian",
  "text_enabled": true
}
```

返回是检查报告。该接口不会生图，也不会影响任务状态。

## `/api/spu/generate`

用途：提交 SPU 生图任务。

方法：`POST`

关键入参：

```json
{
  "provider": "t8star",
  "base64": "",
  "base64_list": [],
  "base64_is_public_reference": true,
  "prompts": [],
  "prompt_groups": [],
  "design_plan": {},
  "platform": "ozon",
  "platformLabel": "Ozon",
  "country": "russia",
  "countryLabel": "Russia",
  "lang": "ru",
  "langLabel": "Russian",
  "ratio": "3:4",
  "size": "1024x1360",
  "product_name": "挂钟",
  "spu_id": "AL-599949895671",
  "skus": [],
  "sku_images": [],
  "text_enabled": true
}
```

返回：

```json
{
  "job_id": "spu_xxxxxxxxxxxx",
  "total": 8,
  "status": "queued"
}
```

字段说明：

- `provider`: 推荐测试用 `t8star`，也支持 `synvow`、`apimart`、`t8star_url`。
- `base64`: 公共主参考图，可为空。
- `base64_list`: 其他公共参考图，可为空。
- `base64_is_public_reference`: 建议固定传 `true`。
- `sku_images`: 必须传 SKU 分组图片，保证每个 SKU 用自己的参考图作为蓝图。生成阶段如果当前 SKU 有专属图，只会把当前 SKU 图传给 gpt-image2；公共图不会再混入该 SKU 的生成请求，避免公共图刚好是另一个 SKU 时带偏。
- `prompt_groups`: 必须从 `/api/spu/prompts` 原样传入。

## `/api/spu/job/{job_id}`

用途：轮询生图任务。

方法：`GET`

返回关键字段：

```json
{
  "job_id": "spu_xxxxxxxxxxxx",
  "status": "generating",
  "done": 2,
  "failed": 0,
  "total": 8,
  "results": [
    {
      "success": true,
      "url": "https://..."
    }
  ],
  "prompts": [],
  "design_plan": {},
  "skus": [],
  "sku_images": [],
  "prompt_groups": []
}
```

当 `status` 为 `done` 时任务结束。`results` 顺序和 `prompts` 顺序一致。

## 历史接口

- `GET /api/spu/history`
- `GET /api/spu/history/{job_id}`
- `DELETE /api/spu/history/{job_id}`
- `DELETE /api/spu/history`

这些接口只管理 SPU 历史，不影响快速模式和专业模式历史。

## Ozon Agent 最小可用流程

1. 准备 `skus` 和 `sku_images`。
2. 用 SKU 图和公共图调用 `/api/spu/write-options`，让 AI 生成视觉方案。
3. 将选中的方案内容写入 `extra_info`。
4. 调 `/api/spu/design-plan`，生成 `design_plan`。
5. 调 `/api/spu/prompts`，得到 `prompts`、`prompt_groups`、`spu_context`。
6. 调 `/api/spu/generate`，原样传入 `prompts`、`prompt_groups`、`skus`、`sku_images`。
7. 轮询 `/api/spu/job/{job_id}`。
8. 下载 `results[].url`，按 `prompt_groups` 归档到对应 SKU。

## 小样测试建议

当前系统没有单独的 AB 测试接口模式。

如果只想低成本看 SPU 统一性，可以在 `/api/spu/design-plan` 阶段控制：

```json
{
  "image_count": 2,
  "type_counts": {
    "main": 1,
    "selling_point": 1
  }
}
```

这样 2 个 SKU 会生成 4 张图，观感上类似 A/B 对照，适合先判断系列统一性。确认可用后，再把 `image_count` 提高到正式数量，例如 4、5、6。

不要在 `/api/spu/prompts` 返回后随意截断 `prompts`，除非同时正确重排 `prompt_groups`。否则 SKU 图归属会错。

## 常见错误

### 1. SKU 图放到了公共图里

结果：系统会把它当公共参考，可能影响其他 SKU。

正确做法：SKU 差异图放入 `sku_images`。

如果公共图里刚好是 SKU B 的图片，但正在生成 SKU A，系统只会把公共图当结构/信息参考；真正生成 SKU A 时仍以 SKU A 的 `sku_images` 为蓝图。

### 2. `sku_id` 对不上

结果：某个 prompt 找不到对应 SKU 图，会退回公共参考图。

正确做法：`skus[].sku_id` 和 `sku_images[].sku_id` 必须一致。

### 3. 丢失 `prompt_groups`

结果：生成阶段无法知道每条 prompt 属于哪个 SKU。

正确做法：`/api/spu/prompts` 返回的 `prompt_groups` 原样传给 `/api/spu/generate`。

### 4. 参数被 AI 乱写

处理方式：把真实参数写进 `extra_info`，例如 `长宽都是30cm，不允许生成33cm或34cm`。当前 SPU prompt 已有参数真实性锁定，但明确输入会更稳。

### 5. 单只装和两只装被混淆

处理方式：把数量写进每个 SKU 的 `sku_delta`，例如：

```json
[
  { "sku_id": "sku_a", "sku_label": "A 单支装", "sku_delta": "1支装，only one racket" },
  { "sku_id": "sku_b", "sku_label": "B 双支装", "sku_delta": "2支装，set of 2 rackets" }
]
```

不要只在公共 `extra_info` 里写“有单支和双支”，否则模型可能不知道每个 prompt 应该锁哪个 SKU。

### 6. 同图型还不够统一

处理方式：在 `extra_info` 里加更硬的版式描述，例如：

```text
同一 SPU 下所有 SKU 的第1张主图必须使用相同商品位置、商品比例、标题位置、角标位置和底部图标区；第2张卖点图必须使用相同标题区、产品位置、标注线数量、标注线方向和参数角标位置。
```

## 本轮挂钟测试结论

测试 SPU：`AL-599949895671`

SKU：

- `A (13 inch)`: 浅木纹/浅黄色边框
- `B (13 inch)`: 深木纹/深棕色边框

T8 测试结果目录：

```text
generated/spu_wall_clock_AL-599949895671_t8_slot_lock_20260604
```

结论：

- SKU A/B 的商品差异能对应到各自参考图。
- 整体观感已经能作为 A/B 小样对照使用。
- 参数乱跳问题明显改善，已基本锁定到用户输入的 `30cm`。
- 同图型版式仍不能做到完全镜像，但当前统一性已经可用于判断 SPU 模式是否适合进入 Ozon 上架链路。
