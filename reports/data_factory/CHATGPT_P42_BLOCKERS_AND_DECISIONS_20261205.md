# 给 ChatGPT 的问题：P4.2 协议能力审查后的阻塞点与待决策点

## 背景

- 目标：让 `itertools.chain.from_iterable` 成为第一个正式安装的有状态 Primitive（P4.2 正式安装机制提案）。
- 刚完成的协议能力审查（Capability Audit，结论：**无法支持**本次要求的完整 chain 协议语义）已合进 main（093dac5）。审查方法：19 个源程序 × 隔离 / 依赖导入两组，全部走真实 `reverse()` / `validate()` 驱动，38/38 适配器与直接报告一致，无 mock。审查不批准任何东西，未改生产代码、未改 wire。
- M1–M7 状态：M1（记录分离）、M2（certify 分派）、M4（Translator/Linker）、M6（测试迁移）可隔离推进；M3、M5、M7 的 chain 正例被阻塞，M7 明确 BLOCKED；coverage 仍 0/7。

## 阻塞点（已核实的事实）

1. **协议语义缺口（审查结论）**：返回对象没有可用的 referent/state 关联；后续 `next()` 缺少推进语义；构造的延迟效果和后续义务没有与返回对象关联并移交；耗尽与异常之后无状态位置检查。现有效果上界（扁平字符串 token）与 UNKNOWN 失败关闭是有效保护，但不是协议组合能力。
2. **对象身份“关系能”须收窄**：只对部分表达式成立（`a is a` 能得 SAME/PASS；list 对照 `b = a` 能记录 MUST_ALIAS）。chain 的 `a`/`b` 别名对照实测 `aliases=[]`、P3.IDENTITY UNKNOWN（Validator 构造返回 Value 时不分配 locations，`resolve.py:34` 的 `alias()` 对空 locations 返回 UNKNOWN）。根本不存在“两台独立状态机”，是没有任一状态机实例，`next()` 本身没有契约展开。
3. **输入域门禁实际是宽域**：`in_domain()` 递归接受 list/tuple/str（深度保护 32），不是“一层嵌套”。`deep`（`[[[1, 2]]]`）与 `tuple` 都在域内、演示 LOWER PASS，不能冒充窄域拒绝。卷宗声明的域是“有限精确内置输入（有限嵌套 list/tuple/str）”，与“一层 list”的说法不一致。
4. **正式安装机制不存在**：`certify()` / `certify_native()` / `link_primitives()` 全部拒绝有状态契约（非空 effects 是独立门禁）；Validator 的 unsupported 路径调用 `certify()` 但丢弃其结论，无条件报 PRIMITIVE.LOWER UNKNOWN；`check_completeness` 仍要求 `record['admitted'] is not False`，翻转 admitted 会抛错。
5. **跨调用义务不能**：卷宗的 obligations 确有诊断字段（ID / node / function / status），但没有对象承担者、跨调用移交与履约检查。`return` 能传出 `Iterator[int]` 类型、`relay` 能绑定 Value 并并入子 effects——那是类型传播，不是义务传播。
6. **证据缺口**：E2 partial（“任意推进时用户协议异常”无观测）；E3（IR 等价证明）NOT_RUN；7 项 missing 未闭合（直接 doctest、任意推进异常、重入/并发、跨版本、通用动态协议证明、E3、flatten 闭合）。
7. **W5 未做**：即使将来 chain 准入，三项聚合（EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT）仍需聚合 + 独立 Oracle，coverage 才能动。

## 待决策的问题

1. **协议变更的形式**：BCS 可选契约 / Profile 字段承载阶段和状态转移语义，还是独立的 Profile 验证上下文 / 状态账本，还是第三种形式？各自的最小范围、对冻结协议的兼容性影响、以及“它实际进入调用路径”的证明方式是什么？
2. **语义最小集合是否完备**：构造返回对象的稳定 referent；对象→状态集合；construct / next / exhaust / exception 的事件及阶段效果；outer / inner 共享关系；未履行义务的主体、承担者、触发与解除点；正常 / 异常分支、返回逃逸与未知干扰的移交规则。这个集合有没有多余或缺失？保持状态与类型分离的前提下，有没有更小的集合？
3. **输入域怎么定**：缩到一层 list（须增加明确的范围判定规格与反例，不能复用当前宽域谓词冒充），还是保留宽的有限嵌套域并如实陈述？两种选择对准入范围、证据要求、以及 flatten 闭环的影响各是什么？
4. **顺序关系**：M1 / M2 的工程（记录分离、`check_completeness` 重构、`certify()` 分派扩展）与协议变更提案，哪些可以现在并行做，哪些必须等协议形式定了再做？
5. **协议变更提案的证据门槛**：审计的七组探针作为反例基线之外，提案本身需要什么证据才算够格进入实现（例如：完整 source→bundle→call provenance 对照、构造无内层效果、交错推进、重复耗尽、任意用户异常与恢复 / 不可恢复对照、精确域判定、返回 / 参数 / 别名 / 合流下义务不丢、摘要篡改与撤销拒绝）？有没有遗漏的证据类型？
6. **是否存在受限支持路线**：在完整协议补齐之前，是否存在某个足够窄、且系统可检查的使用范围，能让 chain 的正式使用先行，而不是等完整协议？如果有，这个范围的精确表述与系统检查点是什么？如果没有，为什么？
