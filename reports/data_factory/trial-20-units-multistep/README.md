# 20 单元多步推理（每任务 10 步预算）

实验 C。同一套冻结输入、同一条全链路、同一 360 秒超时、无重试、无 provider 回退。唯一差别是步预算：max_steps=10（单步试产为 1）。教师由 `--teacher {chat,qwen}` 选择，各自写各自的输出目录与 Store。记录完整轨迹（每一步的动作、门控、反馈、terminal、用量）与最终状态。

结构性预期（待证据验证）：试产未接独立验证器，VERIFY 恒回 UNKNOWN，CLOSE 永远到不了 terminal PASS；因此本轮的最终业务 PASS 应为 0，跑完看的是 BUDGET / UNKNOWN 的分布与教师在多步里的行为（重复提问、重复分解、过早 CLOSE），不是跑分。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-multistep/run.py --live --root <新的可写Store绝对路径> --teacher chat
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-multistep/run.py --live --root <新的可写Store绝对路径> --teacher qwen
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。
