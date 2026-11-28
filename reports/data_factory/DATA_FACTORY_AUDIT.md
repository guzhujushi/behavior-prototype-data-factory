# Data Factory 准备阶段审查

已读取最新 Data Factory v0.1、v0.8.6、behavior-model-todo-v0.1、Core v0.2、Runtime v0.1、IR v0.1、Profile 工单，以及 v0.2 的源码和报告。本轮在现有目录新增 data_factory，语义内核 15 个文件与 v0.2 zip 逐字节比较一致。

全局 TODO 早期所写的“当前只做 M0/M1”由本轮用户明确授权扩展为 Data Factory 准备工作，M2/M3 运行时及晋升门槛继续保留。原始正式规格及 TODO 均保留原文。

| 组件 | 本轮实际实现 | 边界 |
| --- | --- | --- |
| 公共客户端 | httpx Chat Completions、多路由、Schema/function/JSON 回退、超时/429 重试、持久预算、脱敏约束、sample ID 缓存/重放 | 用本地 HTTP transport fixture 验收；供应商实际端点和条款待用户配置 |
| 发现 | 可变 query、官方 API 元数据函数、metadata fixture、固定位置 save 工具、pending 审核事件 | 未联网抓取真实项目；精筛源码、commit 固定和测试可复现证据需后续采集 |
| 逆向 | 原 AST/symtable、全跨度 inventory、受限函数抽取、适配真实 normalize/validate、隔离 patch 与 CAS 提交接口 | 默认不信任注解；slice 明示回退 full；新接口和义务修改需单独审核 |
| Primitive | 现有只读 L0/L1 和 provider 复用；独立版本 Candidate 保存、冲突和兼容检查 | 没有正式晋升，种子库不热改 |
| 教师一步 | Policy 接口、动作 Schema、固定可见字段、Mock 分支、事件 artifact、重放和调用预算 | 输出标 Mock，终局 UNKNOWN；真实 C1–C5、HTN 和独立证据导入待 M3 |
| 评分 | 机械特征、空分母、比较上下文、硬约束优先字典序、已执行结果偏好 | 没有成功概率和 rollout 提升结论 |
| 存储 | SQLite 事务、CAS、hash artifact、固定 review JSONL 可重建投影 | 单机文件系统；所有模型写入经固定工具或 staging；不提供分布式运行 |
| 导出 | 明确 schema、质量过滤、lineage/clone/family/trajectory 连通分组、JSONL/Parquet、manifest 和真实 datasets smoke | 仅交付 debug 数据；实际训练准入未连接，正式导出阻止并报告原因 |

## 选择与依赖

保留 behavior_proto 的 ast/symtable/标准库流水线和 unittest，复用既有差分 worker，未复制 Profile 或 Validator 规则。HTTP 使用已安装的 httpx 0.28.1（BSD-3-Clause），契约使用 jsonschema 4.26.0（MIT）。实际安装并测试 datasets 4.4.1（Apache 2.0）、pyarrow 22.0.0（Apache）。完整当前元数据及依赖关系见 dependencies.json。没有引入 OpenAI SDK，以 httpx 对标准 Chat Completions 做薄适配，便于本地 transport 测试及服务商回退。所有客户端接口假设均由本地 HTTP fixture 验证。

本轮安装 Dataset 可选依赖使用了包索引网络，教师 API、GitHub 仓库发现均为零真实网络请求。仓库未知源码不 import、不执行，动态执行只使用原有受控 fixture。

原始请求/公开响应、校验报告和源 artifact 按 hash 保留，凭据仅通过内存 header。通用秘密扫描用于拦截明显 token/password 模式，敏感数据检测仍需后续审核。审核函数的 reviewer 身份来自可信调用方，本原型未提供多用户认证系统。CLI 从源码根目录执行，Data Factory 的 prompts/schemas 是源码交付资产，现有内核的 wheel 打包方式保持原用途。

## 数据来源和训练准入

所有示例为仓库自建 fixture 或 Mock Policy。独立 Oracle 与静态结构标签分开保存；原始 final_acceptance 从未被改写。正式训练准入需要可信审核、来源/训练许可、冻结污染排除表以及独立证据接入。Scorer 不能用高分覆盖这些门槛。
