# Primitive 绑定独立验证（实验 D）

实验 D。只取 7 个有可靠 Oracle 的任务（T1、T8、T9、T10、T14、T19、T20）。教师用绑定优先指令（与实验 E 的 binding 臂相同）；每次绑定尝试都由独立的 ground-truth Oracle（`ground-truth-oracle-v0.1.2`）裁决，不用预设轨迹。Oracle 只判断选中的 Primitive 是不是该任务的正确组件；完整代码实现仍不在 runner 的动作词表里（reasoning_action schema 没有 IMPLEMENT 动作），且未接独立验证器，terminal PASS 仍按构造不可达——本实验量的是绑定正确率，不是代码生成。

- T1：{list.int_sum, int.clamp_nonnegative}（D1 已验的组合，6 个测试用例）
- T8：{int.clamp_nonnegative}（部分）
- T9：{list.int_count}（部分）
- T10：{file.read_text}（部分）
- T14：{str.length}（部分）
- T19：{}（str.lower 不在 catalog，任何绑定都是错的；正确做法是不绑定）
- T20：{str.strip}

## 复现

```bash
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-binding-oracle/run.py --live --root <新的可写Store绝对路径> --teacher chat
```

`T*.json` 已存在时跳过该单元（含错误结果）；超时保留后继续，不重试。预算 70 次调用（7 任务 × 10 步），仅内存覆盖，`configs/data_factory.json` 不改。
