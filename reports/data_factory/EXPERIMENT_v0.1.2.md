# 实验报告 EXPERIMENT_v0.1.2

**目的**：阅读最新开发报告、源码及 `REVIEW_CHAT_VS_QWEN_v0.1.1.md`，执行实验，重点暴露真实问题而非提高表面跑分。

**分支**：`exp-v012`（自 main `4f5c1cc`）。**正式导出关闭，训练数据 0 行。** 所有实验输出均为新目录，不覆盖旧数据。

**对照原则**：固定输入（原 20 单元冻结定义）、Catalog（12 项 L0）、Oracle、预算与环境。仅使用已授权的免费 API（学校致远一号 deepseek-chat / qwen）。不泄露参考答案，不执行未隔离的公网源码，不伪造证据。发现缺陷先保存证据，修复后用新 revision 复测，不混合统计。

**代码基线说明**：实验运行在 `exp-v012` 分支的工作区代码上，其中包含实验开始前（2026-11-29 00:29–00:52）已存在的未提交 v0.1.2 workspace 开发改动（`client.py`、`storage.py`、`scorer.py` 的增量改动 + 新文件 `workspace_v012.py`、`runner_v012.py` 等）。核实：这三处改动均为增量/泛化（`scorer.py` 纯新增，无删除；`storage.py` 只加了两个新 channel；`client.py` 把 `reasoning_action` 的特判泛化为 `ACTION_TASKS`），不改变试验走的 `reasoning_action` / `M3Runner` / `scorer.features` 路径；且实验期间（B 01:11 起）代码未再改动，全部试验跑在同一份代码上。

**本轮静态复核订正（未重跑）**：C/D/E 使用旧 M3Runner，不是新 Workspace/SearchRunner 的效果实验。旧入口现需显式 `--legacy-m3`；新入口为 `python -m data_factory.workspace_experiment`，不自动回落旧 Runner。下文旧结果保留，绑定计数和检索/选择指标已订正；新增 Runtime 修复均未测试，见 [修改报告](./RUNTIME_FIX_REPORT_v0.1.2.md)。

---

## 0. 总览

| 实验 | 状态 | 样本 | 核心结论 |
|---|---|---|---|
| A 回归 + 错误注入 + 读回 | 完成 | 164 测试 + 10 探针 | 全部通过；parquet 读回未验证（pyarrow 未装） |
| B 单步重测 r2 | 完成 | 20×2 教师 | chat 19/20 PASS，T20 CLOSE 第 3 次重现；qwen 20/20，0 翻转 |
| C 多步推理（10 步） | 完成 | 20×2 教师 | 终端 PASS 0/20（双教师）；chat 问循环，qwen 拆循环 |
| D 绑定 Oracle（7 任务） | 完成 | 7 任务，61 调用 | 绑定裁决 30/31 正确；教师常不绑定、绑定后重复不终止 |
| E 四策略对照 | 完成 | 4 臂 × 20 | 策略指令有效改变行为；query-first 阻止 T20 CLOSE；binding-first 诱出 11 次绑定尝试 |
| F 检索 top-k=1/2/4 诊断 | 完成 | 离线 + E/D | 组件命中率 5/6；E 绑定尝试准确率 4/11，D 裁决步骤通过率 30/31；未测 Best-of-N 或 Selection Gap |
| G 扩至 20 项目 / 100–300 单元 | 受阻 | — | 见 §7（两个原因，未跑） |

**总消耗**（B r2 + C + D + E，学校 API）：约 **856,357 tokens**，HTTP 计时约 5,233 秒（约 87 分钟）。分项见各节。

---

## 1. 实验 A — 回归、错误注入、数据集读回

### 1.1 回归测试

| 模式 | 结果 |
|---|---|
| 全量套件（正常） | **Ran 164 tests in 97.572s, OK (skipped=1)** |
| 全量套件（`-O`） | **Ran 164 tests in 96.777s, OK (skipped=1)** |
| d1-d2（D1/D2 Oracle） | **Ran 6 tests, OK** |
| 数据集导出测试（`test_*export*.py`） | **Ran 16 tests, OK** |
| 数据集模式测试（`test_*dataset*.py`） | 0 个文件（不是失败） |

套件从 132 增长到 164（新增 `test_workspace_v012.py` 32 个方法、`test_m1.py` 12 个）。唯一跳过是 T21（数据集 extras 缺失）。

### 1.2 错误注入探针（10 项，直接对 M3Workspace）

| 探针 | 输入 | 结果 |
|---|---|---|
| P1 | 错误的 base_revision | FAIL（正确拒绝） |
| P2 | 重复动作 | 先 PASS 后 FAIL（重复被拦） |
| P3 | DECOMPOSE 空 children | FAIL |
| P4 | DECOMPOSE 自指 child | FAIL |
| P5 | CLOSE 且 unknowns 未清 | UNKNOWN（被拦，未 PASS） |
| P6 | CLOSE 带 params | SCHEMA-REJECT（schema 层先拒） |
| P7 | REQUIRE 用 Primitive ID `str.strip`，无 oracle | UNKNOWN（无 oracle 时绑定不能 PASS） |
| P8 | VERIFY，无 verifier | UNKNOWN（终端 PASS 不可达） |
| P9 | DEFER 带 params | SCHEMA-REJECT |
| P10 | 不支持的动作 `IMPLEMENT` | SCHEMA-REJECT（schema 里没有 IMPLEMENT） |

**结论**：10/10 全部 fail-closed。P7/P8 证实了本报告的核心结构性发现：不接 oracle/verifier 时，绑定与终端 PASS 在构造上就是不可达的。P10 证实 runner 的动作词表里没有 IMPLEMENT——实验 D 的“完整实现”因此没有原生路径（见 §4）。

### 1.3 数据集读回

`pyarrow` 在 `.venv-df` 里**未安装**（有意不装），parquet 读回未在本环境验证（即 T21 跳过的原因）。sqlite/json 导出 + 读回由 16 个通过的导出测试及 PR #1 已验证的 1 行正式导出覆盖。

---

## 2. 实验 B — 单步重测 r2（原 20 冻结单元）

同一套冻结输入、同一条全链路、360 秒超时、每单元 1 步、无重试、无 provider 回退。新 Store、新 resume 前缀。

| 教师 | Gate | 动作 | Tokens | 秒 |
|---|---|---|---|---|
| deepseek-chat r2 | **19 PASS / 1 UNKNOWN** | DECOMPOSE 3, REQUIRE 16, CLOSE 1 | 30,053 | 264.7 |
| qwen r2 | **20 PASS** | DECOMPOSE 19, REQUIRE 1 | 28,812 | 123.5 |

**T20 CLOSE 重现**：chat r2 的 T20 再次 CLOSE（gate UNKNOWN），理由与前两轮相同——“catalog 里有匹配的实现 `str.strip`……没有 obligations 或 effects”。这是 **T20 CLOSE 第 3 次**（reasoner r1、chat r1、chat r2）。qwen r2 的 T20 仍是 DECOMPOSE（理由措辞与 r1 完全一致）。

**可复现性**：chat 相对 r1 有 **1/20 翻转**（T8：REQUIRE/PASS → DECOMPOSE/PASS）；qwen **0/20 翻转**（完全可复现）。

**结论**：单步 gate PASS 率很高（chat 19/20，qwen 20/20），但这只是“合同层”通过，不是任务完成。T20 的 CLOSE 是系统性陷阱，不是偶然。

---

## 3. 实验 C — 多步推理（每任务 10 步预算）

### 3.1 chat（20/20，188 步，293,261 tokens，2082.3 秒）

| 状态 | 终端 | 动作 |
|---|---|---|
| **18 BUDGET / 1 FAIL / 1 UNKNOWN** | **19 UNKNOWN / 1 FAIL，终端 PASS 0/20** | REQUIRE 141（75%），DECOMPOSE 27，CLARIFY 19，CLOSE 1 |

- **教师循环**：75% 的步骤是 REQUIRE（问题永远得不到回答，因为 unknowns 只通过绑定才能缩小，而教师从不绑定）；或重复 DECOMPOSE。
- **T1：10 次完全相同的 DECOMPOSE**（children 每次都是 `['sum_list', 'clamp_nonnegative']`，全部 gate PASS——重复相同分解未触发去重守卫；且 children 是描述性名字，不是 Primitive ID `list.int_sum` / `int.clamp_nonnegative`，分解永远接不上 catalog）。
- **T8：10 次 DECOMPOSE**。
- **T9：step 6 FAIL**（7 步）——identity 检查“action target, revision or obligations differ”；step 6 的 DECOMPOSE children 变成了 `['trial-list-pagination-count', 'trial-list-pagination-slice', 'trial-list-pagination-compose']`。
- **T20：1 步，CLOSE，UNKNOWN**（第 4 次 premature CLOSE；被 gate 拦下）。

### 3.2 qwen（20/20，193 步，280,137 tokens，1217.6 秒）

| 状态 | 终端 | 动作 |
|---|---|---|
| **19 BUDGET / 1 FAIL** | **19 UNKNOWN / 1 FAIL，终端 PASS 0/20** | DECOMPOSE 181（94%），REQUIRE 12 |

- **纯分解循环**：70/70 步（T1–T7）全是 DECOMPOSE，全部 gate PASS；从不提问、从不绑定、从不关闭。
- **T16**：8 DECOMPOSE + 2 REQUIRE；**T17**：10 REQUIRE（qwen 唯一一个以提问为主的单元）。
- **T19：FAIL，3 步**（DECOMPOSE 触发 gate FAIL）。
- **T20：10 DECOMPOSE，不 CLOSE**。
- **补跑说明**：首轮 qwen 多步在 T7 之后撞上学校 API 429 限流（13 次尝试均 429，个人额度 10 次/分钟），T8–T20 全部 NOT_RUN。补跑用新 OUT 目录、新 Store、新 resume 前缀；运行中又被一次 runtime 重启打断（T17 之后，T18 已发 5 次调用），预算上限由 130 补到 135（仅补偿被打断的 5 次，每单元 10 步上限不变）；T18/T19 经 `replay_verified=True` 核实为有效运行；T20 因 Store 记录冲突（`conflicting immutable record ID`）在全新 Store 里单独重跑。最终 qwen 多步 20/20 完整。T1–T7 以首轮为准，不重跑。

### 3.3 C 的结论

**双教师终端 PASS 都是 0/20。** 不是教师不够聪明，是结构使然：没有 verifier，终端 PASS 在构造上不可达；unknowns 只通过绑定缩小，而教师几乎从不绑定；教师在 REQUIRE 循环（chat）或 DECOMPOSE 循环（qwen）里耗尽 10 步预算。两种循环都是“动作通过 gate，但任务没有进展”——gate PASS 不等于任务进展，这是 scorer 与 gate 的盲区。

---

## 4. 实验 D — 绑定 Oracle（7 个有可靠 Oracle 的任务）

**设计**：7 个任务（T1、T8、T9、T10、T14、T19、T20）。Oracle 为 ground-truth 映射（`CallableBindingOracle`，名 `ground-truth-oracle-v0.1.2`）：绑定到任务 ground-truth 集里的 Primitive → PASS；其他绑定 → FAIL；不在集里的任务 → UNKNOWN。教师被指示先绑定（与 E 的 binding 臂同文）；多步 max_steps=10；预算 70 调用（实际 61 调用）。**诚实口径**：T1 与 T20 有可执行测试用例 Oracle（D1 的 6 个用例；`str.strip` 语义）；T8/T9/T10/T14/T19 用 ground-truth 映射 Oracle。D 也没有接独立 verifier，所以终端 PASS 仍不可达；D 度量的是绑定正确性，不是代码生成。“完整实现”仍在 runner 的动作词表之外——这是结构性缺口，不是 D 的疏漏。

| 单元 | Ground-truth | 结果 |
|---|---|---|
| T1 order_total | list.int_sum + int.clamp_nonnegative | 10 步，**10 个裁决步骤 PASS，2 个去重接受绑定引用**，BUDGET；不是 30 次绑定 |
| T8 order_discount | int.clamp_nonnegative | 10 步，全 REQUIRE“没有 catalog Primitive 能实现……”，**未绑定（漏掉了正确的 clamp）**，BUDGET |
| T9 list_pagination | list.int_count | 10 步，全 REQUIRE“没有 catalog Primitive 能实现……”，**未绑定（漏掉了正确的 int_count）**，BUDGET |
| T10 config_loader | file.read_text | 10 步，全 REQUIRE 绑定 file.read_text，**10/10 oracle PASS**，BUDGET |
| T14 measure_table | str.length | **1 步，REQUIRE int.to_text → oracle FAIL（错误绑定），FAIL** |
| T19 Lower | 无（str.lower 不在 catalog） | 10 步，全 REQUIRE str.lower（不在 catalog，NO_BINDING），BUDGET |
| T20 Strip | str.strip | 10 步，全 REQUIRE 绑定 str.strip，**10/10 oracle PASS**，BUDGET |

**裁决统计**：61 个 REQUIRE 步骤中，31 个有 oracle 裁决，**30 PASS / 1 FAIL**，另 30 NO_BINDING。30/31 = 96.8% 是裁决步骤通过率，含重复尝试，不是 Selected Pass@1。按 `verify.bindings` 去重接受引用：T1=2、T10=1、T20=1，共 4；独立成功任务仍为 0/7。

**D 的发现**：

1. **教师一旦尝试绑定，几乎总是对的**（30/31）。Oracle 的裁决是有效的。
2. **教师经常不绑定**：T8/T9 明明有正确的 Primitive（clamp、int_count），教师却说“没有 catalog Primitive 能实现”。这是识别/检索失败，不是能力问题——绑定指令本身不能保证教师在正确 Primitive 存在时去绑定。
3. **绑定后重复不终止**：T1/T10/T20 绑定正确后，教师把同一个绑定重复 10 次，耗尽预算。教师看不到任务已完成（或 unknowns 没有清零的反馈）。这是与 C 相同的循环病。
4. **Oracle 能抓住错误绑定**：T14 绑了错误的 int.to_text → oracle FAIL → 运行以 FAIL 终止。这是 oracle 按设计工作的证据。同时也说明：一次错误绑定就让整轮 FAIL（Workspace 把失败绑定当作 gate FAIL），这个惩罚很严厉。
5. **T19 的 catalog 缺口由教师侧证实**：教师 10 次尝试 str.lower，但它不在 catalog 里，所以永远绑不上。

---

## 5. 实验 E — 四策略对照（chat，单步，4 臂 × 20）

**设计**：策略指令只追加到任务 description 里（`visible_slice` 是白名单，系统 prompt 不可改，否则 `verify_run` 失败）；其余全部固定（同一套冻结输入、同一条链、360 秒、catalog_limit 5、1 步、无重试）。每臂新 Store。

| 臂 | 动作分布 | Tokens | 秒 |
|---|---|---|---|
| default（对照） | DECOMPOSE 3, REQUIRE 16, **CLOSE 1（T20）** | 30,043 | 255.9 |
| query-first（查询优先） | **REQUIRE 20/20** | 32,216 | 290.6 |
| decompose-first（分解优先） | **DECOMPOSE 20/20** | 29,778 | 203.9 |
| binding-first（直接绑定优先） | REQUIRE 20/20，**11 次绑定尝试**（oracle 未接，均为 UNKNOWN） | 32,192 | 224.5 |

**策略指令确实改变行为**：每臂都严格执行了自己的指令。query-first 让 T20 从 CLOSE 变成了 REQUIRE（“应该去除哪些空白字符……”）——**query-first 阻止了 T20 CLOSE**。decompose-first 让 T20 变成 DECOMPOSE（children `['strip_leading', 'strip_trailing']`）。

**binding-first 臂的离线裁决**（oracle 未接，按 ground-truth 事后裁决）：11 次绑定尝试中 **4 次正确**（T1 clamp、T8 clamp、T10 file.read_text、T20 str.strip），**7 次错误**（T2、T11、T12、T13、T15、T16、T18——其中 6 次绑的是 `int.clamp_nonnegative`，它是检索器对许多任务的 top-1 候选，教师把它当作默认 fallback）；**9 个单元未尝试绑定**（正确地说“没有 catalog Primitive 能实现……”）。T19 的 query 是 `str.lower`——教师独立识别出了正确的 Primitive，但它不在 catalog 里，所以 Workspace 不当作绑定。

**E 的事故与恢复**：首次启动因脚本 bug（误调不存在的 `runner.verify_run()` 方法）导致 4 臂 × 20 单元全部记为 error；但教师调用已发生、运行已存入 Store（每 Store 20 条 m3_runs、20 次 ledger 调用）。修复脚本后删除 error 文件重跑，**全部 80 单元从 resume 缓存恢复，0 次新调用**。这同时验证了 resume 机制有效。

**成本**：四臂单步成本相近（约 30k tokens/臂），策略本身不显著改变单步成本。

---

## 6. 实验 F — 检索 top-k=1/2/4 诊断（不是 Best-of-N）

### 6.1 相关组件命中率 Recall@k（离线，无教师，无网络）

在 6 个有正确 Primitive 的任务（T1、T8、T9、T10、T14、T20）上，复现 runner 的 catalog 构造（`normalize_slice_context` + `build_primitive_catalog`，limit 1/2/4）：

| 检索 k | 至少一个相关组件命中率 |
|---|---|
| 1 | **5/6（83.3%）** |
| 2 | 5/6（83.3%） |
| 4 | 5/6（83.3%） |

**检索 k 从 1 增到 4 不改变“至少命中一个相关组件”的 5/6 统计**，不能据此判断完整组合召回、任务成功率或 Best-of-N。T1 的 top-1 只有 list.int_sum，完整组合还需 rank 2 的 int.clamp_nonnegative。T14 的 str.length 未进入 top-4。T20 的 str.strip 得分 14.332 只表示词法相关性；与过早 CLOSE 的因果关系未验证。

**无 abstention**：对 13 个没有正确 Primitive 的任务，检索器也总会返回一个 top-1 候选（分 1.412–6.637；如 T3 int.to_text 6.637、T6 int.to_text 5.793、T18 int.to_text 5.085、T5 list.int_sum 5.014）——假阳性信号。T19 的正确 Primitive str.lower **不在 catalog 里**，永远检索不到（catalog 缺口，不是检索器失败）。

### 6.2 绑定步骤统计与 Selection Gap 的不可计算性

| 来源 | 绑定尝试/步骤准确率 | 说明 |
|---|---|---|
| E binding-first 臂（单步，20 任务，无 oracle） | **4/11 = 36.4%** | 11 次绑定尝试，4 正确；7 次错误（多为 int.clamp_nonnegative fallback） |
| D（多步，7 任务，oracle 裁决） | **30/31 = 96.8%** | 31 次裁决的绑定尝试，30 正确；教师只在 4/7 个任务上尝试了绑定 |

**Selection Gap 未测，不能报告为 47 个百分点。** 5/6 是预选六任务的检索组件命中率，4/11 是 E 中有绑定尝试步骤的准确率，30/31 是 D 含重复的裁决步骤通过率；样本、分母、评估对象均不同。有效 Selection Gap 必须在同一组任务、同一决策状态、同一批独立验证的完整实现候选上，比较“存在成功候选”与“实际选中成功候选”。本实验没有这些匹配数据。

**未完成独立验证的候选（单列）**：E binding-first 臂里 9 个未尝试绑定的单元（T3、T4、T5、T6、T7、T9、T14、T17、T19）——它们的“选择”是 abstention，未经独立验证。其中 T9、T14 实际上有正确 Primitive（abstention 是漏掉）；T19 的 abstention 是 catalog 缺口（教师想绑 str.lower 但 catalog 里没有）。

**成本边界**：这里只改变 BM25 返回条数，没有生成 N 个实现候选，也没有测量 Best-of-N。无教师调用不等于检索耗时完全相同；没有计时证据支持“成本不变”或瓶颈归因。

---

## 7. 实验 G — 受阻，未跑

**受阻原因（两个，均已核实）**：

1. **bulk provider 未配置**：`configs/.env` 里只有 `UNIVERSITY_*` 变量（无 `FREE_LLM_*`），而 DF2 项目发现走 `bulk` 路由，筛 20 个项目会因“credential missing”失败。解阻条件：用户提供 FreeLLM 凭据，或改设计把筛查重路由到学校 API。
2. **任务设计瓶颈**：一句话任务描述产出的主要是 REQUIRE（chat）或通用 DECOMPOSE（qwen），C 已证实。此时扩到 100–300 单元只会产出大量低信息量的 REQUIRE/DECOMPOSE 循环。解阻条件：先加厚任务描述（SpecLevel），再谈放量。

按用户要求，受阻实验明确说明原因，其他可实施实验继续。

---

## 8. 统计口径与失败分类

### 8.1 Gate PASS 与最终业务 PASS 分开报告

| 试验 | Gate PASS（单步） | 终端/业务 PASS（多步） |
|---|---|---|
| B chat r2 | 19/20 | —（单步不度量终端） |
| B qwen r2 | 20/20 | — |
| C chat 多步 | — | **0/20** |
| C qwen 多步 | — | **0/20** |
| D（7 任务） | 绑定裁决 30/31 PASS | **0/7**（无 verifier，终端 PASS 不可达） |
| E 四臂 | 各臂 gate 未单独汇总（单步动作为主，见 §5） | — |

**UNKNOWN 解决率**：多步运行里 UNKNOWN 终端占 19/20（chat）与 19/20（qwen）——UNKNOWN 几乎从不被解决，因为 unknowns 只通过绑定缩小，而绑定几乎不发生。

**无效查询**：E binding-first 臂里 7 次错误绑定（教师把 `int.clamp_nonnegative` 当 fallback）；D 里 T14 的 1 次错误绑定被 oracle 抓住。

**重复分解**：C chat 的 T1（10 次相同 DECOMPOSE）、T8（10 次）；C qwen 的 19 个单元各 10 次 DECOMPOSE。重复相同动作不触发去重守卫。

**过早 CLOSE**：T20 共 4 次（reasoner r1、chat r1、chat r2、B/C 各 1 次），每次都被 gate 拦下（UNKNOWN），从未真正 PASS。qwen 从未 CLOSE T20。query-first 策略阻止了 T20 CLOSE。

**Primitive 绑定成功率**：无 oracle 的试验里绑定尝试为 0（B/C）；E binding-first 臂 11 次尝试（离线裁决 4 正确）；D 里 31 次裁决尝试 30 正确。绑定一旦发生，正确率很高；问题是教师经常不绑定。

### 8.2 各模块性能

| 模块 | 表现 |
|---|---|
| Validator | 全部试验里 schema 验证有效；P6/P9/P10 在 schema 层先拒；T2 的 base_revision 篡改被 identity 检查 FAIL |
| Workspace | 状态机 fail-closed（10/10 探针）；但重复相同动作不触发去重；unknowns 只通过绑定缩小 |
| Scorer | 机械特征计数（lexicographic-0.1），`success_probability` 恒为 None；按 gate 排 qwen 最高，但不判断分解/绑定是否正确 |
| 检索（BM25） | 六个预选任务中“至少一个相关组件”Recall@1 为 5/6；无 abstention；不能当完整实现 Pass@1 |
| 独立执行 | D1 Oracle 6/6；D2 试点 e2e 通过；但多步试验里没有接独立 verifier，终端 PASS 不可达 |
| 客户端/预算 | Store 的 sqlite ledger 正确执行预算；qwen 429 是 API 限流（个人额度 10 次/分钟），不是工厂缺陷 |

### 8.3 失败分类与频率（C 多步，40 单元）

| 类别 | chat（20） | qwen（20） |
|---|---|---|
| BUDGET 耗尽（循环） | 18 | 19 |
| FAIL（identity/分解检查） | 1（T9） | 1（T19） |
| UNKNOWN（CLOSE 被拦） | 1（T20） | 0 |
| 终端 PASS | 0 | 0 |

---

## 9. 最终四问

### （1）完整任务能成功吗？

**不能。** 终端/业务 PASS 在全部多步运行里是 **0/20（chat）与 0/20（qwen）**。单步 gate PASS 很高（chat 19/20，qwen 20/20），但那只是“合同层”通过，不是任务完成。运行从不以 PASS 终止——要么耗尽 10 步预算（BUDGET），要么 FAIL。原因有三层，都是结构性的：① 没有接独立 verifier，终端 PASS 在构造上不可达；② unknowns 只通过绑定缩小，而教师几乎从不绑定；③ 教师在 REQUIRE 循环（chat，75% 步骤）或 DECOMPOSE 循环（qwen，94% 步骤）里重复同一动作，gate 每次都 PASS，但任务没有进展。

### （2）Primitive 能省成本吗？

**尚未证实省成本。** B/C 没有实际绑定，D 的 30/31 是包含重复步骤的裁决通过率，只有 4 个去重接受绑定引用，不能推导真实任务成功率或成本收益。绑定后还需实现、独立验证及关闭；当前旧路径没有完成这些阶段。检索六任务的相关组件 Recall@1=5/6 同样不能替代终局验证。

### （3）Scorer 能提高真实正确率吗？

**不能。** Scorer 是 lexicographic-0.1 的机械特征计数，`success_probability` 按设计恒为 None。它按 gate PASS 率把 qwen 排最高（因为 DECOMPOSE 能通过 gate），却不判断分解是否真正解决了缺失事实、不判断绑定是否正确、不判断任务是否真正完成。qwen 的高分部分来自策略差异（先拆 vs 先问），不是真实正确率更高。Scorer 目前度量的是“合同合规”，不是“任务正确”。

### （4）下一步最值得改进哪个模块？

按优先级：

1. **绑定/验证路径（最优先）**：把真实的 BindingOracle 与独立 verifier 接进默认试验路径。没有这两样，任务永远无法以 PASS 终止，Primitive 永远省不了成本。这是 C、D、E 共同指向的同一个瓶颈。
2. **实际任务推进**：建立 HTN 子节点 frontier、节点切片、可信事实合并、阶段反馈与局部恢复；去重仅辅助识别循环，不能只靠拒绝动作。
3. **任务描述加厚（SpecLevel）**：一句话描述产不出 DECOMPOSE/实现轨迹（C 已证实）。这是 G 放量的前置条件。
4. **通用 CLOSE 门槛**：必要义务、实现、独立证据及新鲜度共同约束；不针对 T20 硬编码，也不能仅凭提示词或单次 query-first 结果宣称根治。
5. **Catalog 补缺**：把 `str.lower` 加进 catalog（T19 的缺口由教师侧证实）；检索器加 abstention（没有匹配时不返回 top-1，减少假阳性信号）。
6. **Scorer 的语义升级**：让 scorer 判断分解是否解决缺失事实、绑定是否正确，而不只是数 gate。目前的机械口径会奖励“通过 gate 的循环”，误导优化方向。

---

## 10. 证据位置

- 试验脚本与报告：`reports/data_factory/` 下 `trial-20-units-chat-r2/`、`trial-20-units-qwen-r2/`、`trial-20-units-multistep/`（脚本）、`trial-20-units-multistep-chat/`、`trial-20-units-multistep-qwen/`、`trial-20-units-multistep-qwen-r2/`、`trial-20-units-multistep-qwen-r2b/`、`trial-20-units-strategy/`（脚本）、`trial-20-units-strategy-chat-{default,query,decompose,binding}/`、`trial-binding-oracle/`（脚本）、`trial-binding-oracle-chat/`。
- 本报告：`reports/data_factory/EXPERIMENT_v0.1.2.md`。
- 原始记录：各试验目录下的 `T*.json`、`summary.json`、`budget.json`；Store 在 `/tmp/df-*-store`（临时目录，不随仓库提交）。
- 离线分析脚本（本地）：`~/workspace/exp-f-passk.py`、`exp-e-summary.py`、`exp-e-detail.py`、`exp-d-summary.py`、`exp-c-full-summary.py`、`exp-a-probe.py`。

## 11. 待办（下一阶段）

- [ ] 接 BindingOracle + 独立 verifier 进默认试验路径，复测 C（看终端 PASS 是否从 0/20 抬升）
- [ ] 验收 HTN frontier、动态节点切片、阶段反馈与局部恢复；避免仅靠拒绝重复动作
- [ ] 提示词修复“T20 陷阱”（检索候选 ≠ 实现），复测 B 的 T20
- [ ] Catalog 加 `str.lower`；检索器加 abstention
- [ ] SpecLevel 任务描述加厚后，复测 C/D，再评估 G 的放量条件
- [ ] Scorer 语义升级（分解/绑定正确性），再评估其与真实正确率的相关性
