# Data Factory 准备阶段 v0.1

在原 behavior-prototype v0.2.0 内新增 data_factory。Python 3.12，所有命令在源码根目录执行。核心 behavior_proto 保持原版实现。准备链路可离线运行，默认配置关闭网络。Dataset 示例为 Mock/fixture 调试数据。

## 环境和复测

```bash
python3.12 -m pip install -r configs/requirements-data-factory.txt
python3.12 -B -m unittest discover -s tests -v
python3.12 -B -O -m unittest discover -s tests -v
python3.12 -B -m tests.measure_validator
python3.12 -B -m data_factory.demo /tmp/df-demo-new --parquet
```

demo 目标目录必须尚不存在。每次运行保存实际来源、报告、原始 validator artifact、Mock 事件、JSONL、Parquet、manifest 及被阻止的正式导出。报告从实际事件和结果生成。候选失败保留，示例没有远程教师调用。可选 Dataset 依赖缺失时 DF-T21 明确 skip，完整验收需要安装上述依赖。

## 四个脚本

```bash
python3.12 -m data_factory.discover_projects --config configs/data_factory.json --input tests/df_fixtures/project.json --root /tmp/df-local --resume discovery-1
python3.12 -m data_factory.reverse_translate --config configs/data_factory.json --input examples/roundtrip.py --root /tmp/df-local --resume reverse-1 --context slice
python3.12 -m data_factory.primitive_ingest --config configs/data_factory.json --input tests/df_fixtures/primitive.json --root /tmp/df-local --resume primitive-1
python3.12 -m data_factory.reasoning_teacher --config configs/data_factory.json --input tests/df_fixtures/teacher.json --root /tmp/df-local --resume teacher-1 --limit 2
```

四个命令均支持 `--help / --config / --dry-run / --resume / --limit`，输出 JSON。dry-run 只读取配置和输入，数据目录不会创建。resume 的 job ID 与输入、配置、上下文及采样参数形成签名，已完成结果重放。失败 API 尝试消费预算且保留 raw 记录，重试仍受总调用上限限制。当前单记录输入每次处理一个项目/单元/提案，limit 约束 Mock 候选批次。Task 全量 BCS 是 full 的边界；`--context slice` 先用 `ast`/`symtable` 生成函数、类方法及嵌套区域 inventory，再按依赖闭包切分，切片记录包含目标、依赖符号、定义/引用范围、文件与源码哈希。方法、嵌套函数、装饰器等未支持单元标为 L0-only/unsupported；模块级副作用、star import 或无任何受支持顶层函数组件时明确回退 full，并在 `slicing`/`context_note` 中记录原因。

## Primitive 检索

`data_factory.retriever` 提供纯标准库 BM25，读取现有只读 L0 catalog，按 ID、描述、标签、签名及契约字段排序候选。它用于取代 D1 式绑定中手写种子列表的候选生成步骤，返回原有 L0 字段并附带 `score`、`matched_terms` 和 `retriever`：

```python
from data_factory.retriever import retrieve

candidates = retrieve(
    "Sum exact integer order amounts and clamp a negative total to zero.",
    limit=5,
)
```

排序分数相同时按 Primitive ID 稳定排序；可注入 catalog 夹具且不会修改输入。`make_retriever("bm25")` 返回同一实现，`make_retriever("vector")` 为后续向量检索保留接口，当前明确抛出 `NotImplementedError`。

发现入口读取固定 metadata fixture；`discover_projects.github_search` 提供官方 GitHub API 元数据适配，必须显式设置 network_enabled。搜索结果尚未获取 commit、README 或测试时保留 UNKNOWN，首轮精筛和版本固定仍由审核者补齐。所有公网仓库只进入静态输入。

## 多 Provider 请求

配置中 bulk、reasoning、precision 分别从环境变量读取 base URL、key、model。变量名见 `configs/.env.example`。配置不含实际密钥，普通 JSON 文件无需额外配置库。

`Client.request(route, task, visible, sample_id=..., seed=...)` 是公共入口。先尝试 JSON Schema，再 function calling，最后 JSON object，所有结果都进行本地完整 Schema 验证。凭据只进入 HTTPS header，响应公开 content 单独存储。私有 reasoning 字段不会进入存储。客户端使用 httpx、有限重试、共享 SQLite 预算、endpoint/credential 环境名锁、可配置调用间隔，以及版本和采样 ID 感知缓存。付费 provider 必须配置显式启用、总金额和每次调用的保守金额预留。该预留用于安全上界，实际账单仍由供应商 usage/账务核对。

四脚本的 `--live` 仅在明确调用时启用指定路由，input 此时为仅模型可见的 JSON 数据，输出为待审核 proposal。真实网络必须由使用者提供正确端点、条款和密钥后再运行。当前交付验收均使用本地 httpx fixture。没有实际 provider 端点的兼容保证；服务商不接受复杂 Schema 时在相同本地约束下有限回退。

教师的 `--live` 输入使用 [reasoning_slice.schema.json](schemas/reasoning_slice.schema.json)。文件直接提供 `target`、`description`、`obligations`、`unknowns`、`permissions`、`catalog` 和调用方取得的当前 `base_revision`。参考 [可见片示例](tests/df_fixtures/teacher-visible.json)。包含 `reference` 或 `hidden_tests` 的输入会在创建数据目录及发请求之前报错。带 `task` 和 `actions` 的离线 fixture 用于 replay。教师 `Policy.propose` 同样要求调用方传入 `base_revision`。

教师分解须列出具体、唯一且异于当前目标的子任务。原子任务请选择适用的其他动作。live 任务签名纳入当前提示词和输出 Schema，以便同一 job ID 在版本变化后重新采样。

工单 B 的三题复测使用 `python -B -m data_factory.teacher_trials` 查看旧报告。要重新调用教师，使用 `--live --root NEW_STORE --run-id RUN_ID` 和已配置的免费路由。命令最多发三次请求，使用原 Mock Workspace 门槛，缺少端点配置时返回 `BLOCKED`。报告记录响应来源、模型、请求摘要和门槛结果。详见 [连续开发验收](reports/data_factory/CONTINUOUS_DEVELOPMENT_ACCEPTANCE.md)。

工单 B 默认使用 `json_schema`。教师路由配置为 `auto` 时仍按 JSON Schema、function、JSON object 的顺序尝试；最后一种会把完整 Schema 加入 system prompt，且本地结构校验不变。旧版无 Schema 的 JSON 教师缓存不会复用，需使用新的 sample ID。D2 staging 保留实际发送的回退提示词。

## Guarded merge 和原子保存

`Store.save_project_candidate({"record": candidate})` 绑定 review/projects.jsonl，路径不作为工具参数。SQLite 为权威 append-only 记录，JSONL 为可重建投影。相同项目重复返回 duplicate，冲突 ID 失败。审核用 `Store.review(record_id, decision, reviewer=...)` 追加事件，调用方负责绑定认证过的审核身份；模型侧无审核工具。

`ValidatorAdapter.apply_patch(base, proposal, authorized_ids)` 检查前置 revision、目标白名单、源跨度及全部现有接口/契约/资源义务，构造隔离候选并真实调用 v0.2 validator，保存 staging 或 local_validated 标签。跨源语义保真需另关联独立 oracle。正式提交需可信调用方检查 gate 后使用 `Store.commit(name, expected_revision, bundle)`，CAS 原子切换 immutable artifact 指针。拒绝的候选不会覆盖基线。

入库使用独立 Candidate 表，读取只读种子 snapshot；模型不能设置 Verified。M2 的正式晋升入口尚未连接。

## Dataset 示例与读回

```bash
python3.12 -m data_factory.dataset_export examples/data-factory-demo/records.jsonl /tmp/df-export-new --debug --parquet --versions examples/data-factory-demo/versions.json
python3.12 -m data_factory.smoke_dataset examples/data-factory-demo/datasets-debug
```

标准字段为 sample_id、task_type、trajectory_id、step、prompt、completion、metadata_json。completion-only loss mask 在 metadata 中作为分词前约定，实际 tokenizer mask 未执行。metadata 保留版本、质量及 null 学生 logprob。相同仓库别名、fork lineage、clone hash、任务族、任务和完整轨迹做连通分组后切分。正式导出的 D2 路径见 [D2 试运行和审核流程](examples/d2/README.md)，未准入的数据继续返回各自的过滤原因。

[真实测试报告](reports/data_factory/TEST_REPORT.md) · [审查与依赖](reports/data_factory/DATA_FACTORY_AUDIT.md) · [Scorer 报告](reports/data_factory/SCORER_REPORT.md) · [阻塞项](reports/data_factory/BLOCKERS.md)
