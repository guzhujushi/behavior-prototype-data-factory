# TODO — Data Factory 未完成事项

> 唯一的工作队列：一次只做一件，做完一项划掉一项（打勾 + 日期 + 提交号）。
> 待用户决定的项不擅自开工。MEMORY.md 只记 durable 的事实和决定，不重复列任务。
> 本文件只管 Data Factory（本仓库）的事；个人事项（团日、王迪、RustDesk 等）在主聊天里跟踪。

状态（2026-12-06）：main = `ad7fe3f`，全量双模 460 项（459 过 + DF_T21 跳过），
三试点 coverage 仍 0/7、0/56、0/16，chain 仍 `admitted=false`。

## 下一步（P4.2 路径，按顺序，一次一件）

- [ ] **协议变更提案**——按审计 §7 大纲写：BCS/Profile 字段 vs 独立状态账本、
  语义最小集合、输入域（宽域 vs 一层 list）、证据门槛。顺序：提案 → 审批 → 验证，
  再谈正式安装与 M7。状态：待用户点头。
  依据：`reports/data_factory/P42_CAPABILITY_AUDIT_20261205.md` §7；
  `reports/data_factory/CHATGPT_P42_BLOCKERS_AND_DECISIONS_20261205.md`（6 个问题已给 ChatGPT，待答复）。
- [ ] **M1/M2 工程**——记录分离（卷宗 / 准入决定 / 安装记录三分开）、
  `check_completeness` 重构（Complete(D) ⇏ Admitted(D)）、`certify()` 分派扩展
  （第三策略 Stateful）。审计确认不被协议缺口阻塞，可与协议提案并行。状态：待用户点头。
- [ ] **W5**——三项聚合（EFFECT.BOUNDARY、FUNCTION.LOCAL、EVIDENCE.INDEPENDENT）的
  聚合 + 独立 Oracle；coverage 0/7 要动之前必须做。状态：待排期。

## 待用户决定

- [ ] **P4.2 提案整体是否批准**——目前只定了 §7 七项决策；提案本身不批准任何 Primitive。
- [ ] **协议变更提案的形式与范围**——等 ChatGPT 对 6 个问题的答复回来后一起定。
- [ ] **mapping-first 还是 voluptuous 重翻先行**（2026-11-28 提出，未答复）。
- [ ] **DeepSeek V4.1 Flash 探针**——走一次学校 deepseek-chat 调用，还是并进 ChatGPT 咨询。
- [ ] **天逸 `~/SSLM/.cleanup-backup-20261203/`（58M）是否删除**——须单独明确决定。
- [ ] **进回收站的 37 个文件中、16 个在天逸的未跟踪副本是否提交入仓**。

## 可并行 / 工程缺口

- [ ] **P1 缺真实自定义 `__iter__`/回调源 fixture**（测试缺口）。
- [ ] **晋升标准草稿定稿**——`semantic-kernel-promotion-criteria-20261202.md`
  按用户决定 8/9 修订（本地文件，尚未同步天逸）。
- [ ] **P4.2 折入 v0.8.6 草稿**——目前 v0.8.6 未含 P4.2；审计结论（无法支持 + 两处修正）也要折入。

## 暂缓 / 远期

- [ ] **50 任务计划**——现状 8 行，还差约 42 个（等语义路径工作之后）。
- [ ] **voluptuous-schema.yaml 重翻**（截断，需拆成两个 bundle）。
- [ ] **完整 D 消融重跑**（已延期）。
- [ ] **拯救者 Qwen 4B 基线**（等规模化决策临近时）。

## 已完成（最近，备查）

- [x] G2 机制 B（d825518）、G2 重审（9de215e）、W3（a3878a8，7→6→4→3 走完）、G3 通过
- [x] 协议能力审查（093dac5，结论：无法支持；M7 BLOCKED）
- [x] 分支清理（2026-12-05：本地 37→2，远端 14→1；P3 fixture 55fa4fd、G1 6ae9245 已合）
- [x] 18 份进度文档上 main（ad7fe3f）；提示词与未跟踪临时文件已从仓库删除
