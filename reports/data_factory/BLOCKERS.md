# 阻塞项与最小后续工单

1. M2 已具备可信 Candidate -> Verified -> Reusable 晋升、不可变审计历史和只读 catalog snapshot 校验；仍缺真实 provider 证据核验、可注入版本化 registry 和外部证据导入。不得热修改种子文件。
2. M3 通用 Runner、依赖感知切片、事实/证据 STALE、预算、重放和准入合同已落地；仍缺真实 C1–C5 业务 Runtime、真实工具观察、失败责任恢复及独立业务测试。DF-T17 与本次演练只证明 Mock/fixture contract，真实 Runtime 验收未执行。
3. 公网仓库运行需要独立隔离 runner 验收。当前 Oracle 只接受仓库自带 choose/tally fixture。准备脚本不执行不可信仓库。
4. 冻结排除表现已结构化解析项目名与固定 commit，并在 Primitive 入库和 M3 准入中强制检查；已按传入 lineage、仓库别名、clone hash 和任务族建立连通索引。仍缺自动近似克隆发现、排除表版本升级流程、许可与 provider 训练条款审核及数据再发布授权。正式训练导出仍默认关闭。
5. 真实 Provider 的 endpoint、model、能力、费用、条款和共享凭据管理未配置。默认离线。应先对获授权的单个 endpoint 做受控 smoke，再审核兼容性及 usage。当前锁/限额在同一 data root 内生效，不协调不同机器或不同目录。
6. 严格复杂 Schema 的服务商支持差异需要真实端点 smoke。普通错误和私密字段已在 fixture 检查；未实现 streaming、HTTP Retry-After 日期格式、动态服务商能力探测、断流流式恢复。
7. 语义 patch 在此准备路径仅允许已抽取函数的 body 更新，旧函数接口和义务保持约束。新函数、BCS 类型/契约补充和跨函数联动需要独立批准及完整接口规则。source_mapping 的 sha256 指向包含 source 的 canonical JSON artifact；接入公网源码后还需采集原文件原始字节 hash。
8. 依赖安全和完整供应链锁尚未形成带 wheel 哈希的离线锁文件，本轮提供直接依赖固定版本、已安装传递关系和真实安装日志。后续平台部署再生成平台锁。
9. M3 已有可信 operator review + replay admission，不再直接相信模型写出的质量字段；未准入记录仍为 0 行，正式导出默认关闭。真实批量试产仍需外部 evidence service、真实教师轨迹和许可/污染验收。completion loss mask 仅为准备字段，实际分词、截断、chat template 及学生 logprob 未执行。
10. 性能仅对 fixture 的 5 次 adapter validation 记录实际 wall time。CPU/RAM 峰值、队列、真实 API 吞吐、端到端成本和大数据检索均未测。暂不推断瓶颈或评分收益。

优先顺序为真实 provider/registry 证据 → 真实 M3 Runtime 与安全边界 → 污染表升级、克隆发现及许可 → 单 endpoint smoke → 10–20 单元独立审查试验。当前准备结果足以供这些工单复用，正式数据试产仍受上述门槛约束。
