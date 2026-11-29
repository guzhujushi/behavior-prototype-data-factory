# v0.1.2 Runtime 推进链路修复报告

日期：2026-11-29。基线：`14cd11d`（已合入实验报告），继承工作区中上一轮未提交的 Workspace 增量；新分支 `codex/runtime-frontier-fix`。本轮未修改 main、未提交或推送。

**所有本轮实现与测试用例均未运行。** 没有执行测试、Python 编译/import 验证、CLI 演练、教师 API 或业务 worker；没有扩大实验或产出训练数据。只读取源码、既有 JSON 证据并做 Git 空白检查。旧实验报告中的测试结果不代表本轮回归结果。本轮没有增加 Scorer 特征或改权重，继承工作区中的 Scorer 改动属于上一轮交付。

## 1. 入口复核与修复

[实验报告](./EXPERIMENT_v0.1.2.md) 的 C/D/E 脚本导入旧 `M3Runner`、旧 `reasoning_action`，未调用新 Workspace/SearchRunner；旧 vocabulary 无 IMPLEMENT，C 无独立 verifier，D 只接绑定 Oracle。因此旧实验 0 终局 PASS 不能用来评价新 Runtime 的能力。

新增唯一明确入口 [workspace_experiment.py](../../data_factory/workspace_experiment.py)：CLI 委托离线 batch，`build_runner` 直接构造 SearchRunner、Workspace、PureExecution、QueryRegistry；允许外部获准后注入策略，但本轮没有调用。既有 C/D/E 脚本现在须显式 `--legacy-m3` 才能用于历史复现，缺省在加载凭据/调用 API 前报错并指向新入口；不静默回落旧 M3。旧单步历史入口仍保留，不能当多步 Runtime 的入口。

新结果记录 `runtime_class=SearchRunner/Workspace`；Store 通道为 workspace_events/workspace_runs，不接正式训练导出。

## 2. HTN Task Frontier 与动态 Context Slice

[workspace_v012.py](../../data_factory/workspace_v012.py) 新增：

- `task_frontier` 按 AND 子树后序调度。DECOMPOSE 后实际叶子进入 ready，父节点等待必要子节点关闭，依赖未关闭的子节点暂不调度。父节点随后执行自己的集成 IMPLEMENT/VERIFY/CLOSE，子任务成功不直接等于父任务成功。
- `active_target`、ready/waiting、按动作阻塞信息、`next_actions` 和最近三步反馈投影到新 context schema。ScriptedPolicy 的缺省 target 也使用活动节点。
- 每次决策重新构造节点 source slice 和兼容性过滤后的候选。逻辑子任务没有对应源码切片时显式标记 fallback，并保留父源码上下文；不会把父切片假称为子节点切片。
- 子节点 `contract_ref` 仅能引用操作者在父契约 `subtasks` 中登记的公共接口模板。教师可以自由命名节点，无须把子节点 ID 伪装成 Primitive ID。契约与独立案例按模板安装；fork 各自复制契约/案例，restore 依据节点引用重建，避免候选间污染。

仍不自动从自由文本生成可信子契约或 gold；未提供可证明接口的任意分解会保持未验证状态。

## 3. 查询到关闭的执行链路

[execution_v012.py](../../data_factory/adapters/execution_v012.py) 与新入口复用原 Primitive linker、Validator/lower、D1 固定 Oracle 案例及 D2 只读政策来源/固定期望：

1. REQUIRE/CLARIFY 仅查询注册来源与明确权限，结果必须有 source/revision/status。无答案返回 UNKNOWN；取得事实后合并，不依靠 BIND 才清 UNKNOWN。同一事实可解决匹配的祖先义务，供兄弟复用；不把子任务无关事实全局传播。
2. BIND 检查可执行 provider、类型、前置条件、语义审批与版本。匹配检索结果不能替代兼容性证据。Bound 后只是有可调用组件。
3. IMPLEMENT 构造受支持的纯 DAG 或原 BIR；参数允许引用已取得的事实 `{fact, path}`，在准备实现时冻结值并记 revision。没有 exec 教师原始源码。
4. 独立 VERIFY 使用评估器注册的 gold，覆盖必要义务；既可固定 fact revision，也可按操作者冻结的 fact_values 审批其语义值。两种审批都不由教师提供。事实改变但实现仍嵌旧值时返回 UNKNOWN，并提示重新 IMPLEMENT。
5. CLOSE 仍检查实现、独立执行证据、必要义务覆盖、UNKNOWN、STALE 及子节点，不按任务 ID 或样例放行。

### 优先通路（测试代码表达，全部未运行）

| 代表路径 | 通用机制 | 验证边界 |
|---|---|---|
| T1 类列表求和后截断 | 子接口模板 → 实际 sum 子节点 → clamp 子节点 → 父 DAG 集成 → 原 D1 gold | 子节点均独立验证；根也需独立验证 |
| T19/T20 类字符串标准操作 | 兼容检索/直接 BIND → lower/strip 纯实现 → VERIFY → CLOSE | 不因准确检索跳过实现和验证 |
| T8 类百分比运算 | float subtract/divide/multiply/round/clamp 的组合 | 仅明确采用 Python 有限 float 与 round 语义时；原模糊需求不被偷偷改成整数/金额规则 |
| D2 类外部政策决策 | 只读政策 REQUIRE → 合并事实 → membership/条件选择/结果配对 → 原 D2 固定期望 | 返回决定，不执行数据库写入；gold 与政策值不一致时不得通过 |

## 4. 去重、状态反馈与局部恢复

语义重复检测是有限、可解释的机械实现：文本分词/轻词形归一与显式来源 alias；DAG 对 step ID 做 alpha 归一，保持操作、参数、顺序和连线。不是一般自然语言等价证明。

重复事实返回已有可追溯事实；重复等价实现保持已有实现并提示 VERIFY，不反复改 generation。失败候选继续保存。独立反例提示修改 IMPLEMENT/回溯，不把整个任务立即判死。节点连续无进展时暂缓该节点、调度其他 ready 节点；结构、事实或依赖变化后重新具备调度条件。全部受阻则有限退出 BLOCKED，不继续花调用预算空转。已关闭节点允许显式局部 BACKTRACK；事实、反例和预算仍保留。

因此去重守卫只是辅助措施，推进机制来自实际子节点、可获取事实、可执行绑定和阶段反馈。暂未实现自动归因最近责任节点或自动生成替代业务算法；单节点仍受阻且无新事实时会如实未完成。

## 5. 兼容性检索与新增标准能力

新增 [retrieval_v012.py](../../data_factory/retrieval_v012.py)：先在完整词法候选上做执行域、前置条件、类型、语义审批过滤，再取 top-k；无兼容匹配则 abstain，不能自动采用 int.clamp_nonnegative 等 fallback。结果依然是 Retrieved，BIND 重新检查。报告区分 retrieval_top_k 与 best_of_n。

新增 [stdlib_v012.py](../../data_factory/adapters/stdlib_v012.py)，只合并到 Data Factory 的私有注册表副本，核心 L0/Primitive 文件不改。包括 str.lower/casefold/startswith、字符串列表成员判断、条件选字符串、布尔与字符串结果配对、整数算术和有限 float 算术/round/clamp。worker 使用相同固定实现，无动态导入任意 provider。注册信息显式 `evidence_status=UNTESTED`；测试引用表示待验收位置，**不是已取得的 provider 测试证据**。原 linker 使用的 fixture_tests 分类沿用接口格式，须配合此状态解读，不能据此晋升可信 M2。

执行默认关闭。Worker 的 resource/audit hook 仍不是内核安全沙箱，只支持本地已审阅输入。一般 I/O、任意仓库源码、第三方 package、完整 D2 持久化副作用均不在此执行域。

## 6. SpecLevel 0/1/2

[spec_levels.py](../../data_factory/spec_levels.py) 只读取操作者显式填写的公共规格变体：0 保留原 description 和未知项；1 提供公共任务语义；2 补充明确边界。没有从 oracle、expected、mock_actions 生成需求，也不合成预期动作。

[SpecLevel 示例](../../examples/workspace-v012/spec-levels.json) 保留模糊的 “Normalize the supplied text”，L0 需查询规则；L1/L2 有显式公共说明。三档共享评估器但输入/签名分别记录；恢复不允许换档。模糊目标可留下待查询 UNKNOWN，不以强制加厚需求来消除研究目标。公共输入输出接口仍在节点上下文中，SpecLevel 表示语义说明档位，非隐藏所有类型的档位。

## 7. 报告统计订正

依据现有原始 JSON 的读取（未重跑实验）：

- D 共 61 个 REQUIRE 步骤：30 PASS、1 FAIL、30 NO_BINDING。T1 是 10 个裁决步骤 PASS，非 30 次绑定。按 verify.bindings 去重接受引用：T1 2、T10 1、T20 1，共 4。裁决步骤、接受事件、去重绑定和终局成功必须分列。
- 5/6 是预选六任务中“至少一个相关组件”的检索 Recall@k，不是完整实现 Pass@k。T1 top-1 只有 sum，完整组合还需要第二个 clamp。
- E 4/11、D 30/31 都是绑定尝试/步骤口径，不是从同状态独立验证候选选取的 Selected Pass@1。撤回 47 点 Selection Gap，当前没有匹配数据，记未测。
- 检索返回 k 个 Primitive 不等于生成 N 个实现。没有实际 Best-of-N 数据，不宣称增加 N 的效果或成本不变。

新增 [runtime_metrics.py](../../data_factory/runtime_metrics.py) 只做统计：新 BIND 步骤与有效接受事件分开；旧记录逐 record 计裁决；Selection Gap 只接受同组完整评估候选与该组选中索引，UNKNOWN/未探索组保持 pending。未增加 Scorer 复杂度。

## 8. 交付用例与复现命令（未执行）

新增 [test_runtime_frontier.py](../../tests/test_runtime_frontier.py) 14 个方法，覆盖节点切片/调度、局部停滞、祖先事实复用、DAG 重命名、SpecLevel、统计，以及上述五类独立执行路径、全部新增标准 provider 的固定期望和契约候选隔离。调整上一轮三个用例的预期：来源未提供事实时 gate 为 UNKNOWN；没有删掉其未知状态检查。

下面命令**仅供之后获准验收使用**；独立路径测试会真正调用本地 worker，本轮禁止执行：

```bash
# 从 behavior-prototype 仓库根目录，CPython 3.12
.venv-df/bin/python -B -m unittest tests.test_runtime_frontier -v
.venv-df/bin/python -B -m unittest tests.test_workspace_v012 -v
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
```

新默认离线规划入口（同样未运行）：

```bash
.venv-df/bin/python -B -m data_factory.workspace_experiment \
  --manifest examples/workspace-v012/spec-levels.json \
  --config configs/workspace_frontier_v012.json \
  --root /tmp/workspace-frontier-l0 --run-id frontier-l0 --spec-level 0 --dry-run
```

对照时分别使用 `--spec-level 1/2` 与不同 root/run-id。去掉 dry-run 只调用显式 ScriptedPolicy，默认独立执行仍关闭；不应期待终局 PASS。以后获准执行时，将配置复制到新文件，设 execution_enabled=true，再加 `--allow-execution`。新 [frontier 配置](../../configs/workspace_frontier_v012.json) 用 beam=1/N=1 聚焦可推进链路，检索 k=5；没有修改旧配置或扩大实验。没有提供 live/API CLI。

## 9. 未测试、部分实现与 Mock 的区分

- **未测试实现**：本报告所有新增/改动源码，包括状态机、入口、契约映射、纯 worker、标准能力和统计；没有语法/import 或回归通过声明。
- **Mock**：ScriptedPolicy 和功能夹具动作是人工控制策略；MockExecutor 的 PASS 不作独立业务证明。独立路径测试使用真实 PureExecution，但未执行，不能宣称其已 PASS。
- **部分实现**：词法语义去重、阶段恢复、显式子契约、固定执行域、显式 SpecLevel。未知来源不能凭空获取；自然语言蕴含、自动责任归因、一般别名影响分析、动态负检索失效和进程级安全隔离仍缺。
- **运行阻塞**：本轮禁止测试/API，因此效果验证、回归与模型真实推进率均待验收。本轮没有扩大实验、改变核心协议或改动既有试产 JSON/凭据/环境。
