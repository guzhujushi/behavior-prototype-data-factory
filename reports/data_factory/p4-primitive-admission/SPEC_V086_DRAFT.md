# v0.8.6 工作草稿：P4 逐卷审批与迁移

状态：待审批的规格修订稿。当前正式 BIR v0.2 / BCS v0.1 / Primitive v0.2 不变。

建议新增候选记录字段 admission_volumes[]：id、dossier、proposal、status、test、reuse_decision、ir_equivalence。iter 两种形态、next 两种形态分别有独立卷；六条候选对应八卷，不产生批量批准。

每卷必须有真实目标、版本、签名、参数绑定、契约、状态、效果、异常时点、惰性行为、引用关系、环境、独立证据，以及“不隐藏任务需求/契约/决策”的举证。存疑 DECOMPOSE。

catalog/provider/pins 继续沿用已有字段；未知类型占位不构成合法类型批准。变长签名、效果义务、迭代器状态均待 P1/P2 与认证路线独立审查。不得以已有 pins 摘要替代用户准入。当前所有提案不得安装到正式库。

PASS 必须有受信输入域、兼容类型、环境、契约、效果及批准证据；明确矛盾才 FAIL；信息不足 UNKNOWN。与 compatible() 中两处 FAIL→UNKNOWN 对齐，不改变 coverage 全有或全无计数。不引入 Any，也不批准 P1 类型语法。

认证建议：状态化原生候选评估扩展现有 certify_native 身份/pins/独立 fixture 检查；增加延迟效果、共享状态与耗尽义务前不支持 PASS。canonical 无调用函数路线不适用。take 须先分解并处理 islice 依赖。该建议不是实现授权或准入决定。

## 迁移方案

- 本草稿只扩展审批材料，旧 bundle/wire 无需改写；已有解析器忽略报告字段即可继续读取。
- 原型仅显式 semantic_kernel=True 的逆向翻译可新增 pending obligation 诊断；旧证据不能沿用为新结果，须用原始源码、全新 Store 重验。
- 正式批准若涉及签名、类型、状态或 native 认证，须分别递增对应规格/Profile/Primitive revision，并记录旧→新字段映射与拒绝条件。未知类型不可自动升级为 Iterator；缺审批继续 UNKNOWN。
- 旧训练素材保持原版本锁，不原地改写。重导出必须同时保存 BIR/BCS/Primitive 规格版本、Profile 内容摘要、catalog/provider/pins 摘要、验证器版本及实现摘要、源码/输入域/批准摘要、Python 与依赖版本、验证报告引用。缺锁素材不得补造锁后冒称可复现。
- 回滚使用原组件摘要及源码重验；新报告与旧报告并存，361 函数 yield_results.json 基线绝不覆盖。
