# T8Star 提交超时与结果延迟修复报告

生成时间：2026-05-20

## 现象复盘

你截图里的情况主要有两个问题：

- 生成数量是 3，但 T8Star 后台只看到 2 个任务。
- T8Star 后台 10:05 左右已经完成，但前端 10:08 左右才拿到图片。

## 定位结果

### 1. 三个任务只提交成功两个

本次新增多图传输后，T8Star 直连接口会把多张参考图以 Data URI 数组写进 JSON：

```json
"image": ["data:image/...", "data:image/..."]
```

当 3 个提示词并发提交时，等于同时上传 3 份大 JSON。截图里的错误：

```text
Connection aborted
TimeoutError: The write operation timed out
```

说明请求在写入阶段超时，并不是 T8Star 任务生成失败。因此服务端只实际收到部分任务，后台只显示 2 条任务记录。

### 2. 后台完成后前端延迟拿到

轮询拿到 T8Star 的 `image_url` 后，原代码会先尝试把远端图片下载到本地 `/generated`，下载完成后才更新任务结果。

如果远端图片下载慢、连接重置或超时，前端会被这个本地缓存步骤拖住。截图里最终返回的是外部 URL，也说明本地缓存失败后才降级返回。

## 已修复

### T8Star 多图提交限流

当 provider 为 `t8star` 且参考图多于 1 张时，提交阶段改为单路提交，避免多个大 JSON 同时写入导致部分任务丢失。

### T8Star 提交超时放宽

T8Star 提交超时从单一 `60s` 调整为：

```python
timeout=(30, 180)
```

给大图/多图 JSON 写入更多时间。

### 结果先返回，缓存异步执行

轮询到 `image_url` 后，现在会立即更新前端结果，不再等待远端图片下载到本地。

本地缓存改为后台线程异步执行：

- 前端先拿到图片 URL。
- 缓存成功后，历史记录和状态会更新为本地 `/generated/...`。
- 缓存失败也不会阻塞用户查看结果。

### 前端轮询立即启动

提交拿到 `job_id` 后不再先等 10 秒，改为立即查一次状态，然后再按 10 秒间隔继续轮询。

## 自测结果

已通过：

```text
python -m compileall -q app.py services tests
node --check static/js/app.js
python -m unittest discover -s tests -v
```

测试结果：16 项通过。

## 后续建议

如果还要进一步降低 T8Star 直传大图的提交风险，可以新增一个“自动使用 URL 上传多图”的策略：多图时先把参考图上传成 URL，再提交 URL 数组，避免 Data URI 大 JSON。当前先做了最小风险修复，保持你选择 `T8Star` 时的接口路径不变。
