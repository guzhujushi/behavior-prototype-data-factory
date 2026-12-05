# 正式有状态 Primitive 的安装机制缺口

> 下面是问题本身的描述与想问的问题，不含项目背景以外的附加内容。

## 背景（最少必要）

- 我们在做一个行为模型 / IR 系统（BIR/BCS），Primitive 是模型能用的原子操作。
- `itertools.chain.from_iterable` 是一个有状态/惰性的候选 Primitive：返回一个惰性拉取输入可迭代对象的迭代器，有共享状态、惰性效果、异常时序。
- P4.1 是一条有状态候选的认证路线：卷宗 + 证据等级 E1（有限轨迹）、E2（状态转移覆盖）、E3（IR 等价证明）。chain 目前是 E1 complete、E2 partial、E3 未跑。准入是单独的人工决定，尚未做出。
- 已有一条**演示** verdict 路径能跑通：Validator 被显式传入卷宗快照（`stateful_dossiers`）、受信调用凭据（`bind_calls`，用受信定义环境恢复）和精确输入域时，`certify_stateful` 返回 PASS，Validator 报 PRIMITIVE.LOWER PASS，返回类型为 `Iterator[int]`。但 proof 里明确写 `admitted=false`——这只是演示，不是安装。

## 问题：没有从准入决定到正式认证/调用的接线

正式认证路线全部拒绝这个有状态契约，且演示路径与正式路径不连通：

1. `certify()`（正式 canonical 认证）：按 `NATIVE_TARGETS` 分派，否则要求 `SOURCES` 里有已审过的语义展开。chain 两者都没有 → UNKNOWN（`no reviewed semantic expansion`）。即使在内存里把卷宗的 catalog/provider/pins 加进去，仍是 UNKNOWN。
2. `certify_native()`：即使补上 native 身份、`IMPLEMENTATIONS` 和当前 fixture 摘要，仍返回 UNKNOWN（`native contract outside reviewed binding boundary`），因为 effects/obligations 非空且 contracts 不同。不能为了拿 PASS 而删掉惰性/共享效果和义务。
3. `link_primitives()`：输入 UNKNOWN 时返回 `input type or provider dependency unresolved`；把输入具体化为 `list[list[int]]` 后仍返回 UNKNOWN（`provider evidence/effects do not meet the prototype binding policy`）。effects 非空是独立门禁。
4. `reverse_profile`：pinned-descriptor 分支仍给 chain 设 `pending_primitive`，`reverse_ast` 把它变成 unsupported admission-pending 义务。只在正式 catalog 里注册 chain 不改变这条分派。
5. **Validator 的 unsupported 路径忽略标准 `certify()` 的结论**：它调用了 `certify()`，但不管返回什么都直接报 PRIMITIVE.LOWER UNKNOWN，再走 `unknown_protocol`。实测：把 `certify()` mock 成返回 PASS，Validator 仍输出 PRIMITIVE.LOWER UNKNOWN 和 PY.DYNAMIC UNKNOWN。所以即使正式认证通过了，也不会被用上。
6. `check_completeness` 要求 `record['admitted'] is False`，翻成 True 就抛 ValueError；同一份卷宗在准入后无法通过这道完整性门禁。`certify_stateful` 捕获后会降为 UNKNOWN。
7. 正式路线读的是正式数据文件（`primitives.json`、`providers.json`、`semantic-lowering-pins.json`、`SOURCES`、`NATIVE_TARGETS`、`IMPLEMENTATIONS`），不读卷宗的 `admitted`/`status`。只翻卷宗的 `admitted` 字段对正式认证没有任何作用。另外有多个测试/校验假定“没有任何候选已准入”（例如 `test_no_candidate_is_registered_or_admitted`、`verify_release.py`、`p41-render-check.py` 的受保护字段），安装时必须迁移它们，不能悄悄删断言。

## 想问的问题

1. 正式的有状态认证/安装路径应该怎么设计，才能让一个已准入的有状态 Primitive（带惰性/共享效果、义务和状态转移卷宗）被正式认证并调用，同时不削弱现有的失败关闭门禁（效果策略、native 契约边界、独立证据）？
2. 正式路径应该挂在哪里：扩展 `certify()`/`certify_native()`、新增第三条正式路线（类似 P4.1 的 `certify_stateful` 但正式化），还是改 Validator 的 unsupported 路径让它咨询正式认证？各有什么利弊？
3. Validator 应该怎么处理已正式准入的有状态 Primitive：是让 unsupported 路径咨询正式认证，还是让 translator（`reverse_profile`/`reverse_ast`）对已准入的有状态调用走不同的分派，使其根本不变成 "unsupported"？
4. `admitted` 翻转怎么处理：是保留演示卷宗不可变（作为历史），正式安装用一份独立的记录；还是修改 `check_completeness` 的门禁以允许已准入状态？各有什么利弊？
5. 非空 effects（惰性/共享效果、义务）在 `link_primitives` 和 `certify_native` 里应该怎么处理：有没有办法把效果认证为“有界/已声明”而不是要求它们为空，同时不放宽策略？
