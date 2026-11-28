# 20 单元策略对照（单步）

实验 E。同一套冻结输入、同一条全链路、同一 360 秒超时、单步、无重试、无 provider 回退。唯一的对照变量是任务描述里附加的策略指令（系统提示词绝不改动：改提示词会让 verify_run 失效，且策略必须作为受控输入变化、而非提示词变化）。每臂各自的输出目录与 Store。

- `trial-20-units-strategy-chat-default`：无指令（对照组）
- `trial-20-units-strategy-chat-query`：查询优先（先 REQUIRE 问清缺失事实）
- `trial-20-units-strategy-chat-decompose`：分解优先（先 DECOMPOSE）
- `trial-20-units-strategy-chat-binding`：直接绑定优先（先用 Primitive ID 做 REQUIRE 绑定；无可绑 Primitive 时用 REQUIRE 说明）

注意：策略指令附在描述末尾，会轻微改变 BM25 的检索查询。复核时应比对各臂的 retrieval 证据与离线基线是否一致。

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units-strategy/run.py --live --root <新的可写Store绝对路径> --teacher chat --strategy <default|query|decompose|binding>
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。
