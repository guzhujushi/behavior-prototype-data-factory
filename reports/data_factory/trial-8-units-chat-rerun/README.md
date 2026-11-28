# 8 个超时单元 deepseek-chat 重跑

20 单元试产（`trial-20-units`）里 8 个单元在 360 秒内没拿到 reasoner 的输出（T4、T5、T6、T7、T9、T17、T18、T19）。本目录只重跑这 8 个，补全 20 单元的图，并验证原 3 个 CLOSE 单元（T5/T6/T9）。

## 改了什么、没改什么

- 只改教师模型：`deepseek-reasoner` → `deepseek-chat`（同为学校 API，免费额度）。
- 不改：冻结的 `inputs.json`（从 `trial-20-units` 读）、全链路（切片 → BM25 → M3 Runner → 准入）、360 秒超时、每单元一步、无重试、无 provider 回退、正式导出关闭。
- 新输出目录 + 新 Store；原 20 单元结果不覆写。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-8-units-chat-rerun/run.py --live --root <新的可写Store绝对路径>
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。

## 审核

逐条审核由 Muse 做（按 scorer 机械量 + 校验器），不由作者自审。审核文件见上级 `REVIEW_8_UNITS_CHAT_RERUN_v0.1.1.md`。
