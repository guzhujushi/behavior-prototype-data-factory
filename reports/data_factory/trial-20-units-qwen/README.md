# 20 单元 qwen 全量试产

与 chat 轮同一套冻结输入（`trial-20-units` 的 `inputs.json`）、同一条全链路、同一 360 秒超时、每单元一步、无重试或 provider 回退。唯一差别是教师模型：学校 API `qwen`（按学校邮件，Qwen3.8-27B 的调用名就是 `qwen`）。正式导出关闭，训练数据 0 行。目的：与 chat 轮在同一 20 单元上比分数。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-qwen/run.py --live --root <新的可写Store绝对路径>
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。新实验需独立输出目录和 Store。

## 审核

逐条审核由 Muse 做（按 scorer 机械量 + 校验器），不由作者自审。审核文件见上级 `REVIEW_CHAT_VS_QWEN_v0.1.1.md`（含本轮逐条审核与两轮对比）。
