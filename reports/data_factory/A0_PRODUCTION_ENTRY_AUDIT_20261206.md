# A0 生产入口审计（2026-12-06）

结论：项目发现已有独立免费 GitHub 小规模验收入口和历史真实证据，但普通 CLI 未接入该适配器；live proposal 不经过正式候选保存。Primitive 已有单候选入库与证据晋升机制，未证实真实批量候选生产完成验收。本审计完成不表示 A1/A2 生产验收完成。

## 结论总表

| 范围 | 实现 / 验收层级 | 当前结论 |
|---|---|---|
| GitHub 适配器 | 已实现；历史真实 3 仓库检查 | 固定 commit/tree/blob、测试文件清单、许可证保守识别；不证明项目测试可运行 |
| 独立 screening_run | 已接线；历史 2 保存、1 排除 | 仅 3–5 个显式仓库，不是 10–20 个自动批量发现入口 |
| 普通 discover CLI | fixture 实测证据 | 读取调用者 metadata，不调 github_search |
| live discover / ingest | proposal-only | artifact/raw 持久化不等于 projects/primitives 候选保存 |
| Primitive ingest / promote | 本地 fixture 覆盖 | Candidate→Verified→Reusable；不等于正式 Admission/Installation |
| 当前正式 Store | 只读实测 | projects=2，review=2；primitives/primitive_promotions=0；审核记录不是用户原话确认 |
| 批量生产 | 未证实验收 | 无跨项目发现、提取、认证、安装的一体批量闭环证据 |

## 逐项证据

1. [discover_projects.py](../../data_factory/discover_projects.py) `github_search` 原文：`Official public GitHub API only`、`if tree.get("truncated")`、`"exact commit required"`（后者在 `parse_repository`）。先解析默认分支 SHA，再读取固定树与 blob；发现函数只返回 metadata 列表，不保存候选。默认搜索 `per_page: 5`，未实现分页收齐；显式 repositories 可循环，预算按每次 API 请求累加。
2. [screening_run.py](../../data_factory/screening_run.py) `main` 原文：`acceptance requires 3-5 repositories`、`metadata = github_search(...)`、`results = [save_project_candidate(row) for row in records]`。这是已接线的独立入口；报告目标固定为 df2-screening，重跑会覆盖旧证据，后续 A1 应另建保留历史的执行入口或输出参数。
3. [df2-screening/run.json](df2-screening/run.json) 根对象原文：`"candidate_count": 3`、`"status": "complete"`，saves 为 saved/saved/excluded，日期 2026-11-28。[audit.json](df2-screening/audit.json) 原文：`"external_tests_executed":false`、`"review_rows":2`。这是历史真实网络小规模证据，本轮未重跑网络，不能外推当前网络可用或 A1 已完成。[README.md](df2-screening/README.md) Acceptance status 原文：`Three real repositories successfully inspected using **authenticated gh api**`。
4. [cli.py](../../data_factory/cli.py) `_run` 原文：`"mode": "metadata-fixture"`、`record = discover(data, ...)`、`store.save_project_candidate({"record": record})`。普通入口没有 github_search 调用；[cli-discovery.json](cli-discovery.json) `output.mode` 原文 `metadata-fixture` 是 CLI 历史证据。
5. 同文件 `_run` live 分支原文：`store.artifact(result)`、`"mode": "live-proposal-only"`、`requires local validation/review before merge`。此分支未调用候选保存或 ingest；末尾仅 append raw。`--limit` 限制为 1..20，但不是多候选循环，不能称批量生产。
6. [storage.py](../../data_factory/common/storage.py) `Store.save_project_candidate` 原文：`identity = digest(row["repo"]["url"].rstrip("/").lower())`；同仓库不同内容冲突会被 `Store.append` 的 `conflicting immutable record ID` 拒绝，不是版本增量库。`publish_projects` 从 projects 重新生成 review JSONL；`review` 另写审核事件，不改变候选 pending 字段。正式库 SQL 只读查询：projects=2，review=2（approved 事件各一条）；无 Primitive 记录。审核事件存在不证明审核证据完整，亦不复述为用户确认。
7. [primitive_ingest.py](../../data_factory/primitive_ingest.py) `ingest` 原文：`Validate and stage exactly one Candidate`、`candidate registry requires M2`、`store.append("primitives", candidate_id, result)`；污染命中走 `_quarantine`，新 provider 无可信证据时 UNKNOWN。`promote` 原文：`promotion requires TrustedProgram or HumanReviewer; model input cannot promote`（位于 `_authority_record`），`cannot promote Primitive from ...`；`_verified_evidence_problem` 要独立 PASS、许可及当前污染表证据；`_reuse_evidence_problem` 另要独立 reuse PASS。没有从这里授予安装或修改 catalog 的调用。
8. [configs/data_factory.json](../../configs/data_factory.json) 根配置原文：`"network_enabled": false`、`"paid_provider_enabled": false`、`"max_paid_budget": 0`、`"max_total_calls": 20`；project_discovery/primitive_normalization 指向 bulk。GitHub transport [github.py](../../data_factory/common/github.py) `GitHubAPI.get` 原文：`['gh', 'api', ...]`，不需要模型凭证；模型 proposal 另依赖 Client 配置。当前凭证可用性未证实，未读取密钥。

## 验证范围与执行偏差

本轮基线 main 2fb3612。静态追踪全部上述分支、对照历史 JSON、使用 SQLite URI mode=ro + PRAGMA query_only 查询正式库，没有调用 Store 构造器读取正式库。没有代码/配置修改、真实网络请求或模型调用。

本轮执行 `.venv-df/bin/python -B -m unittest discover -s tests -p test_screening.py -v`：9 项全部通过（0.410 秒）。[test_screening.py](../../tests/test_screening.py) `test_network_budget_and_pinning` 原文 `httpx.MockTransport(transport)`，`test_authenticated_cli_and_search_spacing` mock 了 subprocess；不代表真实网络验收。`test_exclusion_and_fixed_save` 原文 `with tempfile.TemporaryDirectory() as root`、`store = Store(root)`，确实写了测试临时 Store，违反本轮“不写 Store”的字面边界；正式 data Store 未写入，发现后停止一切会写 Store 的测试，后续两项只做静态/只读审计。没有将该测试当作生产验收。测试源码、跳过项、断言均未修改。纯文档审计未跑全量双模或 D1/D2，不宣称新一轮冻结审计通过。

## 缺口清单与下一步

- A1 使用已存在 GitHub 适配器，补可配置、保留历史的 10–20 项批次入口、逐项失败恢复及当前真实环境验收；不要重复开发发现器。
- 将普通 CLI 与 GitHub 路径的职责显式区分；live proposal 若要入库，增加本地校验与候选保存接线，保持人工审核边界。
- A2 先做受支持纯函数单批提取/契约/独立测试验收；分别统计 Candidate、Verified、Reusable、Admission、Installation，不把兼容 PASS 或 fixture 晋升当正式准入。
- 补项目可复现运行、来源/克隆族与污染审核证据；pending 候选不得直接变训练来源。

本审计未改 BIR/BCS、coverage、认证、准入或正式导出状态。
