# 工单 07 C2a 离线入口验收报告（2026-12-13）

## 范围

`data_factory/teacher_batch.py`（Astra 所写，Muse 核验并补测试验收）：
版本化 C1 manifest 批次入口，私有评估 Store 与输出 Store 分离；离线
fixture transcript 与 operator 注入的学校 live client 两条路；live 仅
免费 provider + 已批准 manifest；幂等恢复不盲目重发；全程
`training_eligible=False`。不启用付费、训练或正式导出。

## 机制修复（单独列明）

核验中发现 `FixtureTeacher` 两个真 bug，已最小修复：

1. **transcript 位置**：原实现按 Harness 的 `call_index` 取 transcript，
   但 Harness 的 turn 计数每 sample 重置，导致每个 candidate 都重放
   第一条输出（IMPLEMENT 反复、VERIFY/CLOSE 永不到达，终局 BLOCKED/
   BUDGET）。改为 FixtureTeacher 内部顺序消费（与现有测试
   SequenceProducer 同款），并实现 `runtime_state`/
   `restore_runtime_state` 供 Harness checkpoint 恢复。
2. **base_revision 戳**：静态 transcript 无法预计算 revision 链，原样
   提交会在第二步起被判 “proposal differs from current context”。
   改为提交时盖当前 visible 的 `base_revision`（ScriptedPolicy 同款）；
   action/target/obligations/params 等语义内容保持作者原样。

修复后离线端到端：IMPLEMENT→VERIFY→CLOSE，终局 PASS、
`business_verified=True`，action_counts BIND 2 / IMPLEMENT 1 /
VERIFY 1 / CLOSE 1。

## 定向测试（新增 tests/test_teacher_batch.py，8 项）

- 离线 fixture 端到端 PASS，`training_eligible=False`。
- 同 run_id 重跑幂等恢复：结果一致、workspace_events 不新增。
- manifest 非法拒绝：版本错、空 jobs、重复 ID、字段集多/少、空 ID。
- 输出与评估 Store 同根拒绝；`max_money>0` 拒绝；离线缺 transcripts 拒绝。
- live 守卫拒绝：未批准 manifest、transcripts 与 live 混用、非
  ExplorationClient、付费 provider、正付费预算、network 未显式启用
  （构造真实 ExplorationClient 但守卫在任何请求前拒绝，无网络调用）。
- 私有绑定不一致（task_digest / base_revision / 义务覆盖）→ BLOCKED，
  且结果不泄漏期望值。
- BLOCKED 不重试语义（见下）。
- FixtureTeacher 顺序消费、revision 盖戳、runtime_state 恢复、耗尽报错。

结果：8/8 通过（41.8s）。

## BLOCKED 不重试语义

同一 run_id + 同一签名重跑只回放已存 summary（含 BLOCKED），不重发。
同一 run_id 下改 manifest 会与不可变 batch-input 记录冲突并被直接
拒绝（ValueError）。恢复路径是修复后换新 run_id 重跑——已由定向
测试覆盖（新 run_id 下 PASS）。

## 全量验收

- 全量双模 normal：575 项，OK（skipped=1，既有 DF_T21），620.1s
- 全量双模 optimized（-O）：575 项，OK（skipped=1），615.8s
- D1/D2：AGENTS.md 命令 rc=0，6 项 OK（0.44s）
- 冻结审计：全量套件通过即含冻结检查，期望 0 违规。

## 测试改动清单

- 新增：`tests/test_teacher_batch.py`（8 项，见上）。
- 修改/跳过/放宽既有测试：无。
- 源文件改动：`data_factory/teacher_batch.py` 新增（Astra）+ 上述两处
  FixtureTeacher 修复（Muse）。
