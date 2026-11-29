# 系统模块边界表（建议版）

这份文档记录当前代码库的重构边界。核心目标只有一个：

- prompt 只保留一套共享编译器
- 图像来源 / provider 只保留一套共享接入层
- 模型差异只放在很薄的请求适配层
- SPU / professional 只作为策略配置，不再各写一套引擎
- 总体代码量不要因为重构继续膨胀

## 总原则

1. prompt 是编译产物，不是源文本。
2. 参考图、SKU 图、公共风格图要有明确角色边界。
3. 一次性出图是主路径，reroll 只是重试，不是精确修图。
4. 路由层只做参数校验、请求组装、错误返回。
5. 任何“看起来很像但只是参数不同”的逻辑，都优先合并。

## 边界表

| 区域 | 当前相关文件 | 建议边界 | 共享核心 | 保留模式差异 | 保留模型 / provider 适配 | 备注 |
| --- | --- | --- | --- | --- | --- | --- |
| Prompt 编译 | `services/professional_prompt_builder.py`, `services/spu_prompt_builder.py` | 合并成一套共享 prompt compiler，SPU / professional 只提供不同 policy profile | 是 | 是 | 否 | 这是最该先收拢的部分，重复最多，也最容易把规则写散 |
| Design plan 归一化 / 解析 | `services/professional_design_plan.py`, `services/spu_design_plan.py` | 合并成共享 design-plan 解析与归一化模块，保留少量 profile 差异 | 是 | 是 | 否 | 这里更像“数据标准化层”，不应按模式再写两份主流程 |
| 参考图策略 / SKU 锁定 | `services/spu_prompt_builder.py`, `services/spu_design_plan.py`, `spu_routes.py` | 抽成共享 reference policy，SPU 走更强约束，professional 走轻约束 | 是 | 是 | 否 | 公共图只做风格参考，SKU 图做主体真值，这是当前方向 |
| VLM QA / reroll 策略 | `services/professional_copy_check.py`, `services/spu_copy_check.py` | 合并成共享 QA pipeline，按模式切换检查项 | 是 | 是 | 否 | 这里适合做成“检查项列表 + 结果判定器”，不要写成两套流程 |
| 图像输入归一化 | `professional_routes.py`, `spu_routes.py`, `services/base.py` | 合并 base64 / url / `sku_images` 解析逻辑，统一成 shared image input parser | 是 | 否 | 否 | 现在两条路由里有重复的 `_normalize_analyzer` 和 `_build_image_urls` |
| Analyzer 选择 | `professional_routes.py`, `spu_routes.py` | 统一 analyzer selector，只保留不同模式的额外上下文注入 | 是 | 是 | 是 | `mimo` 这类差异应该表现为“请求适配”，不是复制一套业务逻辑 |
| 模型 HTTP 适配 | `services/doubao_vl.py`, `services/qwen_vl.py`, `services/mimo_vl.py` | 作为 vendor / model adapter 保留，但调用入口统一 | 部分 | 否 | 是 | 这里应该薄而稳定，只负责各家 API 的请求 / 响应格式 |
| SPU / professional analyzer 包装 | `services/professional_doubao_vl.py`, `services/professional_qwen_vl.py`, `services/spu_doubao_vl.py`, `services/spu_qwen_vl.py`, `services/professional_write_options.py`, `services/spu_write_options.py` | 这批文件应优先收敛为 profile 驱动的统一适配层 | 是 | 是 | 是 | 现在看起来是“按模式复制了一套模型封装”，这是最值得减法的地方 |
| Job 运行时 | `services/job_manager.py`, `services/professional_jobs.py`, `services/spu_jobs.py`, `app.py` | 抽出共享 job runtime，模式只保留命名空间或配置差异 | 是 | 是 | 否 | 目前 job orchestration 也出现了两套非常像的实现 |
| History 持久化 | `services/history_manager.py`, `services/professional_history.py`, `services/spu_history.py` | 共享 history store，模式仅影响存储命名或 TTL 策略 | 是 | 是 | 否 | 如果以后要隔离不同模式的历史，可以靠 key namespace，而不是复制类 |
| Provider submit / poll | `services/synvow.py`, `services/t8star.py`, `services/t8star_url.py`, `services/apimart.py` | 做成统一 provider interface，底层保留各家 adapter | 是 | 否 | 是 | 这里适合统一 submit / submit_secondary / poll 这三个动作 |
| 路由层 | `professional_routes.py`, `spu_routes.py` | 保持 thin route，只做请求校验、上下文拼装、异常返回 | 是 | 是 | 否 | 路由层不应再承载 prompt 规则和图片策略 |
| SPU 上下文注入 | `spu_routes.py` | 只保留 SPU 特有的 `spu_id`、`skus`、`sku_image_policy`、`sku_reference_note` | 否 | 是 | 否 | 这是 SPU 专属，不要散到 prompt builder 之外的多个地方 |
| 通用基础工具 | `services/base.py` | 继续作为共享工具集，必要时补充 image input / data uri / polling helpers | 是 | 否 | 否 | 这里应该是“少而稳”的基础能力，不要长成大杂烩 |

## 建议的目标结构

下面是建议的逻辑边界，不要求一次性改成完全同名目录，但职责最好往这个方向收：

```text
services/
  core/
    prompt_compiler.py
    design_plan.py
    reference_policy.py
    qa_pipeline.py
    image_inputs.py
    job_runtime.py
    history_store.py
    provider_router.py
  adapters/
    doubao_vl.py
    qwen_vl.py
    mimo_vl.py
  modes/
    professional.py
    spu.py
routes/
  professional_routes.py
  spu_routes.py
```

## 当前最值得先动的三刀

1. 先合并 `professional_prompt_builder.py` 和 `spu_prompt_builder.py` 的共同部分。
2. 再抽掉 `professional_routes.py` / `spu_routes.py` 里的重复图片输入解析。
3. 最后收拢 `professional_jobs.py` / `spu_jobs.py` 和 `professional_history.py` / `spu_history.py` 这种双份运行时。

## 这份表拿去问别的 agent 时，建议重点问的点

1. 哪些逻辑其实只是 profile 差异，但现在被拆成了两套独立引擎？
2. prompt compiler 是否能做到“一套核心 + 多个策略 profile”？
3. provider / model 适配能不能只保留请求格式差异，而不再复制业务流程？
4. job / history 的隔离，是否可以靠命名空间而不是复制实现？
5. 如果要控制总代码量，哪一层最适合先合并，哪一层必须保留薄适配？

