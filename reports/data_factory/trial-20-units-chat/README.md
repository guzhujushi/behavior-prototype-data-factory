# 20 单元 deepseek-chat 全量试产

默认教师已改为 chat（`configs/.env` 的 `UNIVERSITY_MODEL=deepseek-chat`）。本目录把 20 个单元（与 `trial-20-units` 同一套冻结输入）全量重跑一遍，教师仅学校 API `deepseek-chat`，超时 360 秒，每单元一步，无重试或 provider 回退。正式导出关闭，训练数据 0 行。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-chat/run.py --live --root <新的可写Store绝对路径>
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。新实验需独立输出目录和 Store。

## 审核

逐条审核由 Muse 做（按 scorer 机械量 + 校验器），不由作者自审。审核文件见上级 `REVIEW_CHAT_VS_QWEN_v0.1.1.md`（含本轮逐条审核与两轮对比）。
