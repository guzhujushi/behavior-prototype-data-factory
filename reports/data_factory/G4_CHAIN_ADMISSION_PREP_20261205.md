# G4 chain 准入准备：正式认证路径缺口核对记录

> 最新状态：用户已明确采用 W3 的九项口径，原计数阻塞解除。下方原记录保留为历史；以文末“九项口径确认后的继续核对”为准。新的停止原因是正式认证/调用路径尚不能承载该有状态契约，不能交付只改准入数据便可生效的安装 diff。没有实施准入。

日期：2026-12-05。分支：`fix/g4-chain-admission-20261205`。

本轮是核对与准备，不是准入。**准备验收未通过，尚不具备交付可实施准入 diff 的条件。** G4 提示词第 5 项要求两组 `10/3/0`，但最新 main 上已经合并的 W3 机制、最终验收记录及本轮真实驱动均为 `9/3/0`。按提示词“只有关键事实对不上才停下（……机制追踪发现与本提示词的描述不符）”停止后续准备。没有修改检查标准、增加 PASS 或恢复已移除的伴生检查。

## 启动守卫与分支

执行 `git fetch origin` 成功；随后 `git rev-parse main origin/main` 两行均为 `a3878a8e5e69a287010704c690708e285fc0b7f6`。首次 sandbox 内 fetch 因 `.git/FETCH_HEAD` 只读失败，使用工具升级权限重试成功，不把首次失败当作远端已刷新。

`git log main -8 --oneline` 包含：

- `9de215e`：G2 重审合并，来源批准落地于 `c70ceb6`。
- `fe9264c`：W3 返回类型应用、verdict 接线和两份上下文域文档。
- `a3878a8`：W3 最终合并，提交说明明确为 corrected nine-item counts。

通过 `git ls-tree -r --name-only main`、`git show main:behavior_proto/validator.py` 和实际驱动核对：真实 prelude、环境批准、stateful_certification、Validator 两处返回类型应用与 reverse/adapter 快照透传均在 main。执行 `git checkout -b fix/g4-chain-admission-20261205 main` 成功。启动前已有大量未跟踪材料，全部保留；已跟踪文件无未提交差异。

## 本轮可跑证据

在仓库根目录执行：

```bash
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B -c 'import json; from tests.test_w3_p1_iterator import real_acceptance; print(json.dumps(real_acceptance(), ensure_ascii=False))'
```

退出 0，输出（末尾 `null` 是驱动返回 None 的序列化结果）：

```text
W3 REAL ACCEPTANCE {"imports": {"A": [10, 6, 0], "B": [9, 4, 0], "C": [9, 3, 0], "observed_return": {"iterator": {"element": {"builtin": "int"}}}}, "prelude": {"A": [10, 6, 0], "B": [9, 4, 0], "C": [9, 3, 0], "observed_return": {"iterator": {"element": {"builtin": "int"}}}}}
null
```

复用已合并的 [real_acceptance](../../tests/test_w3_p1_iterator.py)；未新增或改写测试。该驱动读取真实批准件、从 G1 分支只读读取原件、校验锁定上游提交；Store 使用 TemporaryDirectory，已自动删除。A 不传卷宗，B 仅在进程内 patch 返回类型运算为 UNKNOWN 以隔离 verdict，C 使用真实生产路径；不改生产文件。

## 九项前置条件状态

| # | 命令或证据 | 本轮输出摘要与结论 |
|---|---|---|
| 1 G1 | 上述 real_acceptance 内 original/authorize | 原件摘要 `0fdb4e63691de6f8137c6e2f08557abdf887702bf823d36ad127e5a264102c0f`；有/无 bundle 的原上下文授权均 PASS。通过。 |
| 2 G2 | 启动守卫及真实驱动 | 真实环境批准件可用于两种端到端上下文；尚未单独输出 analyze 的摘要、unknowns、unsafe 和对象身份，不能记作此项完整通过。 |
| 3 W3 | real_acceptance C | 两版 observed 返回均为 Iterator[int]，TYPE.RETURN PASS；使用 W3 对应上下文批准域，未把原 G1 bundle 批准冒充新上下文批准。通过本项端到端要求。 |
| 4 verdict | real_acceptance 内直接 certify_stateful 及 C 逐项断言 | 直接 PASS，proof admitted=false、ir_equivalence=NOT_RUN；C 剩余非 PASS 仅三项聚合，PRIMITIVE.LOWER PASS，pending companion 消失。通过。 |
| 5 四组 | real_acceptance 默认与 C 的 counts 断言 | 实际 `8/6/0、9/3/0、9/7/0、9/3/0`，均零 FAIL。**不满足 G4 字面要求的两组 10/3/0，阻塞。** |
| 6 全量回归 | 本轮未运行全量双模、D1/D2、冻结审计 | 未完成。W3 历史最终记录为 457 项（456 通过、1 原有跳过），不能冒充本轮结果。 |
| 7 卷宗完整 | 下述 JSON 读取；驱动内 load_dossier/certify_stateful | 仍 false/BLOCKED_BY_APPROVAL，P4.1、E1 complete、E2 partial、E3 NOT_RUN；完整 manifest/C0/MISSING 独立逐项审计未完成，不记作整项通过。 |
| 8 无回归/口径变化 | real_acceptance 其他试点断言 | chunked 两版非 PASS 16/20，first 14/14，零 FAIL；coverage flatten 0/7、chunked 0/56、first 0/16。生产差异为空；冻结 AST/版本单独审计未完成，不记作整项通过。 |
| 9 不扩散 | 本轮未逐项读取其余候选 | 未完成，不推断通过。 |

卷宗只读命令：

```bash
.venv-df/bin/python -B -c 'import json; from pathlib import Path; p=json.loads(Path("reports/data_factory/p4-primitive-admission/01-chain.json").read_text()); print(json.dumps({k:p[k] for k in ("admitted","status","state_certification")}, ensure_ascii=False))'
```

实际输出确认 scope 为 `finite exact builtin inputs (finite nesting of list/tuple/str); generator inner inputs excluded; CPython 3.12.3`，missing 列表仍七项。没有将 E2 partial 改写成 complete。

## 冲突原因与准入准备缺口

[W3 最新记录](W3_P1_ITERATOR_20261205.md) 的“总数修正与最终验收”明确四组为 `8/6/0、9/3/0、9/7/0、9/3/0`。[新增测试](../../tests/test_w3_p1_iterator.py) 的 B/C 断言分别为 `(9, 4, 0)`、`(9, 3, 0)`。A 中 10 项包含 pending PY.DYNAMIC；verdict 通过时其伴生检查不再发出，总数减一。PRIMITIVE.LOWER 与 TYPE.RETURN 仅改状态，不新增检查。凑成 10 会改变既有检查集合。

本轮没有自行将 G4 门槛改成 9，也没有将 W3 判为缺失或补做 W3。需要先明确 G4 第 5 项及关联文字沿用 W3 已更正的九项口径，之后才能继续其余核对。

**准入 unified diff：未生成，不能据本报告实施准入。** 消费者完整枚举、正式安装文件/字段清单、provider/catalog/pins/IMPLEMENTATIONS 追踪和可复算的摘要均尚未完成。提前给出推测 diff 会违背“精确、完整、可按表实施”。

已只读确认 [check_completeness](../../behavior_proto/stateful_certification.py) 要求 `record['admitted'] is False`；翻转后会抛出 `ValueError('candidate identity/admission boundary differs')`，无法继续使用同一卷宗通过此完整性门禁。不能据此断言 P4.1 机制应退役；保留演示快照还是调整正式路径的完整影响尚待消费者追踪，结论留待后续准备和用户决定。本轮没有在任何副本翻转 admitted。

## Coverage 诚实声明

**G4 批准本身不产生 7/7。** 计划中依赖导入版 PRIMITIVE.LOWER 与 PY.DYNAMIC 两项可由 G4 正式安装同解，但 EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT 三项聚合仍须 W5 聚合与独立 Oracle；W5 完成前 coverage 仍为 0/7。本轮显式卷宗演示 PASS 也不代表正式 Primitive 已安装或 flatten 已闭环。

## 对 BIR/BCS 机制的改动

无。本分支只新增本报告；不改生产代码、正式数据、版本、coverage 公式、聚合检查、EVIDENCE.INDEPENDENT 或 semantic_kernel 默认值。

## 测试改动清单

无。只运行既有真实驱动。发现关键冲突后按停止条款停止，因此提示词要求的核对前后定向双模及全量双模尚未完成；不声称回归验收通过。未新增仓库驱动或日志；没有合并、推送、暂存或提交。

## 决策摘要（≤300 字）

G2 重审与 W3 均已在最新 main。真实驱动重现 Iterator[int]、verdict PASS 与三项剩余聚合，但四组为 8/6/0、9/3/0、9/7/0、9/3/0，与 G4 两处 10/3/0 冲突，按停止条款阻塞。请先明确沿用 W3 已修正的九项口径；随后继续完整审计和精确 diff。当前不能决定执行准入，chain 仍 admitted=false，W5 仍待完成。

用户一句话决定原话位置：

（留白，等待用户原话；本报告不代填批准，也不构成批准。）

---

## 九项口径确认后的继续核对（最新记录）

用户明确：G4 第 5 项及关联文字采用 `8/6/0、9/3/0、9/7/0、9/3/0`，其余前置与停止规则不变；继续准备，准入另行决定。本节替代上文的计数阻塞结论；这条口径指示不是 G4 准入批准。

### 新的关键事实：正式安装不等于演示 verdict

追踪结果不是一个 `admitted` 字段或三个数据文件即可完成的安装：

1. `certify` 先按 NATIVE_TARGETS 分派，否则要求 SOURCES 中有 reviewed semantic expansion。chain 两者都没有。向内存副本的 catalog/provider/pins 加入现有提案，仍返回 UNKNOWN：`no reviewed semantic expansion`。
2. 即使在诊断进程临时补上 native 身份、IMPLEMENTATIONS 和当前 fixture 摘要，`certify_native` 仍因非空 effects/obligations 及不同 contracts 返回 UNKNOWN：`native contract outside reviewed binding boundary`。不能删去延迟/共享效果和义务以取得 PASS。
3. `link_primitives` 在输入 UNKNOWN 时先返回 `input type or provider dependency unresolved`；仅在内存副本把输入具体化为 list[list[int]] 后仍返回 UNKNOWN：`provider evidence/effects do not meet the prototype binding policy`。effects 非空是独立门禁。
4. `reverse_profile` 现有正常 Primitive 选择仅处理既有种子；chain 的 pinned-descriptor 分支仍设置 pending_primitive。`reverse_ast` 将其变成 unsupported admission-pending 义务。正式 catalog 注册本身不改变这条分派。
5. **更关键的是 Validator unsupported 路径忽略标准 certify 的 verdict**：它拿到 `(verdict, proof)` 后，直接报告 `PRIMITIVE.LOWER UNKNOWN`，接着执行 unknown_protocol。进程内仅 mock certify 返回 PASS，实际仍有 PRIMITIVE.LOWER UNKNOWN 和 PY.DYNAMIC UNKNOWN。这不是可以靠正确 pins 解决的问题。
6. W3 的 PASS 走显式 `stateful_dossiers`、可信调用凭据和精确输入域，绑定 execution_route=`stateful-evidence-demonstration`；`certify_stateful` 的 proof 明确 admitted=false。它不是正式 provider 注册入口。翻转报告的 admitted 会被 check_completeness 拒绝，certify_stateful 捕获后降为 UNKNOWN；翻转不令机制退役，也不建立正式替代路径。

P4.1 提案 §1 已明确旧 canonical/native 路线装不下该契约；本轮没有将这一已知限制说成新回归。本轮发现的关键准备缺口，是**现有 P4.1 仍只实现未准入演示，没有从用户正式准入决定到正式有状态认证/调用的可用接线**。G4 提示词期待可直接实施的完整安装 diff，但该 diff 必须包含生产机制的设计与测试迁移，不能只列字段新值。按“机制追踪发现与本提示词描述不符”的停止规则，停止构造或声称可执行的准入 diff，不擅自放宽已有认证边界。

### 可复现的隔离诊断

以下脚本可保存至 `/tmp` 后以 `.venv-df/bin/python -B <脚本路径>` 运行；本轮用同样代码在独立 Python 进程运行。所有 patch 均随上下文退出恢复，不写正式文件，不在副本翻转 admitted，不调用目标 provider。首次诊断误导入不存在的 verify_snapshot，退出 1；移除该导入后重跑成功，未据失败命令作结论。

```python
import json, itertools
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from behavior_proto import primitive_semantics as s
from behavior_proto.primitive import CATALOG, PROVIDERS, link_primitives
from behavior_proto.providers import IMPLEMENTATIONS
from behavior_proto.validator import validate
from tests.test_w3_p1_iterator import fixture

r = json.loads(Path('reports/data_factory/p4-primitive-admission/01-chain.json').read_text())
ref = r['catalog']['id']
c, p = deepcopy(CATALOG), deepcopy(PROVIDERS)
c[ref], p[ref] = deepcopy(r['catalog']), deepcopy(r['provider'])
with patch.dict(s.PINS, r['pins']):
    print(s.certify(ref, catalog=c, providers=p))
    print(link_primitives(ref, c[ref]['inputs'], catalog=c, providers=p))
# 仅用于逐门禁诊断，不是拟定的最终域或证据策略。
c[ref]['inputs'] = [{'list': {'list': {'builtin': 'int'}}}]
pins = deepcopy(r['pins'])
pins[ref]['semantic_digest'] = s.fingerprint(c[ref])
pins[ref]['independent_fixture_digest'] = s.FIXTURE_DIGEST
target = itertools.chain.from_iterable
with patch.dict(s.PINS, pins), patch.dict(s.NATIVE_TARGETS, {ref: target}), patch.dict(IMPLEMENTATIONS, {ref: target}):
    print(s.certify(ref, catalog=c, providers=p))
    print(link_primitives(ref, c[ref]['inputs'], catalog=c, providers=p))
source, bundle, domain, approvals = fixture()
with patch('behavior_proto.primitive_semantics.certify', return_value=('PASS', {'reason': 'G4 diagnostic mocked success'})) as mocked:
    report = validate(bundle, semantic_kernel=True, source_context=source,
                      input_domain=domain, domain_approvals=approvals)
    print('certify_called', mocked.call_count)
    print([(x['rule_id'], x['status']) for x in report['checks']
           if x['rule_id'] in ('PRIMITIVE.LOWER', 'PY.DYNAMIC')])
```

输出依次为：UNKNOWN/no reviewed semantic expansion；UNKNOWN/input type or provider dependency unresolved；UNKNOWN/native contract outside reviewed binding boundary；UNKNOWN/provider evidence/effects do not meet the prototype binding policy；certify_called=1；`[('PRIMITIVE.LOWER', 'UNKNOWN'), ('PY.DYNAMIC', 'UNKNOWN')]`。

### 数据来源与消费者追踪

只读搜索采用 `rg -n 'admitted|BLOCKED_BY_APPROVAL|primitive-candidates.json|01-chain.json' behavior_proto data_factory tests reports/data_factory/semantic-kernel-v03/*.py`，并额外检查 `reports/data_factory/p4-primitive-admission/*.py`、正式数据加载和 IMPLEMENTATIONS 的引用。下表区分直接字段消费者和间接调用方，避免把所有组件误说成读取该报告。

| 消费者 | 实际读什么 | 翻转/安装后的后果 |
|---|---|---|
| stateful_certification.load_dossier | 指定 proposal 原字节、同名 md、22 个 manifest 文件、primitive-candidates 原字节 | 捕获快照，不读取 admitted/status 作准入；已捕获旧快照不随磁盘改变。 |
| check_completeness | proposal.admitted、catalog.id；候选 admission_volumes.state_certification 与 ir_equivalence | admitted 不严格为 False 即 ValueError；status 并无对应检查。候选认证记录不同也拒绝。 |
| check_dossier → certify_stateful | 上述完整性、22 摘要、三项 pin、转换表、精确环境、scope、调用身份与输入域 | admitted 翻转导致前者抛错、后者 UNKNOWN；不是正式安装成功信号。proof admitted=False 是固定演示声明。 |
| validate 两个 stateful 落点 | 调用者显式快照，内部调用 certify_stateful | 同一报告翻转后重新加载会失去演示 PASS；旧快照仍证明旧演示，不构成正式准入。 |
| certify/expansion | 正式 primitives.json/providers.json、semantic-lowering-pins.json、SOURCES | 不读 01-chain.admitted/status 或候选审批状态；只翻转报告没有作用。canonical pin 第三项是 expansion_source_digest。 |
| certify_native/invoke_native | 正式数据、NATIVE_TARGETS、IMPLEMENTATIONS 对象身份、tests/test_prototype.py 的 FIXTURE_DIGEST | 不解释 provider.entry 字符串，也不自动加载报告指定 Oracle；现有 chain pin 第三项来自 P4 Oracle，和本入口 fixture 不同。即使摘要换成当前 fixture 仍被有状态契约门禁挡住。 |
| link_primitives | 正式 catalog/provider、输入兼容性、环境、dependencies、semantic_revision、evidence.kind、effects | 不读报告状态、pins、entry 或 IMPLEMENTATIONS；保留 effects 即 UNKNOWN。 |
| reverse_profile/reverse_ast | 正式 catalog（种子调用）、pinned-descriptor 身份（chain pending） | 报告状态不参与分派；仅数据安装仍不能自动得到正式 chain call。 |
| primitive.get_summary/expand_body | 正式 catalog 及 expandable/body 文件 | 仅正式安装会出现在检索中；expandable=false 时没有 canonical body；不检查报告准入标志。 |
| tests.test_p4_primitive_admission.test_no_candidate_is_registered_or_admitted | primitive-candidates 各候选 admitted/formal_library_modified，及正式 catalog/providers 不含目标 | 只翻转 01-chain.json 不触发此测试；改候选状态或安装正式条目会失败，必须按新阶段明确迁移测试，不可悄悄删断言。 |
| tests.test_p41_stateful_certification、tests.test_w3_p1_iterator | load_dossier 的现状快照及 admitted=false proof | 翻转现有报告会破坏真实演示集成、直接 verdict 与返回类型断言。保留不可变历史演示件可保留此路径，但正式路径仍须单独接线。 |
| p41-render-check.py | proposal/candidates、历史 de3133f 的受保护字段 | admitted/status/catalog/provider/pins 等任何变动均与历史保护比较冲突；改 candidates 除 state_certification 外字段也失败。只读运行不带 --write。 |
| semantic-kernel-v03/verify_release.py | primitive-candidates 所有 admitted 为 false | 更新候选 admitted 后历史发布校验失败；它验证历史阶段，不能简单当作新阶段验收。 |
| semantic-kernel-v03/prepare_candidates.py | 生成全未准入候选记录 | 生成器而非审批消费者；重跑会重写历史 candidates，不应成为正式安装命令。 |

catalog.revision 必须与 provider.semantic_revision 一致；provider.revision 是 provider 版本，Validator 将其记入 binding；tags 影响检索，不是授权门禁；status/BLOCKED_BY_APPROVAL 是报告与流程状态，不是标准认证的授权输入。provider.entry 当前只是声明，两个认证后端均没有按其字符串动态导入。pins 必须对**最终** catalog/provider 用 fingerprint 重算，而不是文件 raw SHA；独立证据项用文件原字节 SHA256，不能把 tests/test_prototype.py 摘要与 P4 Oracle 摘要互换后声称证据相同。

### 最新九项核对表与证据

| # | 最新结论 | 命令/输出与限制 |
|---|---|---|
| 1 | 通过 | 上文 real_acceptance 已核对原 G1 摘要及 authorize 正反边界。 |
| 2 | 通过 | 下方 analyze 命令：digest=`66d1efa64bdb81127f73d002ac667e452519cec5ddd1f491a7c121b16435d2f3`，status PASS，unknowns=[]，unsafe_initialization=False，chain 身份 True；重算而非沿用旧测试件摘要。 |
| 3 | 通过 | 本轮定向测试再次运行真实 A/B/C，实际 observed Iterator[int]、TYPE.RETURN PASS，两种上下文均通过。 |
| 4 | 通过（演示路径） | 同一驱动直接 certify_stateful PASS，admitted=false、ir_equivalence=NOT_RUN；C 无 pending companion。不是正式安装路径 PASS。 |
| 5 | 通过（用户修正口径） | 两次本轮真实驱动均复现四组 8/6/0、9/3/0、9/7/0、9/3/0；全参 C 的三个非 PASS 仅 EFFECT.BOUNDARY/FUNCTION.LOCAL/EVIDENCE.INDEPENDENT。无域对照仍保留其余原始义务，不能把“三项”要求套到无域组。 |
| 6 | 未完成 | 尚未重跑全量双模、D1/D2 和冻结审计，不能以 W3 历史结果代替；机制停止条件触发后不声称完整验收。 |
| 7 | 通过现状完整性核对 | check_dossier 正常返回 admitted=False；逐项计算 manifest 22/22 摘要相等；p41-render-check 输出 `checked 20 transitions, rendering, manifest, matching certification, protected fields`。scope/等级及 C0 六项通过完整性检查；七项 missing 处置见下。 |
| 8 | 部分完成 | 真实驱动确认其余试点非 PASS 16/20、14/14、零 FAIL、coverage 0/7、0/56、0/16。git diff 为空（报告未跟踪）；本轮不改公式/聚合/版本。尚未独立重跑冻结审计，不能将部分结果写成整项通过。 |
| 9 | 通过现状核对 | glob 逐个读 JSON：02a-iter、02b-iter-sentinel、03a-next、03b-next-default、04-partial、05-islice、06-take 均 admitted=False、status=BLOCKED_BY_APPROVAL。无自动扩散。 |

G2 与卷宗的只读复现命令：

```bash
.venv-df/bin/python -B - <<'PY'
import hashlib, itertools, json
from pathlib import Path
from behavior_proto.definition_environment import analyze
from behavior_proto.input_domain import digest
from behavior_proto.stateful_certification import load_dossier, check_dossier
base = Path('reports/data_factory')
doc = json.loads((base/'flatten-chain-prelude-pending.json').read_text())
allow = json.loads((base/'flatten-environment-approval.json').read_text())['approved_environment_digests']
a, proof = analyze(doc, allow, source=(base/'semantic-kernel-v03/inputs/flatten.py').read_text())
print(digest(doc), proof['status'], a.unknowns, a.unsafe_initialization)
print(a.modules[doc['module']]['chain'] is itertools.chain)
r = check_dossier(load_dossier(base/'p4-primitive-admission/01-chain.json', root=Path.cwd()), 'itertools.chain.from_iterable')
print(r['admitted'], r['state_certification']['levels'])
for e in r['evidence_manifest']:
    print(e['path'], hashlib.sha256(Path(e['path']).read_bytes()).hexdigest() == e['sha256'])
for file in sorted((base/'p4-primitive-admission').glob('0*.json')):
    record = json.loads(file.read_text())
    if 'admitted' in record:
        print(file.name, record['admitted'], record['status'])
PY
.venv-df/bin/python -B reports/data_factory/p4-primitive-admission/p41-render-check.py
```

七项 missing 与 [处置原件](p4-primitive-admission/01-chain-missing-disposition.md) 逐项对应：1 直接 doctest 仍缺；3 任意推进用户异常及异常后行为仍缺，部分首次推进观察不能关闭整项；4 重入/并发/消费期修改仍缺；5 跨版本划出 CPython 3.12.3 域；6 动态协议全称证明仍缺，域内共享也不扩称完成；7 E3/IR 等价阻塞、另行方法提案；8 flatten 闭环划出本卷，交 W5 及任务侧义务。原八项中的第 2 项已有固定构造异常观察而关闭，不在当前七项列表。没有删除未满足项或把 partial 写成 complete。

### 回归证据与未完成项

核对前及核对后均运行以下模块集合，未编辑任何测试：

```bash
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment tests.test_p41_stateful_certification tests.test_w3_p1_iterator
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -O -B -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment tests.test_p41_stateful_certification tests.test_w3_p1_iterator
```

核对前：常规 57 项，13.344 秒，OK；优化 57 项，17.014 秒，OK。真实批准件锁 optimize=0，既有优化模式测试在未优化子进程复核真实件，其余检查直接在 -O 中运行，未改批准环境。

核对后：常规 57 项，15.675 秒，OK；优化 57 项，20.240 秒，OK。四次均退出 0，无失败或跳过。最终 `git diff --exit-code` 退出 0；报告仍是本轮唯一新增文件，保持未暂存。

全量双模、D1/D2 和冻结审计未完成；因此前置条件不能称为全过，G4 准备验收不能通过。没有提交或推送，报告为唯一新增交付物。

### 准入 diff 的准备结论

**未交付可实施的 unified diff。** 已确认必须考虑的文件/字段至少包括正式 primitives.json 的 chain 契约、providers.json 的版本/entry/环境/证据、semantic-lowering-pins.json 的三项摘要及后端、providers.py 的实际身份注册、primitive_semantics.py 的正式有状态认证分派、primitive.py 的效果契约链接策略、reverse_profile/reverse_ast/validator 的正式调用与类型接线，以及报告/candidates 的阶段状态和相关测试迁移。当前不能选定这些字段的最终值并重算“最终摘要”：正式状态认证来源、历史演示快照的保留方式、精确环境与延迟效果的授权消费尚无现成安装协议。仅列一个假定可用 diff 会掩盖上述门禁。

这不是请求直接放宽旧 native 门禁。可继续的设计方向是保留历史未准入演示件与现有失败关闭行为，另设基于用户决定、完整证据钉版和精确域的正式有状态认证/安装路径；其设计必须说明如何处理真实调用身份、参数域、延迟/共享效果、环境、摘要和历史测试。另一种方向是把 P4.1 改为同时支持不同阶段，但不可仅删除 admitted=False 检查。两者都需先明确正式安装机制，再准备精确 diff；本轮未擅自选择或实施。

### 对 BIR/BCS 机制的改动与测试改动

对 BIR/BCS 机制的改动：**无**。测试改动：**无**。所有诊断仅使用进程内副本/patch，未改 catalog、provider、pins、IMPLEMENTATIONS、任何生产文件或 admitted；没有生成拟批准数据文件。准入决定仍由用户另行作出。

### Coverage 诚实声明（最新）

G4 决定本身不产生 7/7；即使后续正式安装机制完成并经用户准入，三项聚合仍须 W5 与独立 Oracle。当前只有显式演示路径得到两项解除；不能据此说正式准入已经准备就绪，coverage 仍为 0/7。

### 决策摘要（≤300 字，最新）

九项计数口径已按用户指示修正，真实 A/B/C、卷宗、G2 来源与其他候选现状核对通过，定向双模各57项通过。追踪确认正式认证仍拒绝有状态契约，且 pending Validator 即使收到标准 certify PASS 也输出 UNKNOWN；现有 PASS 仅是未准入卷宗演示。按机制不符停止规则，尚无可实施准入 diff，全量等验收未完成。应先明确正式有状态安装/认证机制，再续精确 diff；本轮未准入，W5 仍待完成。

用户一句话准入决定原话位置：

（留白。当前只收到计数口径更正与继续准备指示，没有收到准入决定。）
