# P4 Primitive 候选准入材料与原型接线（2026-12-02）

状态：**PARTIAL，未准入，未闭环，未满足全部验收**。分支 `fix/p4-primitive-admission-20261202` 从 `69be281` 创建；不合并 main。所有候选 admitted=false、formal_library_modified=false、type_notation_is_formal=false。P1/P2/P3 未在此实现或审批。

## 交付与逐卷状态

[单候选模板](p4-primitive-admission/TEMPLATE.md)、[v0.8.6 规格修订及迁移草稿](p4-primitive-admission/SPEC_V086_DRAFT.md)、[原型实现记录](p4-primitive-admission/IMPLEMENTATION.md) 分开保存。正式规格与库不变，八卷均可分别审阅；完整性缺口列在各卷，不能视为可直接准入。

| 卷 | dossier 与提案 | 独立证据 | 当前结论 |
|---|---|---|---|
| 1 chain | [卷](p4-primitive-admission/01-chain.md) / [JSON](p4-primitive-admission/01-chain.json) | 已有 10 正例、5 机械反例、10 轨迹，常规及 -O 重跑全过；新增用户异常身份/时点及有限纯值差分 | DECOMPOSE；IR 等价 NOT_RUN；现有 canonical/native 路线均不足以直接认证共享惰性状态 |
| 2a iter 普通 | [卷](p4-primitive-admission/02a-iter.md) / [JSON](p4-primitive-admission/02a-iter.json) | 3 正例/3 机械错误期望；共享状态、无效输入、有限差分 | 单独待审批；依赖 P1/P2.0/P3.1 |
| 2b iter sentinel | [卷](p4-primitive-admission/02b-iter-sentinel.md) / [JSON](p4-primitive-admission/02b-iter-sentinel.json) | 3/3；Equality 与 Identity 区分、构造不调用、耗尽不再调用 | 单独待审批；不继承普通 iter 的批准 |
| 3a next | [卷](p4-primitive-admission/03a-next.md) / [JSON](p4-primitive-admission/03a-next.json) | 3/3；共享推进、重复耗尽、有限差分 | 单独待审批；无默认形式 |
| 3b next default | [卷](p4-primitive-admission/03b-next-default.md) / [JSON](p4-primitive-admission/03b-next-default.json) | 3/3；默认对象引用、只捕获 StopIteration、有限差分 | T/D 仅描述关联，不批准 P1 语法 |
| 4 partial | [卷](p4-primitive-admission/04-partial.md) / [JSON](p4-primitive-admission/04-partial.json) | 3/3；上游 basetwo doctest；捕获引用、延迟调用、关键字覆盖及绑定错误 | 依赖 P2 signature，不替 P2 决定 |
| 5 islice | [卷](p4-primitive-admission/05-islice.md) / [JSON](p4-primitive-admission/05-islice.json) | 5/5；构造取迭代器、跳过/选中消费、共享推进、耗尽、参数错误及有限差分 | 与 chain 同需共享状态/延迟效果认证；索引校验与跳过推进规则不能直接复用 chain 契约 |
| 6 take | [卷](p4-primitive-admission/06-take.md) / [JSON](p4-primitive-admission/06-take.json) | 3/3；锁定真实目标两条 doctest；源码/提交/模块路径核对、共享消费 | DECOMPOSE 为 list + islice；islice 未准入，依赖未解除 |

除首卷外均使用 [独立 Oracle](p4-primitive-admission/other_oracle.py)，共 23 正例及 23 个机械错误期望；[常规](p4-primitive-admission/other-oracle.json) 与 [-O](p4-primitive-admission/other-oracle-opt.json) 逐项全过。[新增测试](../../tests/test_p4_primitive_admission.py) 有 12 项，覆盖上述协议与状态。所有复用检查均为 DECOMPOSE；没有把多步压成一步放行。

[上游片段与完整文档摘要](p4-primitive-admission/upstream-excerpts.json) 钉住 CPython v3.12.3。partial 是直接 doctest；islice 示例是注释；iter/next 对应章节是契约文字。不存在的直接 doctest 保留 MISSING，不冒称已覆盖。take 钉住提交 aa9977698a5e6ae15d3fdfac08a5fc5621c4e179 与函数切片摘要 b570dd814cdab8bf0a669c22c3d0998ac74c05b03fd43216c454144fcf792b91。有限正反例与轨迹均不是全称等价证明。

## 首卷接线与未满足的验收项

有原始导入及 stdlib 对象身份凭据的单参数调用，能进入现有 certify，报告 PRIMITIVE.LOWER UNKNOWN。wire 仍是 unsupported 义务，不产生未准入的 call，不读取提案 JSON，不修改正式 catalog/provider/pins 或 IMPLEMENTATIONS。阴影绑定、未知拼写、动态展开、错误元数不进入该路径。默认 elaborate_reverse/validate 行为不变；reverse() 的翻译调用点显式开 semantic_kernel，原因与接口详见实现记录。

**不能声称首卷完成全部验收**：ir_equivalence 仍 NOT_RUN。canonical 无调用函数不能表达惰性协议、共享推进、耗尽；native 式身份绑定还缺延迟效果/状态模型及逐卷批准。现有 link_primitives 对有状态效果 provider 也保留 UNKNOWN。只添加 pins 不能补齐这些义务。

原始孤立 flatten 根本没有 chain 导入，name_unresolved 仍存在。不能靠函数名或 chain 拼写猜测受信绑定。有从锁定原模块补入导入的版本才消除调用处的 external_contract_missing，并到达 PRIMITIVE.LOWER UNKNOWN（导入增加一行，节点由 op:10:4 变为 op:11:4）。这与“孤立版 op:10:4 必须消失”的预期存在明确差距；需要受信定义环境输入，不在本分支伪造。

[八项 MISSING 核对与三级证据边界](p4-primitive-admission/EVIDENCE_BOUNDARIES.md) 保留非 TypeError 的 __next__ 异常后行为、重入/并发、跨实现及动态协议全称证明等缺口。no universal Python dynamic-protocol proof 仍成立。

## 三试点：全新 Store 重跑

[pilots-current.json](p4-primitive-admission/pilots-current.json) 使用全新临时 Store，API/CLI bundle 一致；未复用旧 Store。[逐条非 PASS 对照](p4-primitive-admission/PILOT_COMPARISON.md) 完整列出每条基线与当前结果，[机器对照](p4-primitive-admission/pilot-comparison.json) 可复核。

| 试点/上下文 | 基线 coverage | 当前 coverage | 非 PASS 变化 |
|---|---|---|---|
| flatten isolated | 0/7 | 0/7 | 6→6，逐条不变 |
| flatten dependency_imports | 0/7 | 0/7 | 6→7，调用义务变为 admission_pending，新增 PRIMITIVE.LOWER UNKNOWN |
| chunked isolated | 0/56 | 0/56 | 20→20，逐条不变 |
| chunked dependency_imports | 0/56 | 0/56 | 24→24，逐条不变 |
| first isolated | 0/16 | 0/16 | 15→15，逐条不变 |
| first dependency_imports | 0/16 | 0/16 | 15→15，逐条不变 |

flatten 剩余非 P4 阻塞逐条为：TYPE.INPUT 缺受信 list_of_lists 域；TYPE.RETURN 缺 P1 Iterator 元素关联；EFFECT.BOUNDARY 缺共享效果上界；FUNCTION.LOCAL 汇总上述未决义务；EVIDENCE.INDEPENDENT 缺外部集成/验收证据。孤立版本另外有定义环境/导入绑定缺口。不得把首卷接线说成 flatten 闭环。

## 361 函数固定语料重扫

实际按要求复制到 `/tmp/vscode-agent-codex-sandbox-aUYCZq/p4_yield_scan_safe.py` 后运行；[保留的安全副本](p4-primitive-admission/yield_scan_safe.py) 供复核，结果写入 [yield_results_p4.json](p4-primitive-admission/yield_results_p4.json)，Store 独立。只读基线 yield_results.json 扫描前后 SHA256 相同，见 [摘要](p4-primitive-admission/yield-baseline.sha256)。未就地运行原扫描脚本。

完全可降低仍为 **2/361（0.6%）**，rejected=359、error=0；sliced 从历史基线 149 变为 360。[完整摘要对照](p4-primitive-admission/yield-comparison.json) 保留历史与当前数据。该基线来自 2026-11-30，slice 变化包括后续 main 工程改进，不能归功于 P4。本脚本的 fully_lowerable 是原脚本的 slice + 无 unsupported 口径，不是 validator coverage，也不代表任务准入。

## 回归与运行记录

最终全量常规与 -O 均 **362 项：361 通过、1 跳过**（原 350 项 + 新增 12 项；DF_T21 parquet 既有跳过）。[常规日志](p4-primitive-admission/tests-final.log)、[-O 日志](p4-primitive-admission/tests-final-opt.log)。

命令：`.venv-df/bin/python -m unittest discover -s tests -v` 与 `.venv-df/bin/python -O -m unittest discover -s tests -v`。另有 [P4 定向常规](p4-primitive-admission/targeted.log) / [-O](p4-primitive-admission/targeted-opt.log)、[冻结审计](p4-primitive-admission/audit.log)、[D1/D2](p4-primitive-admission/d1-d2.log)。使用仓库 .venv-df 的 Python 3.12.3（具备 httpx/jsonschema）；系统 Python 初次运行因缺 httpx/jsonschema 出现导入/CLI 错误，已切换正确环境重跑，未改代码规避失败。

冻结审计 PASS、0 违规；coverage/gate_status/gates 的冻结 AST 相同；D1/D2 6/6。没有更改冻结任务、Runtime/Scorer/protocol；没有付费 API、密钥访问、50 任务生产、合并或推送。
