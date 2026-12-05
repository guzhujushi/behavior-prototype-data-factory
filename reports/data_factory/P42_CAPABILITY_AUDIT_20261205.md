# P4.2 协议能力审查：itertools.chain.from_iterable

## 1. 审查范围与基线

结论：**无法支持本次要求的完整 chain 协议语义**。这是现有验证路径的能力结论，不是断言所有未来方案都必须修改 wire，也不是批准。

分支 `fix/p42-capability-audit-20261205` 从 main `a3878a8e5e69a287010704c690708e285fc0b7f6` 创建；开始时 HEAD 同此基线，原分支为 `fix/g4-chain-admission-20261205`。工作区已有大量未跟踪材料，均保留且不纳入本次提交。依据：

- [P4.2 提案](P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md) §2.6、§2.7 为审查要求，§8.1 仅为待验证假设。
- [01-chain.json](p4-primitive-admission/01-chain.json) 的 catalog/provider/pins/state_certification 与[转换表](p4-primitive-admission/01-chain-state-transitions.json)。catalog 仍 admitted=false，effects 是 possible_call / possible_exception / unknown_shared_effect；obligations 是 P1 Iterator; P2.0/P3.1 references 与 individual user approval。provider 声明 CPython 3.12.*，实际证据/转换表仅 CPython 3.12.3；pins 固定语义、provider 和独立 fixture 三项摘要。未扩称跨补丁认证。
- [G4 准备报告](G4_CHAIN_ADMISSION_PREP_20261205.md) 为安装路径背景；其中 mock 诊断没有作为本报告证据，也未重用 mock。

方法：阅读生产代码；通过 [probes.py](p42-capability-audit/probes.py) 对 19 种源程序分别运行 isolated / dependency_imports 两组。导入选择直接调用 [pilots.py](semantic-kernel-v03/pilots.py) 的 dependency_imports，依赖来源为探针自带的[导入模块](p42-capability-audit/dependency_module.py)，不依赖 /tmp/mi-pilot。每组都跑真实 reverse 默认路径；另用 elaborate_reverse、validate、ValidatorAdapter 与 reverse 跑显式卷宗演示路径，逐份校验 Adapter/direct 报告相等。不是 mock，不改注册表，不调用被审查 provider。

演示上下文的域文档和摘要 allowlist 是含 data 参数的程序现场生成的 **AUDIT_FIXTURE**，仅为隔离接线证据，不是用户准入或正式审批。参数 data 的测试类型是 list[list[int]]；无参程序不传空域文档，仍保留 self.input_types 为空的行为，不将其 UNKNOWN 修成 PASS。运行环境 CPython 3.12.3、optimize=0。完整 source、bundle、diagnostics、default / demonstration / reverse_demonstration 三份报告存 [results.json](p42-capability-audit/results.json)，关键检查与 effective_view 原样输出存 [probes.out](p42-capability-audit/probes.out)。JSON 按 `<case>:<context>` 定位，行号随重跑变动。两组每种程序均真实跑过，不把 unresolved name 当作协议反例的唯一证据。

复现（仓库根目录）：

```bash
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B reports/data_factory/p42-capability-audit/probes.py > reports/data_factory/p42-capability-audit/probes.out
.venv-df/bin/python -B reports/data_factory/p42-capability-audit/runtime.py > reports/data_factory/p42-capability-audit/runtime.out
```

[runtime.py](p42-capability-audit/runtime.py) 是额外 CPython 行为观察，与静态驱动证据分开；没有将其结果自动灌入卷宗或认证证据。静态用户异常、并发程序有环境/类/导入不支持的前置阻塞，不能据此声称已深入验证这些协议。

代码行号路标核对：elaborate 的 effects 实际在 190 行；Value/alias、Validator 与转换表形状路标基本一致。以下全部按当前源码实际行号引用。

## 2. 能力清单

转换表行号在本报告用 **T1–T20** 表示 transitions 数组从 1 起的序号，而非源码行。missing 是知识缺口；尤其 T18 error-unknown 不是物理吸收态。“耗尽前不得丢弃”仅是义务机制需求例子，现有 catalog 没有订立这条具体义务，不能凭审查新增契约。

| 能力 | 卷宗声称 / 边界 | 系统需要：表达 / 传播 / 检查 |
|---|---|---|
| 延迟效果时序 | catalog.description；T1–2 构造仅取 outer；T5–11 推进获取/消耗 inner；T12–13 耗尽；T3–4、8–9、16–18 异常 | 对象事件阶段及效果 / 将构造留下的效果传到推进 / 只在可达阶段核对并保留未知 |
| 对象身份与别名 | T10 同一 inner；T14–15 共享消费，scope 中共享观察仍有 missing | 返回对象 identity / 赋值、参数、return 保持对象引用 / a、b 操作同一状态 |
| 共享状态 | unknown_shared_effect；T14–15 外部推进；missing 第6项 | outer/inner 游标、持有者与生命周期 / 所有别名共享更新 / 共享推进及未知干扰检查 |
| 跨调用义务 | catalog.obligations；missing 第8项 aggregate obligations | 义务主体、承担者、触发/解除条件 / return、别名、调用边移交 / 后续使用或退出时履约检查 |
| 异常传播与异常后状态 | errors；T3–4、8–9 构造/首次异常；T16–18 任意推进与恢复 UNKNOWN | 阶段、异常身份和后状态集合 / 沿异常与正常边传播 / 后续 next 可恢复性与未知检查 |
| 重入/并发/释放 | T19–20 与 missing 第4项缺重入、并发、修改；释放没有独立转换行 | 访问/存活/持有关系与未知释放 / 干扰与生命周期事件 / 无证据保持 UNKNOWN，不能编造释放契约 |
| 状态机位置 | states 八个状态、T1–20 | 对象到当前状态集合的关联 / 每个 next、异常、汇合更新 / 操作的前状态与可达转移 |
| 输入域外拒绝 | requires exact_input_domain；scope 实为 finite nesting list/tuple/str，排除 generator inner | 机器可检查的精确输入谓词 / 输入来源事实与调用契约关联 / 拒绝真正域外，且不得把较宽域冒充一层 list |

## 3. 逐项核对表

“能”要求满足该项完整需求。存在通用字符串/未知报告不算实现阶段、对象或义务语义。所有输出指向同目录 probes.py / probes.out / results.json 的相同 case 键；代码链接相对报告位置。

| 能力 | 表达 | 传播 | 检查 | 结果 | 受限范围与检查点 |
|---|---|---|---|---|---|
| 延迟效果 | 不能：BCS 扁平 effects [elaborate.py:188](../../behavior_proto/elaborate.py#L188)；无对象阶段字段；construct | 不能：[validator.py:186](../../behavior_proto/validator.py#L186)、286 直接合并 proof.effects；construct/advance | 不能：618 二元边界，不消费事件序列；exhaust | 无法支持 | 无可证明的阶段隔离 |
| 身份与别名 | 不能满足 chain：Value 只有 type/locations [resolve.py:8](../../behavior_proto/resolve.py#L8)；演示返回不分配 location [validator.py:189](../../behavior_proto/validator.py#L189)；alias | 不能满足 chain：384 复制 Value，但无 chain referent 可传；alias/relay；已有 list 别名可传 | 不能：identity_membership.py:11–21 对不同 ref 要额外 provenance，alias 实际 UNKNOWN | 无法支持 | identity_same 支持相同 ref；不能替代 chain 别名范围证明 |
| 共享状态 | 不能：119 effects set，Value 无游标/持有者；alias | 不能：186/286 汇总函数效果，无对象状态更新；alias/advance | 不能：618–621 只查 unknown_shared_effect；alias | 无法支持 | 通用 UNKNOWN 不是共享对象检查 |
| 跨调用义务 | 不能：reverse_ast.py:4、545 诊断义务在 wire 外，Value 无义务字段；return | 不能：validator.py:219–256 可传参数 Value/返回值及合并 child.effects，但没有承担者/义务移交；relay | 不能：529–530 deferred→UNCHECKED；705 报告诊断 obligation 无对象履约；return/relay | 无法支持 | 报告 obligation 存在，不是跨调用协议账本 |
| 异常后状态 | 不能：validator.py:139–145 note_error 有异常及绑定快照，无 iterator 后状态；exception_user | 不能满足协议：245–252 传 child 异常与 nonlocal，但 next 为 unsupported 无后状态；exception/exception_user | 不能：reverse_ast.py:94–98、validator.py:153–156 通用 UNKNOWN，不能判定恢复；exception_user | 无法支持 | RuntimeError 处理前置也 UNKNOWN；不能归因只缺状态 |
| 重入/并发/释放 | 不能：Value 无 lifetime/access 字段，Heap 未接入；reentry/concurrency/release | 不能：validator.py:114–137 无对象实例账本，invoke 深度限制非重入模型；同上 | 不能：通用 unsupported/环境 UNKNOWN，无协议释放/并发检查；同上 | 无法支持 | 正确保守拒绝不等于完成协议检查 |
| 状态机位置 | 不能：stateful_certification.py:117–122 只验证卷宗表，Value 无 current-state；advance/exhaust | 不能：certify_stateful:254–276 返回表摘要/静态 catalog.effects，不返回/更新对象状态；advance | 不能：validator.py:443–475 foreach 无 chain exhausted 写入；foreach_exhaust | 无法支持 | 没有把两个 next 当两个独立状态机，而是根本没有状态机实例 |
| 域外拒绝 | 不能满足指定窄域；已有 in_domain 类型谓词 [stateful_certification.py:164](../../behavior_proto/stateful_certification.py#L164) 支持宽域；deep/tuple/generator/scalar | 不能满足窄域；bind_calls:196、authorize、参数类型及字面量能把宽域事实交给 certify_stateful；construct/return | 不能强制一层 list：deep/tuple LOWER PASS；generator/scalar LOWER UNKNOWN；宽域门禁确实存在 | 无法支持（针对本次要求） | 宽域能检查，不是“一层 list”的隔离证据，更不解决延迟义务 |

补充代码证据：[identity_membership.py](../../behavior_proto/identity_membership.py#L11)、[Validator.assign](../../behavior_proto/validator.py#L379)、[foreach](../../behavior_proto/validator.py#L443)、[有效分析返回](../../behavior_proto/validator.py#L623)、[Heap](../../behavior_proto/binding_state.py#L136)。Validator 只导入 bind/literal_kind（201、568），未把 Heap 接入路径。状态不应塞进 type。

## 4. 必做探针结果

下表列出输入 case（完整源程序见后面逐项原样附录及 results.json）、真实结果和含义。全部默认 reverse 中 chain 均未得到正式认证；dependency_imports 的默认 LOWER 保持 UNKNOWN/no reviewed semantic expansion。isolated 没有可信 chain 绑定，不能证明身份。演示 PASS 只表示 P4.1 bounded mechanism demonstration。

| 必做组 | 输入 | 实际结果 / 结论 |
|---|---|---|
| 构造 | construct：return chain.from_iterable([[1,2],[3,4]]) | 导入演示 LOWER PASS；effective.effects 已有全部三个 token，不分构造/推进。无参 self.input_types 为空，返回 observed unknown，不掩盖该行为。不能据 token 断言实际执行了 inner；它只是保守上界。 |
| 推进 | advance：连续 next(a) 两次 | 两条 PY.DYNAMIC UNKNOWN；没有每次操作后的状态；类型推断预期 int 也不使执行语义成立。 |
| 交错共享 | alias：a 构造、b=a、next(a)、next(b) | LOWER PASS（演示），P3.IDENTITY UNKNOWN，aliases=[]；详见独立小节。 |
| 耗尽 | exhaust：单元素 chain 连续 next 三次；foreach_exhaust：先 for 再 next | 不能标记 exhausted，后续 next 仍通用 UNKNOWN。循环本身也保留 UNKNOWN；不能把抽象一次遍历说成真实计数耗尽。 |
| 异常后行为 | exception：try next、except RuntimeError、再 next；exception_user：Outer/Inner 推进主动抛异常 | 前者域内模板不声称 list 真会抛 RuntimeError；后者才是实际用户异常输入，静态路径因类/环境/handler 不支持保持 UNKNOWN。runtime 另见真实恢复观察。 |
| 返回/别名传播 | return：返回 chain；relay：b=a 后传 nested consume | return 传出 Iterator[int] 类型，未传对象状态/义务；relay 有词法参数绑定，但 next/返回 UNKNOWN。不能把类型传播误写为义务传播。 |
| 域外拒绝 | generator、deep、tuple、scalar | generator 和 scalar LOWER UNKNOWN；deep 和 tuple 演示 LOWER PASS，其他边界仍 UNKNOWN。后两者在卷宗声明宽域内，若目标是一层 list，它们没有被域门禁拒绝。整体 UNKNOWN 也不能证明拒绝原因是窄域检查。 |

### 4.1 别名对照（单独记录）

alias 程序保留要求的四条语句，另加 `return a is b` 用于观察身份：

```python
a = chain.from_iterable(data)
b = a
x = next(a)
y = next(b)
```

CPython 对精确 builtin 对照输出 `builtin-alias True 1 2 [3, 4]`。Validator 导入演示的实际身份消息为 `UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient`，analysis.aliases 为 `[]`，两个 next 分别给出 PY.DYNAMIC UNKNOWN。原因是 validator.py:189/287 构造 Value 时无 locations，resolve.py:34 对空 locations 返回 UNKNOWN；384 虽原样复制 Value，不能生成缺失的身份；identity_membership.py:21 又拒绝仅由不同 ref 推出同一对象。

**没有证据表明它把两次 next 当作两个独立状态。实际情况是没有任一 chain 状态机实例，next 本身没有契约展开。** 不得以“两个独立状态”替换这个实测结论。identity_control 的 list b=a 能记录 MUST_ALIAS，但 `a is b` 仍 UNKNOWN；identity_same 的 `a is a` 能得 SAME/PASS。这限定了“身份关系是通的”的真实适用面。

### 4.2 异常、生命周期及范围边界

runtime 的一次观测显示构造仅 outer.iter，首次推进才 inner.iter/inner.next；RuntimeError 后下一次 next 返回 7，耗尽后继续 StopIteration 且不增加输入事件。这只证明所造对象在 CPython 3.12.3 的该次行为，不关闭卷宗 missing，不证明所有异常均可恢复，也不修订 T18。

reentry 使用内层生成器递归 next(a)；concurrency 使用 Thread(target=next,args=(a,)) 与主路径 next(a)；release 使用 b=a、del a、next(b)；lifecycle 尝试 a.close()。它们的静态结果均有 UNKNOWN。del a 是删除一个绑定，不等于对象实际销毁；chain 没有由本卷宗承诺的 close 方法。没有进行真实并发调度或重入行为认证，未伪造释放后行为。

输入域规则实际递归接受 list/tuple/str（深度保护 32），不是“一层嵌套”。tuple 是非 list 但属于当前域；scalar 42 才是确定不符合外层 iterable 的反例。生成器即使 CPython 可运行也不能得到当前卷宗演示域支持。不能按提示词的示例标签把真实宽域误称域外，更不能将宽域 PASS 当作窄域拒绝通过。

### 4.3 逐字输入与输出摘录

下面从本次运行的 results.json 与 probes.out 同源记录生成，省略重复 property 元数据；完整报告与 effective_view 原样在 results.json，probes.out 的每行按相同 key 对应。每条检查消息不改写。

#### construct:dependency_imports

```python
from itertools import chain
def probe():
    return chain.from_iterable([[1, 2], [3, 4]])
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'builtin': 'int'}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'builtin': 'int'}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'builtin': 'int'}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "25c69608527f8e00f9f48568be5bf81c97f93623ad3cc19c25d906f52ce0f6f1", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### advance:dependency_imports

```python
from itertools import chain
def probe(data):
    a = chain.from_iterable(data)
    x = next(a)
    y = next(a)
    return y
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "2e616aa5c489fdceef3057b5a07bb91f09fcd7d8b2288747b817924296811377", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### alias:dependency_imports

```python
from itertools import chain
def probe(data):
    a = chain.from_iterable(data)
    b = a
    x = next(a)
    y = next(b)
    return a is b
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "b37c9ddb128f57255b39b26cde5ec27ba1e7464ca2921c60e8683f01aeb6e9f1", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### exhaust:dependency_imports

```python
from itertools import chain
def probe():
    a = chain.from_iterable([[1]])
    x = next(a)
    y = next(a)
    z = next(a)
    return z
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "de11ab093ed870ebf5472633a52c2ed4347265aef9886b2e97e1f4eb8f915606", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### foreach_exhaust:dependency_imports

```python
from itertools import chain
def probe():
    a = chain.from_iterable([[1]])
    for x in a:
        pass
    return next(a)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "iteration outside homogeneous exact-int sequence: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "23d9b1c80af6b671b31eb2b0086117b92fd8b3817655cbbb7cfc9b89d1d7099e", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### exception:dependency_imports

```python
from itertools import chain
def probe(data):
    a = chain.from_iterable(data)
    try:
        x = next(a)
    except RuntimeError:
        pass
    return next(a)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "e3c6523bd8136c161bc9bc8318b5b0f9a841aef195f346d94c6bb8365e020a9d", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### exception_user:dependency_imports

```python
from itertools import chain
"""CPython observation only; separate from static-validator evidence."""
from itertools import chain
import platform

class Inner:
    def __init__(self, events): self.events, self.n = events, 0
    def __iter__(self): self.events.append('inner.iter'); return self
    def __next__(self):
        self.n += 1
        self.events.append('inner.next:'+str(self.n))
        if self.n == 1: raise RuntimeError('audit-inner')
        if self.n == 2: return 7
        raise StopIteration

class Outer:
    def __init__(self, events): self.events, self.n = events, 0
    def __iter__(self): self.events.append('outer.iter'); return self
    def __next__(self):
        self.n += 1
        self.events.append('outer.next:'+str(self.n))
        if self.n == 1: return Inner(self.events)
        raise StopIteration

def probe():
    events = []
    a = chain.from_iterable(Outer(events))
    try:
        x = next(a)
    except RuntimeError:
        pass
    return next(a)
```

```text
default [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: module prelude is not statically established; unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "exception handler binding is not established: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: module prelude is not statically established; unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "exception handler binding is not established: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: module prelude is not statically established; unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "exception handler binding is not established: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {}}
```

#### return:dependency_imports

```python
from itertools import chain
def probe(data):
    return chain.from_iterable(data)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "PASS", "expected {'iterator': {'element': {'builtin': 'int'}}}, observed {'iterator': {'element': {'builtin': 'int'}}}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "PASS", "expected {'iterator': {'element': {'builtin': 'int'}}}, observed {'iterator': {'element': {'builtin': 'int'}}}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "452b2a8b6339f22b175b195379f8991eda678f56746b0e5c4603e6ded6e31124", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### relay:dependency_imports

```python
from itertools import chain
def probe(data):
    def consume(a):
        return next(a)
    a = chain.from_iterable(data)
    b = a
    return consume(b)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "nested invocation terminal value"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "nested invocation terminal value"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "nested invocation terminal value"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:5:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "9c1a67643b0aa64167c4ce25f8eb16737cec6a180993aa4b1b2d1e2152f6cb5a", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}, "fn:probe/op:7:4/value": {"function": "fn:probe/function:consume:3", "parameters": {"fn:probe/function:consume:3/sym:a": {"type": {"iterator": {"element": {"builtin": "int"}}}, "source": "explicit"}}, "definition_state": "native-lexical-instance"}}}
```

#### generator:dependency_imports

```python
from itertools import chain
def probe():
    return chain.from_iterable([(x for x in [1, 2])])
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {}}
```

#### deep:dependency_imports

```python
from itertools import chain
def probe():
    return chain.from_iterable([[[1, 2]]])
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'list': {'builtin': 'int'}}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'list': {'builtin': 'int'}}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'list': {'builtin': 'int'}}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "f65cbd80ebc9464e98e53b4ec66401810bf458a3e3000a12cdfdb8f3e18765c5", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### tuple:dependency_imports

```python
from itertools import chain
def probe():
    return chain.from_iterable(((1, 2), (3, 4)))
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "e52371211591b4f315f0a950d2732eda329a53a5d10c5a6633ea8f123cc757b7", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### scalar:dependency_imports

```python
from itertools import chain
def probe():
    return chain.from_iterable(42)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'iterator': {'element': {'unknown': True}}}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {}}
```

#### reentry:dependency_imports

```python
from itertools import chain
def probe():
    def inner():
        yield next(a)
    a = chain.from_iterable([inner()])
    return next(a)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {}}
```

#### concurrency:dependency_imports

```python
from itertools import chain
from threading import Thread
def probe(data):
    a = chain.from_iterable(data)
    t = Thread(target=next, args=(a,))
    t.start()
    return next(a)
```

```text
default [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PY.DYNAMIC", "UNKNOWN", "environment_or_type_information_missing: unreviewed module initialization/import bindings: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: environment_missing: source prelude or imported-object writes unresolved: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {}}
```

#### release:dependency_imports

```python
from itertools import chain
def probe(data):
    a = chain.from_iterable(data)
    b = a
    del a
    return next(b)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "syntax_unsupported: Delete has no established canonical expansion: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "syntax_unsupported: Delete has no established canonical expansion: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "syntax_unsupported: Delete has no established canonical expansion: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "cc3b01ff2f7954abc164b56ddb93ec82f5e8f62797f00927550908b7fcbbaa8a", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### lifecycle:dependency_imports

```python
from itertools import chain
def probe(data):
    a = chain.from_iterable(data)
    a.close()
    return next(a)
```

```text
default [["PRIMITIVE.LOWER", "UNKNOWN", "itertools.chain.from_iterable: admission pending; no reviewed semantic expansion"], ["PY.DYNAMIC", "UNKNOWN", "primitive_admission_pending: pending primitive: itertools.chain.from_iterable: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'unknown': True}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
reverse_demonstration [["PRIMITIVE.LOWER", "PASS", "P4.1 bounded mechanism demonstration; not admission or IR equivalence"], ["PY.DYNAMIC", "UNKNOWN", "name_unresolved: type_unknown: lexical slot resolved; callable runtime value is unknown: dynamic protocol may call, raise or affect shared state"], ["PY.DYNAMIC", "UNKNOWN", "external_contract_missing: external_contract_missing: dynamic protocol may call, raise or affect shared state"], ["TYPE.RETURN", "UNKNOWN", "expected {'builtin': 'int'}, observed {'unknown': True}"], ["EFFECT.BOUNDARY", "UNKNOWN", "shared-effect upper bound could not be established"]]
effective_view {"effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "aliases": [], "primitive_bindings": {"fn:probe/op:3:4/value": {"primitive": "itertools.chain.from_iterable", "semantic_expansion": {"reason": "P4.1 bounded mechanism demonstration; not admission or IR equivalence", "primitive": "itertools.chain.from_iterable", "dossier_digest": "40ed3bcf5d4e0a1b98d06e48d3b07263383c558089363d37dcf569268294ef56", "proposal_digest": "8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992", "transition_table_digest": "a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a", "source_digest": "764e6f6d6b7cdbc31ecd449eeaf4408af0347e1d6d342568cf2a091fbe0c05c3", "contract_checks": {"exact_input_domain": "PASS"}, "levels": {"E1": "complete", "E2": "partial", "E3": "NOT_RUN"}, "missing": ["1: direct doctest absent; upstream unit tests are not doctests", "3: __next__ user exceptions and all post-error behavior unobserved; E2 criterion 2 unmet", "4: reentry/concurrency/consumption-time mutation unobserved", "5: cross-version/implementation outside CPython 3.12.3 scope", "6: no universal Python dynamic-protocol proof; strict in-domain alias-sharing observation remains UNKNOWN (probe/derived-iterator observations do not extend scope)", "7: IR equivalence NOT_RUN; E3 finite-domain exhaustive method proposal deferred", "8: flatten closure outside this dossier; domain, types and aggregate obligations remain"], "execution": "no source/provider invocation; explicit captured report evidence", "effects": ["possible_call", "possible_exception", "unknown_shared_effect"], "admitted": false, "ir_equivalence": "NOT_RUN"}, "execution_route": "stateful-evidence-demonstration"}}}
```

#### identity_control:dependency_imports

```python
def probe():
    a = [1, 2]
    b = a
    return a is b
```

```text
default [["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
demonstration [["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
reverse_demonstration [["P3.IDENTITY", "UNKNOWN", "UNKNOWN: P2 exact referent provenance missing; reachability/alias locations alone are insufficient"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
effective_view {"effects": [], "aliases": [{"node": "fn:probe/op:3:4", "symbols": ["fn:probe/sym:a", "fn:probe/sym:b"], "relation": "MUST_ALIAS_WITHIN_SINGLE_EXECUTION"}], "primitive_bindings": {}}
```

#### identity_same:dependency_imports

```python
def probe():
    a = [1]
    return a is a
```

```text
default [["P3.IDENTITY", "PASS", "SAME: same resolved reference evaluated without intervening effects"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
demonstration [["P3.IDENTITY", "PASS", "SAME: same resolved reference evaluated without intervening effects"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
reverse_demonstration [["P3.IDENTITY", "PASS", "SAME: same resolved reference evaluated without intervening effects"], ["TYPE.RETURN", "PASS", "expected {'builtin': 'bool'}, observed {'builtin': 'bool'}"], ["EFFECT.BOUNDARY", "PASS", "no unresolved shared effects in the analyzed subset"]]
effective_view {"effects": [], "aliases": [], "primitive_bindings": {}}
```

运行汇总原文：

```text
environment {"implementation": "CPython", "optimize": 0, "python": "3.12.3"}
cases 38 adapter/direct equality verified
```

CPython 独立观察原文：

```text
runtime CPython 3.12.3
construct ['outer.iter'] same_object True
first RuntimeError audit-inner events ['outer.iter', 'outer.next:1', 'inner.iter', 'inner.next:1']
alias-second value 7 events ['outer.iter', 'outer.next:1', 'inner.iter', 'inner.next:1', 'inner.next:2']
exhaust StopIteration  events ['outer.iter', 'outer.next:1', 'inner.iter', 'inner.next:1', 'inner.next:2', 'inner.next:3', 'outer.next:2']
after-exhaust StopIteration  events ['outer.iter', 'outer.next:1', 'inner.iter', 'inner.next:1', 'inner.next:2', 'inner.next:3', 'outer.next:2']
builtin-alias True 1 2 [3, 4]
generator [1, 2]
deep [[1, 2]]
tuple [1, 2, 3, 4]
scalar TypeError
```

## 5. 总体结论

**无法支持**。决定性缺口是：返回对象没有可用的 referent/state 关联；后续 next 缺少推进语义；构造的延迟效果和后续义务没有与返回对象关联并移交；耗尽与异常之后无状态位置检查。既有 effects 上界与 UNKNOWN 的失败关闭是有效保护，但不是协议组合能力。

未得到一组同时满足表达、传播、检查且机器可隔离的完整 chain 使用范围，所以不判“可证明的受限支持”。单独原地身份、宽域类型谓词、返回类型传播等局部能力确实存在，不能因整体不足而抹去；也不能拿它们替代完整的对象生命周期。没有从“缺少接线”直接推导 wire 必须变更；独立验证上下文/账本仍是候选方向。

## 6. 对 M1–M7 的影响

本表是后续可推进范围，不声称已实施任何 M 项。

| 项目 | 可继续 / 被阻塞及原因 |
|---|---|
| M1 | 记录分离、schema/摘要与授权/撤销拒绝、历史快照兼容测试可继续设计实施；它们不证明协议表达能力。 |
| M2 | 三策略分派与无安装/缺记录 UNKNOWN 测试可继续；不得让 stateful 分派直接因卷宗完整给正式 PASS。 |
| M3 | 可继续失败关闭、missing 与超范围拒绝的工程部分；chain 阶段/许可/义务完整正例被能力缺口及现有 missing 阻塞。 |
| M4 | 正常 call、身份防冒充、绑定及撤销机制可隔离推进；chain 正式 active/可用发布依赖语义、证据与独立准入。正常路径不是协议正确性。 |
| M5 | 未安装 UNKNOWN、保留 EFFECT.BOUNDARY 与其他策略不误放行的回归可继续；对象状态、异常与返回/别名义务正例被本审查缺口阻塞。 |
| M6 | 可设计生命周期不变量与发布守卫迁移；完整迁移验收依赖实际 M1–M5 工程、双模回归和摘要/撤销/超域拒绝证据，本轮未做这些工作。 |
| M7 | 隔离拒绝/路由测试可继续；chain 正式正例 BLOCKED：协议语义缺口、相关 missing/E3 未完成、无正式安装路径及独立有效准入。演示 PASS 不解除它们；coverage 不因本审查提升，仍不得宣称 flatten 闭环。 |

## 7. 协议变更提案大纲（不是实现）

1. **语义最小集合**：构造返回对象的稳定 referent；对象→状态集合；construct/next/exhaust/exception 的事件及阶段效果；outer/inner 共享关系；未履行义务的主体、承担者、触发与解除点；正常/异常分支、返回逃逸与未知干扰的移交规则。保持状态与类型分离。
2. **候选形式对比**：BCS 可选契约/Profile 字段承载阶段和状态转移语义，需评估冻结协议兼容与现有消费者；或独立 Profile 验证上下文/状态账本，以 source/bundle/contract/installation 摘要与节点凭据关联对象和义务，拒绝未经授权或陈旧上下文。单独外置账本也必须证明它实际进入调用路径，并不是只写旁证。两种形式尚未选择，不预设要改 wire。
3. **最小范围**：先约束经身份确认且系统能检查的输入域、单线程操作与异常边界；若缩到一层 list，必须增加明确的范围判定规格与反例，不能复用当前宽域谓词冒充。即使输入受限，返回后已经产生的状态与延迟义务仍不能丢。缺证据的并发/重入/释放/别名逃逸保持 UNKNOWN。
4. **传播与拒绝规则**：别名共享同一账本单元；跨函数/返回转移承担者；未知别名/合流取状态集合或 UNKNOWN；异常之后不把 error-unknown 强制当吸收态；撤销、缓存、在途对象策略需明确。无权、超域、未履约与证据缺口必须失败关闭。
5. **提案所需证据**：本次七组探针作为反例基线；完整 source→bundle→call provenance 对照；构造无内层效果、交错推进、重复耗尽、任意用户异常与恢复/不可恢复对照；生成器/深层/tuple/scalar 的精确域判定；返回、参数、别名、合流及未知干扰下义务不丢；摘要篡改、授权缺失/撤销/旧缓存拒绝；明确证据等级与未覆盖状态。审批之后再验证实现及原协议/其他策略回归，不能以本报告授予实现或正式调用资格。

## 8. 对 BIR/BCS 机制的改动

无。未修改生产代码、wire、Profile、catalog/provider/pins、卷宗、准入数据或安装数据。读取并加载真实卷宗，不把 runtime 观察写回认证材料。报告与独立探针是本轮全部交付物；为核对行为不需要修改机制，发现的不足留给后续提案。

## 9. 测试改动清单

无。未新增或修改 tests 文件；没有跳过测试文件、删除/放宽断言。未运行全量或定向 unittest 回归，本轮按提示词只要求实际探针，不声称全量验收。运行 probes.py 38 个上下文组合及 runtime.py，最终均退出 0；Adapter/direct 38/38 逐报告相等；交付 bundle 与所验证输入也为 38/38 相等。探针观察到 UNKNOWN 或范围不匹配是审查发现，未改预期掩盖。第一次尝试使用不存在的 python 命令补充脚本失败，改用 .venv-df/bin/python 后生成并完整重跑，最终输出均来自成功运行。复核另发现给无参程序传空域文档会引入 INPUT.DOMAIN 的 empty domain FAIL；已移除该无关上下文并完整重跑，没有修改生产检查或断言。

提交仅限本报告与 p42-capability-audit 目录；原有未跟踪文件保留。git diff 基线检查不含生产/测试/数据改动；没有推送。

## 10. 与 P4.2 §8.1 的分歧

| 假设 | 本次独立结论与证据 |
|---|---|
| 延迟效果不能 | 一致。construct/advance/foreach_exhaust 原样结果及 validator.py:186/286/618 证实只有函数级效果上界，无阶段。转换表本身确实能记分阶段效果，缺的是调用路径的关联和更新，不能说系统完全没有任何状态描述材料。 |
| 对象身份“关系能，状态不能” | **须收窄**。“关系能”只对部分表达式成立：identity_same 的同 ref SAME/PASS、list control 的 aliases 关系能记录；chain a/b 实测 aliases=[] 且 P3.IDENTITY UNKNOWN，不能据 §8.1 广义措辞声称此返回对象身份已通。对象状态不能与假设一致；也未发现两台独立状态机。 |
| 共享状态仅二元 token | 在本次路径一致：alias 的 effects 三 token、边界 UNKNOWN，缺具体共享对象/生命周期。并非否认 read/write_locations 的其他用途，而是它们没表示 chain 游标。 |
| 跨调用义务不能 | 一致但须澄清：results 的 obligations 确有诊断 ID/node/function/status 等字段，不能说整个系统没有任何 obligation 输出；return 能传 Iterator[int]、relay 能绑定 Value 并并入 child.effects，却没有对象承担者、跨调用移交与履约检查。 |

附：输入范围不是 §8.1 的四项之一。本次确认 in_domain 的宽域门禁存在，但不能约束提示词示例中的一层 list；该差异必须在下一版提案与准入范围中明确。未引用 §8.1 作为上述结论的证明。

### 输入材料指纹

用于区分工作区材料与 main 已跟踪基线，不将未跟踪依据文件误称为该 main 提交内容。

- `reports/data_factory/P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md`: `6656460657c840308a5affcb6065e2dd32662444e14f9436620db49ed61cb4f0`
- `reports/data_factory/p4-primitive-admission/01-chain.json`: `8a0c63a00bac64de37dba105156e8eab4718aeb91c0b64541fa36135099ea992`
- `reports/data_factory/p4-primitive-admission/01-chain-state-transitions.json`: `a473406cd89213dfd4e0b953bac389437daacedfc90069b0b7ea00f641d0aa7a`
- `reports/data_factory/G4_CHAIN_ADMISSION_PREP_20261205.md`: `d0b62c1b2047472d3fb4cde75053b4cf3df7f4d79f147512f261dc6eb67d09d7`
- `reports/data_factory/semantic-kernel-v03/pilots.py`: `bad3e05d5603775514fc3b75efa2ef306301cba1038f6e3e59841fdd7cd4c5b6`

本审查不批准任何 Primitive，不启动实现，不修改 wire。
