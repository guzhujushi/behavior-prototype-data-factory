# G2 核实记录（2026-12-04）

> 结论：**G2 先别批**。prelude 文档本身全对，但它宣称的效果按代码追踪不成立。结论来自静态代码追踪，实跑确认那步在后台会话被拦住了（SSH 不通），尚未跑成——先跑下面那条确认命令再定。

> **更正（2026-12-04，试点级实跑后）：** 下面第 5 条“依赖导入版若传了批准的 prelude，`resolve('chain')` 会从现在的‘能进 PRIMITIVE.LOWER UNKNOWN’变成 `environment_missing`，丢掉已有的 PRIMITIVE.LOWER 检查”这一句追踪预测不成立。实跑（`reverse()` 四组对照，孤立/依赖导入 × 无/有批准 prelude）证明：依赖导入版 + 批准 prelude 时 `analyze()` 在 slice 哈希门（`definition_environment.py:258`）直接 FAIL（`'slice source mismatch'`，因依赖导入版源码是“导入块 + 切片”，哈希对不上只含切片的 `slice_hash`），`definition_analysis` 为 None，环境义务根本没加上，`PRIMITIVE.LOWER` UNKNOWN 保留（op:11:4）。真正的损害是另一条：`DEFENV.ANALYSIS` **FAIL** 被 emit，经 `gate_status` 把 `FUNCTION.LOCAL` 由 UNKNOWN 拖成 FAIL，再使 `workspace_commit` 门 FAIL（10 检查、8 非 PASS、其中 2 个 FAIL）。孤立版 + 批准 prelude 为 11 检查、9 非 PASS（op:10:4 理由由 `name_unresolved` 变 `environment_missing`，仍无 `pending_primitive`，另增 `DEFENV.ANALYSIS` UNKNOWN、context-obligation、`CONTRACT.REQUIRES`）。完整对照见机制修复提案 `g2-mechanism-fix-proposal-20261204.md` §1.1、§1.5（Muse 独立重跑，四组数逐项一致）。

## 核实通过的部分

- **文档机制全对**：模块 SHA（recipes.py `227cd3fd…421f0e`、`__init__.py` `e7988a22…aeccc`）、`slice_hash` `e2fb8313…79a9a3b`（与 G1 域文档的 `source_hash` 同值）、语句表（recipes 90 行、`__init__` 4 行）、span `[19, 36]`（chain 在 21 行）、11 个顶层键、`dependencies`、`package_initialization`、`profile_hash` 均已重算核对。
- **chain 扫描全对**：`chain` 出现 10 处，全是 Load，无任何重绑定或遮蔽（无 Store/赋值/删除/global/nonlocal/推导式/`for`/`with` 绑定，无同名 def/class，无 `as chain`）；顶层唯一的 itertools 导入就是 19–36 行那一条。
- **文档本身不越界**：只主张 chain 导入的定义环境事实，不主张输入域、返回类型、Primitive 准入。

## 发现的机制缺口（阻塞项）

按 `definition_environment.py`、`reverse_ast.py`、`reverse_profile.py`、`validator.py` 的代码追踪：

1. `analyze()` 对真实 prelude 返回 UNKNOWN，且 `unsafe_initialization=True`：`__init__.py` 的星导入（`from .more import *`、`from .recipes import *`）未建模且有效果，每条都会清空全部绑定并污染每个模块；recipes.py 里大量未建模的 `from X import ...` 报“module dependency missing”；`import random` 未建模；随后每个 `FunctionDef` 报“function definition path is not established”。
2. `chain` 的绑定从未建立：`analysis.modules['more_itertools.recipes']` 为空，`global_reference('chain')` 为 None。
3. `elaborate_reverse` 因此把“related definition/initialization path is not established”记入 `profile.environment_obligations`，且不设 `independent_builtins`。
4. `resolve()` 里环境义务检查先于导入/模块名检查，所以 `chain` 解析为 `environment_missing`，目标为 None。
5. 后果：**孤立版** flatten 的 op:10:4 仍是 `name_unresolved`（只换了理由文字），不会出现 `PRIMITIVE.LOWER`；**依赖导入版**若传了批准的 prelude，`resolve('chain')` 会从现在的“能进 PRIMITIVE.LOWER UNKNOWN”变成 `environment_missing`，**丢掉已有的 PRIMITIVE.LOWER 检查**——正是 P4.1 verdict 路线 7→5 需要的那一项。另会多出一条 `DEFENV.ANALYSIS UNKNOWN` 检查。
6. 另：**CLI 没有环境批准的入口**（只有 `--domain-approval`；`reverse()` 从 CLI 调用时不传 definition_environment）。批准文件只能按约定存在、内存内传递（`verify_supply_chain.py` 的做法），没有 CLI 消费者。

P2.4 机制此前只在自有的最小 fixture 上证实过（first 14→10），从未在真实包模块上跑通过——按追踪，真实包这条路是断的。

## 确认命令（天逸，仓库根目录，`.venv-df/bin/python`，只读——测试摘要绝不写入任何文件）

```python
import ast, json
from behavior_proto.definition_environment import analyze
from behavior_proto.input_domain import digest
doc = json.load(open('reports/data_factory/flatten-chain-prelude-pending.json'))
src = open('/tmp/mi-pilot/more_itertools/recipes.py').read()
node = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == 'flatten')
selected = ast.get_source_segment(src, node)
print('no approval:', analyze(doc, (), source=selected)[1])
test = {**doc, 'review': {'state': 'approved', 'reviewer': 'TEST', 'evidence_ref': 'test-only'}}
d = digest(test)
a, e = analyze(test, [d], source=selected)
print('approved status:', e['status'])
print('unknowns:', len(e['unknowns']))
print('unsafe_initialization:', a.unsafe_initialization)
print('chain binding:', a.global_reference('chain'))
print('recipes bindings:', sorted(a.modules.get('more_itertools.recipes', {}).keys()))
print('first unknowns:', e['unknowns'][:5])
```

若追踪正确，预期：不批 → `UNKNOWN 'definition environment not authorized'`；批了 → status `UNKNOWN`、几十个 unknowns、`unsafe_initialization True`、`chain binding None`、`recipes bindings []`。随后还须做试点级检查（改一份 `pilots.py` 传入 prelude）：孤立版 op:10:4 仍为 `PY.DYNAMIC UNKNOWN`；依赖导入版丢掉 `PRIMITIVE.LOWER` 检查。

## 若证实，G2 要改什么才能批（二选一）

- **(a) 改机制，再重验**：分析器须能对真实模块建立 `chain` 绑定（例如对 stdlib from-import / `__init__` 星导入建模而不清空绑定，或用更窄的 prelude），并以一次 `analyze()` 实跑证明 `global_reference('chain')` 非空、孤立版 op:10:4 真正出现 `pending_primitive`。这是代码改动，须另行提案与评审，不是改文档。
- **(b) 改口径**：更正计划 §3(b) 与说明里的预期，把 G2 重定义为“授权这次分析 + 记录 `DEFENV.ANALYSIS`”而已，并明确决定在 (a) 完成前不得把批准的 prelude 传给试点路径。改完后文档可在较窄的基础上批（先填好 reviewer/evidence_ref）。

## 若 (a) 或 (b) 完成后的批准步骤

1. 设 `review.state='approved'`、`reviewer='Muse'`（G1 前例，用户委托审查），`evidence_ref` 填真实指针（说明 §W2 条目 + 扫描结果）。
2. 对**最终版**文档算 `digest()`（`behavior_proto.input_domain.digest`，即 sorted JSON 的 sha256）——必须在 review 字段定稿后算。
3. 新建独立批准文件 `reports/data_factory/flatten-environment-approval.json`，形状 `{"approved_environment_digests": ["<digest>"]}`（按 G1 前例独立成文件，不并入 `fixture-domain-approval.json`；注意此文件没有 CLI 读取方，消费须像 `verify_supply_chain.py` 那样内存内传摘要）。
4. 用上面那条确认命令验证通过，才算 G2 完成。
