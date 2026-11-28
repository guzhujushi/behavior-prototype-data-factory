# 阻塞项与最小后续工单

1. M2 需要可注入的不可变 catalog snapshot、provider 证据核验和人工晋升。现有入库仅 Candidate，热修改种子文件会导致查询/链接不一致，继续禁止。
2. M3 需要真实 C1–C5、依赖感知 Slice、事实合并与 STALE、预算、失败责任及恢复、独立证据导入。DF-T17 仅验收 Mock adapter contract，真实 Runtime 验收未执行，后续仍需 Runtime 22 项反例与 D1–D5。
3. 公网仓库运行需要独立隔离 runner 验收。当前 Oracle 只接受仓库自带 choose/tally fixture。准备脚本不执行不可信仓库。
4. CoderEval/BaxBench/BackendForge 排除表和 lineage/clone 索引尚未核实。当前支持传入排除 lineage、别名、clone hash 及任务族连通分组，自动近似克隆发现待实施。许可、provider 训练条款及数据再发布待审核。正式训练导出关闭。
5. 真实 Provider 的 endpoint、model、能力、费用、条款和共享凭据管理未配置。默认离线。应先对获授权的单个 endpoint 做受控 smoke，再审核兼容性及 usage。当前锁/限额在同一 data root 内生效，不协调不同机器或不同目录。
6. 严格复杂 Schema 的服务商支持差异需要真实端点 smoke。普通错误和私密字段已在 fixture 检查；未实现 streaming、HTTP Retry-After 日期格式、动态服务商能力探测、断流流式恢复。
7. 语义 patch 在此准备路径仅允许已抽取函数的 body 更新，旧函数接口和义务保持约束。新函数、BCS 类型/契约补充和跨函数联动需要独立批准及完整接口规则。source_mapping 的 sha256 指向包含 source 的 canonical JSON artifact；接入公网源码后还需采集原文件原始字节 hash。
8. 依赖安全和完整供应链锁尚未形成带 wheel 哈希的离线锁文件，本轮提供直接依赖固定版本、已安装传递关系和真实安装日志。后续平台部署再生成平台锁。
9. 真实训练导出需要可信 evidence/admission service，避免直接相信模型写出的质量字段。当前仅 debug exporter 可产非零数据。completion loss mask 仅为准备字段，实际分词、截断、chat template 及学生 logprob 未执行。
10. 性能仅对 fixture 的 5 次 adapter validation 记录实际 wall time。CPU/RAM 峰值、队列、真实 API 吞吐、端到端成本和大数据检索均未测。暂不推断瓶颈或评分收益。

优先顺序为 M2 snapshot/晋升证据 → M3 Runner/证据/安全边界 → 冻结污染排除及许可 → 单 endpoint smoke → 10–20 单元独立审查试验。当前准备结果足以供这些工单复用，正式数据试产仍受上述门槛约束。
