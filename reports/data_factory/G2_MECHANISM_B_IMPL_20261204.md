# G2 机制 B 后续验收（2026-12-05）

**最新结论：验收通过（后续提示词决定 A 的七项口径）。** 本次全量常规与 -O 均为 429 项：428 通过、1 项既有 DF_T21 跳过，零失败。上一轮“验收未通过”记录在本文后半完整保留，不改写其当时的结论与证据。

## 本次决定的执行与测试改动清单

本轮只按 [后续提示词](../../docs/codex-prompts-g2-mechanism-b-followup-20261205.md) 修改以下两个测试方法，没有修改其他测试，也没有新增跳过或删除检查。

1. **决定 A：** [test_g2_mechanism_b.py](../../tests/test_g2_mechanism_b.py) 的 `test_real_four_way_reverse_and_cli_reports`：孤立有 prelude 上限 6 改为 7；进一步断言四组检查/非 PASS/FAIL 数分别精确等于 8/6/0、10/7/0、9/7/0、10/7/0。孤立有 prelude 的非 PASS rule_id 集合必须精确等于 TYPE.INPUT、PY.DYNAMIC、TYPE.RETURN、EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT、PRIMITIVE.LOWER，全部必须为 UNKNOWN；PRIMITIVE.LOWER 的消息必须含 admission pending。因此原六项不能消失或变 PASS，多出的只能是要求出现的第七项，不接受额外 FAIL。
2. **决定 B：** [test_p24_definition_environment.py](../../tests/test_p24_definition_environment.py) 的 `test_source_runtime_constraints_and_profile_changes_invalidate_evidence`，只把末尾 `source+'\n# changed'` 改为 `source+'\nx=1'`，原 `assertIsNone` 不变，其他四种 mutation 及其断言逐字不动。新用例测 S1-a (ii) 的文档外真实顶层语句；单独实跑返回 `(None, {'status':'FAIL','reason':'slice source mismatch'})`。注释不改变 AST，因此旧注释用例不再适用于新身份口径；这不是原测试写错，而是 S1-a 有意取代整源 SHA 语义后的测试迁移。

通过 AST 对照与文本 diff 确认，仅上述两个测试方法有本轮变化。旧的每一种 runtime/profile/constraints/source 失效检查均继续执行。

## BIR/BCS 机制改动

**无新增。** 三个生产文件与上一轮实现的字节 SHA256 完全相同；本次没有为测试通过增加机制分支、函数名特判或特殊事实。冻结 wire、版本、Primitive 准入状态、coverage()/聚合/EVIDENCE.INDEPENDENT、semantic_kernel 默认值都不变。上一轮机制改动的完整说明仍在历史原文中。

## 本次全部验收结果

| 项目 | 本次实跑结果 |
| --- | --- |
| 全量常规 | Ran 429 tests in 976.796s; OK (skipped=1) |
| 全量 -O | Ran 429 tests in 986.506s; OK (skipped=1) |
| G2/P2.4 定向常规 | Ran 30 tests in 7.162s; OK |
| G2/P2.4 定向 -O | Ran 30 tests in 10.932s; OK |
| D1/D2 | Ran 16 tests in 49.412s; OK；D1 10/10、D2 6/6 |
| 冻结审计 | violations=[]；coverage/gate_status/gates 的 AST 均相同 |
| 真实 prelude | analyze PASS；unknowns=[]；unsafe_initialization=False；chain is itertools.chain=True；17 个目标模块绑定、空 scope 依赖零绑定 |
| G1 | authorize PASS，原域摘要 `0fdb4e63691de6f8137c6e2f08557abdf887702bf823d36ad127e5a264102c0f` 不变 |
| CLI | 依赖导入 + 测试 prelude 的完整 checks/gates 与内存调用逐项相等；10 检查/7 非 PASS/0 FAIL，workspace_commit=PASS |
| 其余试点 | chunked 两版 26/16/0、28/20/0；first 两版均 17/14/0；无新增 FAIL |
| coverage | 三试点仍为 flatten 0/7、chunked 0/56、first 0/16，公式与门控不变 |

### 四组对照

| flatten 上下文 | 测试 prelude | 检查数 | 非 PASS | FAIL |
| --- | --- | --- | --- | --- |
| 孤立版 | 无 | 8 | 6 | 0 |
| 孤立版 | 有 | 10 | 7 | 0 |
| 依赖导入版 | 无 | 9 | 7 | 0 |
| 依赖导入版 | 有 | 10 | 7 | 0 |

有 prelude 的两组均建立 `pending_primitive='itertools.chain.from_iterable'`、非空 target、argument_binding=BOUND（孤立 op:10:4、依赖 op:11:4）；DEFENV.ANALYSIS=PASS、FUNCTION.LOCAL=UNKNOWN、workspace_commit=PASS。孤立有 prelude 的七个非 PASS 均为上文指定规则，没有增减。未准入的 Primitive 仍按既有规则阻断业务终审。

### 运行方法与证据边界

以下命令全部在当前 G2 分支工作区执行，使用 `.venv-df` 的 CPython 3.12.3；没有沿用上一轮全量结果。临时数据路径均为允许写入的 /tmp 沙箱目录，Store 与派生文档/allowlist 使用 TemporaryDirectory，结束即删除。

```bash
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B -m unittest discover -s tests
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -O -B -m unittest discover -s tests
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -B -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment -v
TMPDIR=/tmp/vscode-agent-codex-sandbox-I4mvCf .venv-df/bin/python -O -B -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment -v
```

新测试的四组对照使用原 `pilots.py:dependency_imports` 从锁定模块机械生成依赖版源码，验证真实 CLI、任务签名/缓存失效与错误 flag 处理。另一次独立临时 Store 驱动重跑了三试点、analyze、G1 和 CLI，检查上述完整计数及七项 rule_id，结果为 `FOLLOWUP ACCEPTANCE ASSERTIONS: PASS`。G1 域与 allowlist 仍从 G1 分支只读取得，不合入或改写。

常规模测试版 prelude 摘要仍为 `5ff98c99df44f09c4ebd6c2a0a3fb5e3fda01f496fa7d2931694e331e4a73796`；-O 派生文档按实际优化模式记录环境，摘要 `8cd8e815e2833c7f0fdc3ea76b2c6db4f5ab759d88ac07b51dddbe3e7287a1e3`。均仅为 TEST/test-only 的临时授权；未改变原 pending 文档。范围外 88+4 条语句清单与上一轮相同，完整列表保留在历史原文中。

冻结审计仍运行原 `audit_frozen.py` 的全部比较逻辑，仅以 Path.write_text 包装将其 JSON 输出定向至 /tmp，避免覆盖既有审计卷宗；没有修改审计脚本或断言。覆盖 baseline f85040a 的 2796 个文件，allowlist 外 2780 个文件未变，violations=[]。

**本次机制验收未通过项：无。** 此结论只指后续提示词决定 A/B 修订后的机制验收。G2 来源重审与 G4 仍是之后的单独决定；原 review=pending、chain.from_iterable admitted=false 保持不变。继续使用 `fix/g2-mechanism-b-20261204`，没有 reset、新建分支、合并、推送或提交。

---

# 上一轮验收记录（历史原文，以下结论仅对应上一轮）

# G2 机制 B 实现与自测记录（2026-12-05）

**当前结论：验收未通过。** B1/B2/B3/B4/B5/S2-a 的实现已验证能建立真实导入绑定并贯通 CLI，但存在两项明确的要求冲突：孤立版出现 pending Primitive 后非 PASS 为 7，超过要求的 6；S1-a 取消整源哈希比较后，既有 P2.4 的“追加注释必须失效”断言失败。未修改该旧测试，未删除检查，未通过特殊判定凑绿。全量结果见下表。

## 对 BIR/BCS 机制的改动

- **冻结 wire、执行语义、版本与必填字段：无改动。** 不新增 BIR 算子或 BCS 字段，不改 Runtime/Scorer、coverage()、gate_status/gates、EVIDENCE.INDEPENDENT、Primitive catalog/provider 或 P4.1 卷宗。semantic_kernel 默认值保持 False。
- **分析与事实供给机制：有改动。** prelude 可声明 scope；分析器在全模块无重绑定检查通过后，只建立范围内的定义与导入事实。S1-a 从“上下文整源 SHA 相等”改为“函数 AST 一致 + 其余顶层语句属于文档目标模块的 AST 语句集合”。scope 是 prelude 字段，不是 BCS 字段。
- **翻译结果的影响：有变化。** 对有测试环境授权、绑定完整且无未知初始化的切片，B5 把实际导入对象传入现有名称解析器。孤立版从未解析名称变为既有 pending_primitive 路径，产出的仍是现有 unsupported/义务表示；pending 调用没有获得执行或效果契约。Validator 自己重新分析环境，批准标签不会直接变成行为 PASS。
- **信任面：** 复用原有 TRUSTED_MODULES 模块白名单（12 个，含 itertools），没有新增模块或按试点函数名特判。范围外语句不是完整初始化证明，必须接受 scope 对应的单独来源评审；本任务不作该决定。

## 分支、预核对与材料

分支 `fix/g2-mechanism-b-20261204` 从 `main=de3133f0d5094ee64fe6e42df8108e53558bc9e1` 创建。没有合并、推送或提交。已有未跟踪文件保留；实现只涉及提示词允许的三个生产文件、新测试与本报告。

原提示词曾要求任意行号不符即停止，上一轮因此留下停止记录。此次最新提示词改为按实际符号继续；本报告取代上一轮停止记录。预核对的实际位置：原 definition_environment 全树 Global 扫描 181–185，builtin 属性写扫描 186–192；原 CLI 静态限制 44–45、配对 46–47、签名 66–67、reverse 调用 97；原 reverse_ast 合入 module_bound_names 为 472。最新版已更正这些引用。

关键前提均核实：TRUSTED_MODULES 原 32–33 含 itertools；analyze 不校验文档顶层键集，仅校验 constraints 等内部形状；pilots.py 的 dependency_imports（24 行）用 ast.unparse（31 行）机械拼接导入；试点切片来自原 inputs/flatten.py。

阅读了机制提案全文、两份 P2.4 报告及最小闭环方案。最小闭环方案和 G1 域/allowlist 仅在 G1 分支，使用只读 `git show fix/g1-flatten-domain-approval:<path>` 读取，没有把它们复制或合入本分支。外部核实记录 `~/workspace/proactivity/g2-verification-20261204.md` 本机不存在；改为复现实跑：未加 scope 的真实测试版 prelude 为 UNKNOWN，93 unknowns、unsafe=True、chain=None，四组旧行为计数见下表。

## 实现位置

| 项目 | 文件与实际行号 | 行为 |
| --- | --- | --- |
| B1 | [definition_environment.py](../../behavior_proto/definition_environment.py) 55、160、254、334 | 有 scope 时按顶层语句 span 过滤；缺少模块条目等于空范围；逐 span 校验，错误返回带模块/span 的 UNKNOWN；属性写 unknown 路径也受范围限制；全模块 bound_names 与 Global 扫描保留 |
| B2 | [definition_environment.py](../../behavior_proto/definition_environment.py) 63、87、341 | Analysis 构造前检查；受保护集由范围内绑定和选中函数名计算；扫描 Store/Del、walrus、global/nonlocal、推导式、for/with、except 名、def/async/class、import 别名、match 捕获；失败不建立绑定 |
| B3 | [definition_environment.py](../../behavior_proto/definition_environment.py) 190 | 复用既有 TRUSTED_MODULES，绝对 from-import 直接保存 live 属性；缺属性仍 UNKNOWN；相对导入继续走文档依赖，不执行来源源码 |
| B4 / S1-a | [definition_environment.py](../../behavior_proto/definition_environment.py) 326 | 取消 slice_hash 的整源比较；保留该字段及摘要覆盖，采用函数 AST 和其他顶层语句 AST 两项核验；文档外 import os 返回 FAIL slice source mismatch |
| B5 | [reverse_ast.py](../../behavior_proto/reverse_ast.py) 481 | 仅分析无 unknown 且非 unsafe 时，注入 scope 内的受信 from-import；排除 module assigns 与 global_writes；不注入函数定义；保留默认 semantic_kernel=False |
| S2-a | [cli.py](../../data_factory/cli.py) 43、55、80、111 | 增加两个 flag、静态模式/配对/allowlist 形状校验，文档及批准列表进入任务签名，传给 reverse；原 domain 行为保留 |

scope 外星导入只对绑定模块构成 B2 失败：依赖模块的导入绑定其自身名字空间，不会直接重绑定目标模块名字。代码和正反测试均记录该边界。scope 内未建模语句仍置 unsafe 并清除绑定；甚至空 Try 也保守处理。范围外未知调用、属性写、空范围依赖不产生 unknown。

## 机制实跑

测试文档每次从原 pending JSON 派生，仅在临时目录写出；真实来源与模块语句表不变，加 scope 与 TEST/test-only 的 review，摘要作为测试 allowlist。常规模测试版摘要：

`5ff98c99df44f09c4ebd6c2a0a3fb5e3fda01f496fa7d2931694e331e4a73796`

-O 测试另将派生文档 environment 设为当前解释器模式，并让 CLI 子进程沿用 -O；摘要为 `8cd8e815e2833c7f0fdc3ea76b2c6db4f5ab759d88ac07b51dddbe3e7287a1e3`，不能复用 optimize=0 的授权。原始 pending 文档未改变，文件字节 SHA256 为 `746a096e1900f38a6bb0ff2d3eca881a116ee4ca6cf1005931b0ad234914395c`；其 recipes 源码与 checkout `aa9977698a5e6ae15d3fdfac08a5fc5621c4e179` 逐字一致。分析绑定模块有 17 个绑定（16 个导入 + flatten），依赖模块零绑定，分析结果：

```text
status: PASS
unknowns: [] (0)
unsafe_initialization: False
chain is itertools.chain: True
```

生产来源仅 AST 解析，没有执行或导入 more-itertools 源码。缺受信属性、授权缺失、scope 摘要改变、非法 span、全部列出的重绑定形式、绑定模块星导入、scope 内未知初始化都有 fail-closed 测试。改名的 `relay(items)` 与别名 `link` 也能产生相同 pending Primitive，未硬编码 flatten/chain 拼写。

## 四组对照与 CLI

所有 reverse 调用均 `context='slice'`，无 input_domain，Store 在 /tmp 临时目录并自动删除。依赖导入源码通过原 pilots.py 的 dependency_imports 生成，没有手写导入块。测试版文档/allowlist 也仅写临时目录。

| 上下文 | 测试 prelude | 基线 检查/非PASS/FAIL | 实现后 检查/非PASS/FAIL |
| --- | --- | --- | --- |
| isolated | 无 | 8 / 6 / 0 | 8 / 6 / 0 |
| isolated | 有 | 11 / 9 / 0 | **10 / 7 / 0** |
| dependency_imports | 无 | 9 / 7 / 0 | 9 / 7 / 0 |
| dependency_imports | 有 | 10 / 8 / 2 | **10 / 7 / 0** |

两种有 prelude 的版本：target=`itertools.chain.from_iterable`，pending_primitive 同值，argument_binding=`BOUND`。孤立版调用位于第 10 行（返回节点 op:10:4）；依赖版第 11 行（op:11:4）。两者 DEFENV.ANALYSIS=PASS、FUNCTION.LOCAL=UNKNOWN、workspace_commit=PASS。

CLI 真正运行 `python -m data_factory.reverse_translate --config configs/data_factory.json --input <临时依赖版源码> --root <临时Store> --context slice --resume g2-b-cli --definition-environment <临时测试文档> --environment-approval <临时allowlist>`。依赖版结果 10/7/0；**全部 checks 与 gates 均与内存调用逐项相等**。相同任务可 replay；改变 allowlist 或文档不能 replay 旧结果。配对错误、live 模式、错误键集/值类型均由 parser 拒绝。

## 验收逐项结果

| 验收 | 结果 |
| --- | --- |
| 1 真实 prelude 分析 | 满足：0 unknown、unsafe False、live chain 同一对象；范围外 88+4 语句见末节 |
| 2 孤立版 | **不满足**：pending_primitive/target/BOUND 均成立，但 7 非 PASS > 6 |
| 3 依赖导入版 | 满足：PRIMITIVE.LOWER 保留，DEFENV PASS、FUNCTION.LOCAL 非 FAIL、workspace_commit PASS，7 非 PASS、0 FAIL |
| 4 全量双模回归/冻结/D1D2 | 不满足全绿要求：基线双模 415 项均通过（1 既有跳过）；实现双模均 429 项，426 通过、2 失败、1 既有跳过。冻结审计 0 违规，D1/D2 16/16 |
| 5 G1 | 原 G1 域+allowlist 的 authorize(...,bundle=prepare(selected)['bundle'],source=selected) 为 PASS；摘要 `0fdb4e63691de6f8137c6e2f08557abdf887702bf823d36ad127e5a264102c0f` |
| 6 其他试点 | chunked 孤立 26/16/0、依赖 28/20/0；first 两版均 17/14/0，均与基线相同；三试点 coverage 仍 0/7、0/56、0/16 |
| 7 CLI | 满足：依赖导入+测试授权 prelude 报告与内存调用完全一致；任务签名与输入一起失效 |

### 命令与全量输出摘要

全量基线在生产代码未修改时运行；最终全量在 main 的临时源码副本加同一实现运行，与基线隔离。基线结束后再将三个生产文件同步回本分支；临时副本与本分支逐字校验。使用同一个 `.venv-df/bin/python`（CPython 3.12.3）；TMPDIR 指向允许写入的 /tmp 沙箱目录。

```bash
TMPDIR=<临时目录> .venv-df/bin/python -m unittest discover -s tests
TMPDIR=<临时目录> .venv-df/bin/python -O -m unittest discover -s tests
TMPDIR=<临时目录> .venv-df/bin/python -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
TMPDIR=<临时目录> .venv-df/bin/python -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment -v
TMPDIR=<临时目录> .venv-df/bin/python -O -m unittest tests.test_g2_mechanism_b tests.test_p24_definition_environment -v
```

| 运行 | 输出 |
| --- | --- |
| main 基线常规 | Ran 415 tests in 1304.884s; OK (skipped=1) |
| main 基线 -O | Ran 415 tests in 1315.888s; OK (skipped=1) |
| 实现常规 | Ran 429 tests in 1299.611s; FAILED (failures=2, skipped=1) |
| 实现 -O | Ran 429 tests in 1083.217s; FAILED (failures=2, skipped=1) |

定向常规与 -O：30 测试，28 通过、2 失败。本分支常规复验 12.537 秒，-O 复验 17.212 秒，均只有同样两项失败。常规模全量使用同一生产实现；新增测试随后仅修正 -O 环境与子进程参数，常规相关逻辑不变，并在本分支另行复验。失败正是上表两个冲突，没有放宽断言。D1/D2：基线 16/16，70.508 秒；实现临时副本 16/16，74.451 秒。D1 10/10、D2 6/6。

冻结审计调用原 audit_frozen.py 的 main，只把其 frozen-audit.json 写入通过 Path.write_text 包装定向到 /tmp，避免改动仓库中的既有审计产物。脚本的全部比较逻辑没有改动：基线 violations=[]，coverage/gate_status/gates 的 AST 相同；实现后 同样 violations=[]，三项冻结函数 AST 均相同。

四组与其余试点的复现入口是新测试及原 pilots.py 的 dependency_imports。运行分析时按提示词示例从 /tmp/mi-pilot 锁定源码取 flatten，派生文档并调用 analyze；试点对照使用原 inputs 切片。额外核验了来源 checkout 的函数与文档一致。

## 未通过项、定位与修法尝试

### A. 孤立版 6 的阈值与 pending Primitive 的要求冲突

无 prelude 的 6 项非 PASS：TYPE.INPUT、PY.DYNAMIC、TYPE.RETURN、EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT。B5 正常注入后，这 6 项仍然 UNKNOWN，**另新增 PRIMITIVE.LOWER UNKNOWN**，共 7。DEFENV 是新增 PASS，不影响非 PASS 计数。PRIMITIVE.LOWER 与 PY.DYNAMIC 是两个现存独立检查；当前未准入契约不能关闭后者或效果/返回义务。

在临时实现上实跑三种口径（后两项仅进程内诊断，未留在实现中）：

1. 正确 B5 注入：7 非 PASS，pending Primitive 成立。
2. 删除 B5 注入：6 非 PASS，但 pending Primitive 消失，直接违反验收第 2 条。
3. 额外传入 G1 域试图补偿计数：11 检查/8 非 PASS/2 FAIL，原因是原 G1 锁定的 bundle 与新翻译不同（domain bundle revision mismatch）；且这已经偏离指定的无域四组输入。没有修改 G1 文档或批准根来迎合新 bundle。

不能通过删检查、放宽阈值、偷偷添加输入事实或批准 Primitive 解决；上述动作均不在本实现授权范围内。该项需要先统一验收计数口径，或另行提供真正能解除其他义务的机制，后者不属于本分支。

### B. S1-a 与既有整源注释失效测试冲突

原 [test_p24_definition_environment.py](../../tests/test_p24_definition_environment.py) 第 110 行断言 `analyze(doc, approval, source=source+'\n# changed')[0] is None`。追加注释不改变任何顶层 AST，按要求的 S1-a 两项检查仍然通过，因此此断言失败。

实跑三种分析器比较口径（修改的是内存中的自有分析器副本，非来源源码；最终保留第 1 项）：

| 口径 | 旧注释失效测试 | S1-a 文档导入/文档外语句测试 | 未采用原因 |
| --- | --- | --- | --- |
| 按提示词移除哈希，仅两项 AST 检查 | FAIL | PASS | 当前实现；需要解决旧测试要求冲突 |
| 恢复所有文档的整源哈希 | PASS | FAIL | 依赖导入版再次被挡在门外 |
| 仅无 scope 的旧文档保留整源哈希 | PASS | PASS | 仍把 slice_hash 当消费者，违反提示词“改后不再用于相等判断”；没有擅自采用 |

为了满足“保留旧测试不改”和“移除整源哈希”而额外制定“注释必须匹配”的第三条规则，会偏离明确给定的两项 S1-a，故未这样实现。没有删掉或放宽旧断言。

## 测试改动清单

- 新增 [test_g2_mechanism_b.py](../../tests/test_g2_mechanism_b.py)，14 个测试方法，覆盖提示词的七组测试以及改名通用性、授权失效、CLI 缓存签名。绑定形式在 subTest 中逐一检查，未用源代码执行充当真实包分析。
- 新测试开发中的修正：调用 elaborate_reverse 时显式传 semantic_kernel=True（保持生产默认 False）；按实际 calls 的 span 定位而非不存在的 id；把计数断言放到绑定检查之后，确保失败时仍核验该调用的绑定；-O 派生环境记录当前 runtime，子进程沿用 -O。没有放宽任何期望值。
- 既有测试文件改动：无。放宽断言：无。人为新增跳过：无。既有 DF_T21 parquet 缺依赖跳过保留。
- 中间 -O 全量曾因新测试未传优化模式而出现额外失败，修复后停止该被取代的进程并重新运行完整 -O；该中间运行不作为最终结果。新增测试中的真实文档断言没有改为“预期失败”或 skip。

## 范围外语句清单

这些语句仍在文档完整源码/摘要与 statements 清单中，只是不在本次 scope。B2 对绑定模块的范围外语句进行全树静态绑定检查，不把它们当成已经完整建模的初始化。依赖模块星导入只涉及其自身名字空间，故允许空范围但不宣称执行了这些导入。

### more_itertools.recipes（88 条）

```json
[[1, 9], [11, 11], [13, 13], [14, 14], [15, 15], [16, 16], [17, 17], [18, 18], [37, 37], [38, 38], [39, 39], [40, 40], [42, 99], [101, 101], [105, 110], [113, 126], [129, 144], [147, 160], [163, 200], [203, 213], [216, 239], [242, 251], [254, 265], [268, 268], [271, 278], [281, 291], [295, 298], [313, 337], [340, 347], [350, 388], [391, 406], [409, 448], [451, 469], [472, 505], [508, 520], [523, 540], [543, 565], [568, 585], [588, 605], [608, 623], [626, 639], [642, 656], [659, 690], [693, 705], [708, 749], [752, 768], [771, 784], [787, 792], [795, 801], [804, 826], [829, 840], [843, 862], [865, 908], [911, 929], [932, 949], [952, 960], [963, 972], [975, 981], [984, 995], [998, 1036], [1039, 1051], [1054, 1067], [1070, 1070], [1073, 1103], [1106, 1126], [1129, 1137], [1140, 1156], [1159, 1180], [1184, 1196], [1200, 1205], [1208, 1222], [1227, 1227], [1230, 1275], [1278, 1289], [1292, 1334], [1337, 1350], [1353, 1366], [1369, 1385], [1388, 1422], [1425, 1433], [1436, 1467], [1470, 1482], [1485, 1513], [1516, 1528], [1531, 1559], [1563, 1568], [1571, 1597], [1601, 1617]]
```

### more_itertools.__init__（4 条）

```json
[[1, 1], [3, 3], [4, 4], [6, 6]]
```

## 边界与后续

本分支只演示并修复机制，**本轮验收未通过**，不得将绑定与 CLI 跑通描述为准入。G2 来源审查仍待之后单独决定；原 prelude 的 review 仍为 pending，没有签发任何批准文件；chain.from_iterable 的 admitted=false 保持不变。G4 是另行、之后的决定。本报告不替用户作确认，不把 TEST/test-only 的运行授权当成真实来源评审。

当前阻塞已经定位并做了多种实跑比较；继续凑绿会违反提示词的明确限制。因此保留失败与实现供复核，而不修改标准或其他文件。
