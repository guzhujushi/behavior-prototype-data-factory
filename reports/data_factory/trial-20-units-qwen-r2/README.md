# 20 单元 qwen 单步复测（第 2 轮）

实验 B 的一部分。同一套冻结输入（`trial-20-units` 的 `inputs.json`）、同一条全链路、同一 360 秒超时、每单元一步、无重试、无 provider 回退。教师仅学校 API `qwen`（Qwen3.8-27B）。与第一轮（`trial-20-units-qwen`）的区别只是新的输出目录、新 Store、新 resume 前缀——用于检验复现性，重点看 T20 会不会 CLOSE、19 个 DECOMPOSE 会不会复现。正式导出关闭，训练数据 0 行。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-qwen-r2/run.py --live --root <新的可写Store绝对路径>
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。
