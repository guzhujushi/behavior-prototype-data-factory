# 四脚本相关决议

> 真源：`DATA_FACTORY_README.md`（四个脚本、Primitive 检索、ingest 门禁）、
> `reports/data_factory/A1A2_DUAL_TRACK_ADJUSTMENT_20261206.md`（双路调整）、
> `docs/codex-prompts-*.md`（2026-11-29 教师/harness 机制取证与修复）、
> `reports/data_factory/C2_TEACHER_ENTRY_AUDIT_20261206.md`（教师入口审计）。
> 四脚本之外：`dataset_export`（导出）、`data_factory/retriever.py`（BM25 检索）另列。

## 四个脚本

| 脚本 | 职责 | 入口 |
|---|---|---|
| `discover_projects` | 发现：GitHub 搜索 + 候选保存 | `python3.12 -m data_factory.discover_projects` |
| `reverse_translate` | 逆向转译：Python → BIR/BCS 切片 | `python3.12 -m data_factory.reverse_translate` |
| `primitive_ingest` | 入库：Primitive 候选标准化入库 | `python3.12 -m data_factory.primitive_ingest` |
| `reasoning_teacher` | 教师：推理轨迹试生产 | `python3.12 -m data_factory.reasoning_teacher` |

共同约定：均支持 `--help / --config / --dry-run / --resume / --limit`，输出 JSON。
dry-run 只读取配置和输入，数据目录不会创建。resume 的 job ID 与输入、配置、
上下文及采样参数形成签名，已完成结果重放。失败 API 尝试消费预算且保留 raw 记录，
重试仍受总调用上限限制。当前单记录输入每次处理一个项目/单元/提案，
limit 约束 Mock 候选批次。

## discover_projects（发现）

- `discover_projects.github_search` 提供官方 GitHub API 元数据适配，
  必须显式设置 network_enabled。
- 搜索结果尚未获取 commit、README 或测试时保留 UNKNOWN；
  首轮精筛和版本固定仍由审核者补齐。
- 所有公网仓库只进入静态输入。
- A1 首轮查询：`utilities language:Python stars:>=100`，按 stars 取前 10；
  检索混入与“小型后端工具”无关的结果时，按双路规则收窄筛选（见下）。

## reverse_translate（逆向转译）

- `--context slice` 先用 `ast`/`symtable` 生成函数、类方法及嵌套区域 inventory，
  再按依赖闭包切分；切片记录包含目标、依赖符号、定义/引用范围、文件与源码哈希。
- 方法、嵌套函数、装饰器等未支持单元标为 L0-only/unsupported；
  模块级副作用、star import 或无任何受支持顶层函数组件时明确回退 full，
  并在 `slicing`/`context_note` 中记录原因。
- Task 全量 BCS 是 full 的边界。
- 逆向转译器尚未自动输出 Primitive 建议的缺口保留、单独排期，
  不得假装该功能已实现。

## primitive_ingest（入库）

- `primitive_ingest.ingest()` 在保存前强制读取冻结的
  `reports/data_factory/EXCLUSION_v0.1.md`；项目名或固定 commit 等结构化来源
  命中时只写 quarantine，不写 Primitive。
- 入库使用独立 Candidate 表，读取只读种子 snapshot；模型提交始终只能是 Candidate。
- 只有可信程序或人工审核者能调用 `promote()`，且必须沿
  `Candidate -> Verified -> Reusable` 逐级晋升（晋升条件见 `primitive-decisions.md`）。
- Store 记录不可变；`save_project_candidate` 见 risk 以 `"screening: excluded"`
  开头即整条排除（软拒绝禁用此前缀）。

## reasoning_teacher（教师）

- `--live` 输入使用 `schemas/reasoning_slice.schema.json`；文件直接提供 `target`、
  `description`、`obligations`、`unknowns`、`permissions`、`catalog` 和调用方取得的
  当前 `base_revision`。包含 `reference` 或 `hidden_tests` 的输入会在创建数据目录
  及发请求之前报错。
- `Policy.propose` 同样要求调用方传入 `base_revision`。
- 原单步 Policy、live-proposal-only 和 Mock replay 不得冒充完整业务轨迹；
  正式多步试生产使用当前经过验证的多步 Runtime 路径。
- C2a 批量入口接线及验收在 C3 前完成：复用 ExplorationClient / TeacherHarness /
  AssemblyPolicy / SearchRunner / Workspace / PureExecution；补显式免费教师配置、
  统一批次预算、恢复、失败隔离和持久证据汇总；先 fixture 后真实 10 题各一次验收，
  保留独立 Oracle 隔离、正式导出关闭。不重新开发教师系统。

## dataset_export（导出，不属于四脚本）

- 只读任务记录自身 quality；review 通道与 `projects.jsonl` 无程序消费方。
- 正式导出保持关闭，直至独立的数据准入和真实生产验收完成；
  不以轨迹数量替代质量验收。

## 双路调整对脚本的影响（2026-12-06）

- A2 增加候选挖掘阶段：按 blob SHA 取源文件 → `analyze_slices` 函数级候选 →
  评价依赖、效果、输入输出、通用性、复用价值与独立验证成本 →
  生成 `primitive_proposal`（`source_refs` 原样带原始来源）→ 走现有 `ingest()` 暂存。
  首期只做模块与独立函数，代码块级行为抽象是后续扩展，不阻塞 A1 与首轮 A2 验收。
- 独立执行按项目 / 模块 / 函数 / 区域四级分别记证据；项目测试通过不自动证明
  抽取后的 Primitive 正确。
- A2 首批实现与证据见 [候选生产验收](../reports/data_factory/A2_CANDIDATE_PRODUCTION_ACCEPTANCE_20261206.md)：
  `primitive_mining.SourceReader` 固定树/blob 与共用请求预算，`inventory()` 复用函数切片，
  逐候选显式评估契约后由 `stage()` 绑定原始来源并调用既有 `ingest()`；
  12 个真实候选仅暂存，72 个有限独立行为案例不构成 Verified/Reusable 或正式安装。
  A1 来源门禁仍 HOLD；逆向转译器自动建议、通用自动契约生成仍未实现。
- 挖掘原语：`reverse_translate.analyze_slices`（函数级）。

## 教师 harness 机制（2026-11-29 取证与修复）

- **预算会计**：模型尝试预留、HTTP 预留、真实请求、工具调用、实际 Token 及未知消耗
  五类分开记、分开算，不要跨层重复汇总；一次探索调用只记一次。
  正常完成后按可靠实际 usage 结算（预留多退少补）；中断或未知消耗保留保守预留。
  统一四种耗尽路径的记录：教师 DEFER、Harness 预算终止、配置阻塞、基础设施错误，
  不要把 harness 代交的 DEFER 记成教师生成的。
- **EXPLORE/COMMIT 模式**：根据 Workspace 状态和共享剩余预算，动态预留正式提交、
  验证、关闭及必要恢复资源；进入 COMMIT 后 harness 只接受正式动作，Schema 仅允许
  正式 WorkspaceAction，保留合法 BIR IMPLEMENT 路径；**不替教师选择未经验证的最佳候选**。
- **先 BIND 再 IMPLEMENT**：harness 组装动作时，对 plan 里的每个 Primitive 先发 BIND
  （按 binding_contracts 校验类型），BIND 通过后再发 IMPLEMENT。
- **响应 schema 摩擦**：模型把 tool_call 包一层、直接返回裸 `bir_body` 等格式问题
  要修提示词示例 / 响应 schema / harness 提交路径，不要只报格式错；
  错误反馈要确认真的进了模型下一轮的 Context。
- **免费优先**：Qwen/DeepSeek Chat 优先；仅将确认具备执行条件的模型失败
  交给付费 DeepSeek Flash 修复。付费须显式授权、独立预算、模型路由，
  不绕过现有费用控制；未授权时仅准备待修复队列。
- **失败四类区分**：协议错误、业务错误、配置阻塞、基础设施错误；保存失败前状态、
  原始动作、Validator 反馈、修复动作和独立验证结果。
  **不将配置阻塞或未验证候选标为负训练样本。**

## `--live` 与网络

- 四脚本的 `--live` 仅在明确调用时启用指定路由，input 此时为仅模型可见的 JSON 数据，
  输出为待审核 proposal。真实网络必须由使用者提供正确端点、条款和密钥后再运行。
- 当前交付验收均使用本地 httpx fixture；没有实际 provider 端点的兼容保证；
  服务商不接受复杂 Schema 时在相同本地约束下有限回退。
- `configs/data_factory.json` 里 network_enabled=false、paid_provider_enabled=false、
  max_paid_budget=0——改这些须用户拍板。

## 提示词文件（工作方式）

- 不再写提示词文件、不开分支；Codex 直接按仓库根 `TODO.md` 做
  （`AGENTS.md` 是规则真源，Codex 启动自动读），在 main 上自测自修到做对。
- 旧提示词文件 `docs/codex-prompts-*.md`（2026-11-29）已于 2026-12-11 按用户决定清理：关键信息已并入 `protocol-bir-bcs.md`（教师提示词规则）与本文件（教师 harness 机制），文件已删除，不再新增。根目录 `prompts/`（现行提示词）保留。现行提示词：`prompts/workspace_action_v012.md`、
  `prompts/teacher_exploration_v012.md`。
