# 规格缺口及后续接口

原型 JSON 版本已递增到 `prototype-0.2`。正式 Core、Runtime、IR 和企划书原文件没有修改。读取时仍接受 v0.1 bundle，并按当前检查规则验证；同一份旧数据可能得到更严格的效果判定。

| 问题 | 本轮决议 | 剩余工作 |
| --- | --- | --- |
| 跨域标识与迁移 | 同一个 BCS/BIR bundle 内显式定义 ID 唯一；Primitive 使用自己的 catalog 及 provider 版本 | 冻结跨任务和跨文件前缀、编辑后的持久节点 ID 及迁移工具 |
| 局部规范形与缓存 | 有效语义和来源分离；幂等点为内存 `Normalization`，序列化输出用于检查和存储。验证从 sparse 重建 | M3 设计可持久化规范形重放、按依赖选取失败责任节点；当前 bundle 级摘要保守扩大 STALE |
| 契约合取 | BCS 注册的局部必需契约不得遗漏，相关原子同时检查。闭合谓词可判；自然语言不自动通过 | 父子约束传播、资源与时相上下文、旧状态和异常路径仍需独立设计 |
| 权限与 Frame | 资源声明、可信允许写集合和已推断实际写分离。文件、网络和数据库资源访问始终拒绝；参数 alias 保守 | 组合 Frame、调用图、资源所有权、可信外部事实及实际隔离运行在今后需要独立评测 |
| 运行时对象与名称 | symtable 解析可知的词法身份。动态名、闭包调用/写回的 BIR 和大型模块 loader 暂缓 | 真项目先固定模块、依赖及效果边界，再增加可验证的 lowering |
| 证据等级 | 局部静态证据和独立用例结果分开；业务漂移由测试捕获 | M3 需要带版本和可信来源的外部证据导入、保留反例和选择性失效 |
| Primitive/Composite/Hole | 保留现有 L0/L1/版本和链接；显式无 provider 的外部候选待定。种子库规模不变 | M2 定义共用签名、必要性、phase、provider/权限和 Hole Slice；缺依赖时引导继续分解或补齐 |
| 已知 profile 缺口 | 仅受限同步 lowering；复杂动态协议、异常清理、事务、async、generator、while 和多语言仍在范围外 | 扩展前准备真实原生黑盒 fixture 和效果反例，避免先扩大 grammar |

## M2 可复用的入口

`get_summary(query)` 返回 L0；`expand_body(ref)` 按需回读 L1；`link_primitives(ref, args, env, dependencies)` 返回 `(status, reason, provider)`。检查候选时复用 `validate` 的 L1 引用与 L2 链接、L4 义务状态。Catalog 的 fixture 证据类别只覆盖当前种子测试，调用组合及业务契约需要另测。

## M3 可复用的入口

`normalize(bundle)` 返回 `sparse / semantic / provenance / diagnostics`。`scope_inventory(source)` 可供 Slice 提取词法槽。`validate(bundle, assume_annotations=False, allowed_writes=())` 给出 checks、levels、obligations、evidence、versions、edges 和三道门槛。授权参数必须来自调用方的可信策略，开关只适用于已知精确类型域。`refresh_evidence(checks, current_versions)` 返回包含历史状态的检查副本，再用 `validator.gates` 汇总。完整事务、计划器和业务验收为后续集成。

## 复用与依赖

运行和测试均无第三方依赖。保留原 `unittest` 与 subprocess 差分 worker，增用 `ast`、`symtable`、`compile`、`inspect`、`graphlib.TopologicalSorter` 和 `itertools.product`。当前 CPython 3.12 环境无 pytest 与 Hypothesis。对小型、有限输入域使用穷举属性测试，保留离线可复现；需要更大生成空间时再将同一断言接入 Hypothesis。setuptools 仅用于可选本地打包。
