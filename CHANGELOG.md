# Changelog

## Data Factory preparation 0.1.1 · 2026-11-28

- 教师 live CLI 与公共客户端要求通过可见片校验后才允许请求。评测字段在任何网络调用或数据写入之前被拒绝。
- 提示词明确要求非空、独立的分解子任务，原子任务选择其他适用动作。live 回放按提示词和输出 Schema 版本区分。

## Data Factory preparation 0.1 · 2026-11-28

- 增加四脚本、公共 OpenAI-compatible 客户端、Schema/prompt、固定写工具、guarded patch 和真实 v0.2 adapter。
- 增加 Mock/replay 事件、确定性 scorer、质量过滤和 debug JSONL/Parquet、datasets smoke。
- 保留原 behavior_proto v0.2 内核，新增 24 项 DF 验收。正式 Runtime/晋升/业务证据接入仍待后续门槛。

## 0.2.0 · 2026-11-28

- 保留 v0.1 翻译、校验与 AST lowering，补充编译前后防线、源词法清单和原生行为对照。
- Module / Task、Class / Trait 与本地默认具有确定优先级及来源，冲突结果稳定。增加类型和契约引用与循环检查。
- 补充 L0–L4、抽象位置、共享写声明和可信授权、义务 ID、证据关联及验证器版本。
- 加上错误注入与独立行为指标，保留上轮的 21 项基线以及两函数差分。
- 继续读取 v0.1 JSON。翻译输出版本 `prototype-0.2`。Validator 输出的 `obligations` 是带 ID、状态和证据关系的记录，`effective_view.properties` 保留带 `value/source` 的查询接口。
