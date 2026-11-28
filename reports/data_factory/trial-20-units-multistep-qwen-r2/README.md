# 20 单元多步推理 qwen 补跑（T8–T20）

实验 C 的补跑。第一轮 qwen 多步在 T7 之后撞上学校 API 的 429 限流（13 次尝试均 429，见 Store 证据），T8–T20 全部 NOT_RUN。本目录只补跑这 13 个单元：同一套冻结输入、同一条全链路、同一 360 秒超时、每任务 10 步、无重试、无 provider 回退。新的输出目录、新 Store、新 resume 前缀；T1–T7 的结果以第一轮（`trial-20-units-multistep-qwen`）为准，不重跑。正式导出关闭，训练数据 0 行。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-multistep/run.py --live --root <新的可写Store绝对路径> --teacher qwen --units T8,T9,T10,T11,T12,T13,T14,T15,T16,T17,T18,T19,T20 --out trial-20-units-multistep-qwen-r2
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。预算 130 次调用（13 任务 × 10 步）。
