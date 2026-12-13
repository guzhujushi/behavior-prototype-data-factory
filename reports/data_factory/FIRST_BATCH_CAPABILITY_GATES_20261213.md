# 首批能力集合三门 scoped 验收（路线 B，工单 08 前置，2026-12-13）

## 结论（先行）

- 首批能力集合物化为三项：`core-seeds` / `w5-oracle-receipt` / `c2a-offline-batch`（机器可读清单 `FIRST_BATCH_CAPABILITY_SET_20261213.json`，baseline `ece456c`）。
- 三门 verdict：**门 2 = PASS**（10 个核心种子 10/10 本地执行资格）；**门 1 = PENDING_USER**（决定包与模拟已全通，真实签发待用户前端逐项确认，真实晋升 0，不得写成 PASS 冒充已晋升）；**门 3 = PENDING_USER**（04/07 消费者侧就绪，无 Primitive 被正式安装，安装侧待用户决策）。
- 本验收是 scoped 验收，不是正式准入/安装/晋升签发：`real_promotion_events=0`、`formal_admission=false`、`formal_installation=false`、`training_eligible=false`。
- chain / M7 / flatten 不在本集合依赖内（论证见下节）；三者均保持未晋升、未准入、未安装，原正确性标准与冻结分母不变。
- 对工单 08：硬前置为本清单＋门 2＋门 3 消费者侧＋10 题逐题受审契约；01 前端真实签发与各类正式决策可并行，不阻塞 08。

## 首批集合定义

- 任务面：TODO.md「推荐执行顺序（2026-12-12 路线 B）」第 6 项「08 C1 一次建 10 题——4 组合+2 query+2 recovery+2 纯 BIR，一次建设并验收」；第 5 项即本次「首批能力集合三门验收——按版本化能力集合核门 1/2/3（D1）」。
- 种子面：10 个纯种子逐字取自 `reports/data_factory/CORE_SEED_EXECUTION_20261213.json` 的 `results[].operations` 展平集合：`int.clamp_nonnegative`、`int.absolute`、`int.increment`、`str.strip`、`str.upper`、`str.length`、`int.to_text`、`list.int_count`、`list.int_sum`、`int.checked_divide`。
- 能力项与限额（与 JSON 一致）：
  - `core-seeds`：local qualification probe 10/10 PASS；资格不等于逐卷 admitted、安装或训练用途。
  - `w5-oracle-receipt`：`behavior_proto.oracle_receipt.assess` 与 `behavior_proto.validator.validate` 的 EVIDENCE.INDEPENDENT 已提交；仅单 BIR 函数正式源回执，不提供 E3，fixture/演示域不受理。
  - `c2a-offline-batch`：`data_factory.teacher_batch.run_batch`（c1-batch-v1 manifest）已提交；公私 Store 分离、幂等恢复、`training_eligible=False`。

## 逐门验收

### 门 1：candidate_promotion —— verdict: PENDING_USER

- needs：首批任务不消费 12 个候选中任何晋升状态；本门需要决定包可审＋模拟全通记录＋真实签发时用户前端逐项确认（与 08 并行）。
- evidence：`reports/data_factory/GATE1_REVIEW_PACKET_20261213.md`（12 份决定单及证据，TODO.md 工单 01 项）；`reports/data_factory/GATE1_SIMULATION_REUSABLE_20261213.md`（临时 Store 内 12/12 模拟 Verified、12/12 模拟 Reusable）。
- gap：真实晋升事件 0。`GATE1_SIMULATION_REUSABLE_20261213.md`「隔离与真实 Store 核验」节：真实 `data/index.sqlite` 只读核验 `primitive_promotions 0`、`primitive_states {'Candidate': 12}`；同报告结论节原文：「这仍只是前端真实审核前的模拟演练，**没有任何候选被真实晋升**。真实签发时每项的独立复用判定仍须用户在前端逐项确认，不能由模拟结果替代。」
- 说明：证据与模拟已通，真实签发 PENDING_USER。本门不写成 PASS，避免把模拟晋升写成已晋升。

### 门 2：seed_qualification_or_admission —— verdict: PASS

- needs：首批 10 题所用 10 个核心种子的本地真实执行资格（bind/prepare/verify）；新增 Primitive 的逐卷正式准入（dossier `admitted` 字段）是独立用户决策边界，不在首批范围。
- evidence：`reports/data_factory/CORE_SEED_EXECUTION_20261213.json`（逐种子 `certification`、`worker`、`receipt`、`allowed_use` 字段）与 `reports/data_factory/CORE_SEED_EXECUTION_20261213.md`。
- 资格范围与准入边界：10/10 纯种子在 CPython 本地 worker 上 bind/prepare/verify 全过（合计 20 次有限用例检查），每行 `allowed_use` 均为 `local qualification probe`——这是隔离的执行资格盘点（02 报告原文：「用途为隔离的执行资格盘点；未登记新任务或安装」），不是正式准入；逐卷 `admitted` 仍按 P42 流程由用户单独决定，本报告不改任何 dossier 的 `admitted` 字段。组合/recovery 语义已有真实执行证据：JSON `results[10]` 三步组合（str.strip→str.length→int.increment）2 例 PASS，去掉第一步后业务比较返回 FAIL（`omitted_step: "FAIL"`）。
- gap：null——首批所需范围内（10 种子 × 本地资格）无缺口；11 次陈旧契约拒绝、11 次未列清单绑定均未获 PASS，负例同样成立（02 报告）。
- verdict：PASS（仅就本门 declared scope：local qualification probe）。

### 门 3：installation_consumers —— verdict: PENDING_USER

- needs：以路线 B 门 2/门 3（B2/B3）机制为底，首批实际消费者入口 = 04 W5 独立 Oracle 回执＋07 C2a 离线批次入口；不要求正式安装，但须如实保留「未正式安装」事实且失效/撤销证据位置可指。
- evidence（消费者）：`reports/data_factory/W5_PURE_BUSINESS_RECEIPT_20261213.md`「调用与信任」节——`behavior_proto.oracle_receipt.assess` 核对回执仍在外部授权集合内且 source/bundle/契约一致，`behavior_proto.validator.validate` 只在 final 阶段记录 EVIDENCE.INDEPENDENT；`reports/data_factory/C2A_TEACHER_BATCH_ACCEPTANCE_20261213.md`——`data_factory.teacher_batch.run_batch` 定向 8/8、全量双模各 575 项 OK。
- 未正式安装的事实：`formal_installation=false`，本集合不安装任何 Primitive；12 个候选仍全部 Candidate（门 1 evidence 同上）。
- 失效/撤销证据位置：`tests/test_business_receipt.py`（撤销、篡改、错误计数、fixture 与源码/Provider 变化均拒绝旧回执）；W5 报告「调用与信任」节原文「撤销时移除批准键，Oracle 或实现替换时重新计算 scope」；C2a 侧「BLOCKED 不重试语义」节（同 run_id 重跑只回放已存 summary，改 manifest 与不可变 batch-input 记录冲突被直接拒绝）。
- verdict：PENDING_USER——消费者侧就绪（不构成 08 缺口），正式安装侧是独立用户决策，待用户拍板；未安装事实如实保留，不写成已安装。

## chain / M7 / flatten 为何不在本集合依赖内

- 首批任务面不含它们：10 题 = 4 组合＋2 query＋2 recovery＋2 纯 BIR（TODO.md 第 6 项）。组合题按 02 报告「首批建议审查 str.strip、str.length、int.increment 的类型化组合能力。该三步机制已实际执行」的机制执行，即已资格化种子的多步组合（`CORE_SEED_EXECUTION_20261213.json` `results[10]`）。
- 数据形态不触发迭代器/状态语义：10 个种子的 `inputs`/`output` 全部是 `int`/`str`/`list` 类型化值（见 `CORE_SEED_EXECUTION_20261213.json` 各行），全程无迭代器对象被消费或跨步骤持有。
- chain：`from_iterable` 的本质语义是对「迭代器的迭代器」做内部迭代器消费/推进，属有状态迭代原语；首批无任何这样的输入，也不调用它。chain 现状是 `admitted=false`（TODO.md 状态 2026-12-12；`reports/data_factory/P42_CAPABILITY_AUDIT_20261205.md`），即**未晋升**，本集合不依赖、也不宣称其通过。
- M7：有状态正式闭环，仍 BLOCKED（TODO.md 状态 2026-12-12；`reports/data_factory/P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md`）；首批无有状态任务，且 W5 报告原文「此处没有真实状态安装，不能宣布 chain、M7 或 flatten 验收通过」。
- flatten：闭环 G1–G4 的 G4 准入章只由用户盖（`reports/data_factory/FLATTEN_MINIMAL_CLOSED_LOOP_PLAN_20261203.md`），三试点 coverage 仍 0/7、0/56、0/16（TODO.md 状态 2026-12-12，coverage 口径冻结）；首批组合题用的是上面的三步组合机制，不是 flatten 语义。
- 状态澄清：三者在本集合中仅作为 excluded_dependencies 记录（`required_for_first_batch=false`），保持未晋升/未准入/未安装；TODO.md 2026-12-12 调整记录：「chain/M7/flatten 为独立研究验收目标，原正确性标准与冻结分母不变」。

## 对工单 08 的放行条件

硬前置（08 开工前必须满足）：

1. 本 scoped 验收落档：`FIRST_BATCH_CAPABILITY_SET_20261213.json`＋本报告＋`tests/test_first_batch_gates.py` 自检通过。
2. 门 2：10 个核心种子 10/10 本地执行资格（已满足，02 报告）。
3. 门 3 消费者侧：04 W5 回执入口与 07 C2a 批次入口可用且各自全量双模绿（已满足，W5/C2a 报告）。
4. 08 的 10 题任务定义与每题受审契约——02 报告原文「具体四道组合题仍须具备独立业务意义与每题受审契约」；此项是 08 自身工作，未满足。

可并行（不阻塞 08）：

- 门 1 真实签发：12 个候选的用户前端逐项确认（PENDING_USER；模拟结果不能替代）。
- 正式准入（门 2 的逐卷 admitted 边界）与正式安装（门 3 安装侧）等用户决策。
- 05 E3、06 有状态闭环、10 逆向转译扩展、11 单能力语义晋升（TODO.md「按真实依赖穿插」）。

## 本工单产物与自检

- 新增：`reports/data_factory/FIRST_BATCH_CAPABILITY_SET_20261213.json`、`reports/data_factory/FIRST_BATCH_CAPABILITY_GATES_20261213.md`、`tests/test_first_batch_gates.py`。
- 自检：`.venv-df/bin/python -m py_compile tests/test_first_batch_gates.py`；`.venv-df/bin/python -m unittest tests.test_first_batch_gates -v`。
- 未改冻结 wire/coverage/标准/历史报告/保留集；未跑全量测试；未做 git 操作；付费/训练/正式导出保持关闭；未写任何“用户已确认”表述。
