# A1 小规模验证（2026-12-06）

结论：真实免费 GitHub 发现与候选保存链路部分通过，A1 整体验收未通过，TODO 保持未勾选，不扩量。10 个项目全部取得固定版本资料；9 个新增候选保持 pending、重复保存均 duplicate；1 个已有仓库触发不可变内容冲突。独立复现与污染核验尚未完成，新增已审核来源为 0。

## 结论总表

| 检查 | 结果 |
|---|---|
| 固定 commit / 文件树 / README 与许可证抓取 | 10/10 |
| 新候选保存、审核 JSONL 回读 | 9/9 |
| 同内容再次保存去重 | 9/9 duplicate |
| 已有仓库冲突保护 | boltons 保存拒绝，旧记录保留 |
| 独立执行测试 / lineage 清除 | 0 / 0 |
| 新增正式来源 / Primitive / 合格任务 / 教师轨迹 / 导出 | 全部 0 |

## 执行证据与方法

基线 main `d3c0bdd`，未开分支、未改生产代码或配置。官方 API 连通性探测沙箱内失败，沙箱外成功 HTTP 200、额度剩余 4984。未打印凭证、环境变量或 gh stderr。

[run.json](a1-small-20261206T030657Z/run.json) 根对象 `query` 原文 `utilities language:Python stars:>=100 archived:false fork:false`，按 stars 降序取 10 个。这是实验检索条件，未改变生产默认配置。每仓用现有 `github_search` → `discover` → `save_project_candidate`，逐仓异常隔离并立即保存资料。内存配置副本显式设置 network_enabled=True、每仓 max_total_calls=5；configs/data_factory.json 与 configs/.env 均未改。仅免费官方 GitHub API，无模型/付费调用，无外部代码执行。

发现请求最多 1+10×5=51 次，另有 1 次连通性探测；run.json 的 api_call_budget=71 是宽松上限，并非实测调用次数。临时编排仅完成本次试验，未交付长期生产入口；原 screening CLI 3–5 仓库限制仍在。

每仓 NN-metadata.json 为抓取资料，NN-candidate.json 为 schema 校验后候选。README/许可证均视为不可信数据。全部证据 JSON 的 safe() 检查通过。第 10 项 run.json 中 blocked 为保存阶段失败，不能理解为未抓取；其 metadata/candidate 文件均存在。

## 逐项证据

- [tqdm/tqdm](a1-small-20261206T030657Z/01-candidate.json) 根对象 `repo.commit` 原文 `9cf5a12b1f955468a17f0ba3c59092b23e4258ac`，`repo.license` 原文 `UNKNOWN`；`purpose` 节选：'``tqdm`` derives from the Arabic word *taqaddum* (تقدّم) which can mean "progress," and is an abbreviation for "I love y'；`review_status` 原文 `pending`。
- [cookiecutter/cookiecutter](a1-small-20261206T030657Z/02-candidate.json) 根对象 `repo.commit` 原文 `c88fbe921c97c58b65f1883ba90a0ab53cc91b34`，`repo.license` 原文 `BSD-3-Clause`；`purpose` 节选：'Create projects swiftly from **cookiecutters** (project templates) with this command-line utility. Ideal for generating '；`review_status` 原文 `pending`。
- [waditu/tushare](a1-small-20261206T030657Z/03-candidate.json) 根对象 `repo.commit` 原文 `093856995af0811d3ebbe8c179b8febf4ae706f0`，`repo.license` 原文 `BSD-3-Clause`；`purpose` 节选：'Tushare Pro版已发布，请访问新的官网了解和查询数据接口！ [https://tushare.pro](https://tushare.pro)'；`review_status` 原文 `pending`。
- [Farama-Foundation/Gymnasium](a1-small-20261206T030657Z/04-candidate.json) 根对象 `repo.commit` 原文 `ee658619cf3731725469ac463dfeba1397ae8a94`，`repo.license` 原文 `MIT`；`purpose` 节选：'Gymnasium is an open source Python library for developing and comparing reinforcement learning algorithms by providing a'；`review_status` 原文 `pending`。
- [streamlink/streamlink](a1-small-20261206T030657Z/05-candidate.json) 根对象 `repo.commit` 原文 `c1226bdda3ba84767cad70b86126424bedb85721`，`repo.license` 原文 `BSD-2-Clause`；`purpose` 节选：'A Python library and command-line interface which pipes streams from various services into a video player.<br> Avoid res'；`review_status` 原文 `pending`。
- [meta-llama/llama-models](a1-small-20261206T030657Z/06-candidate.json) 根对象 `repo.commit` 原文 `0e0b8c519242d5833d8c11bffc1232b77ad7f301`，`repo.license` 原文 `UNKNOWN`；`purpose` 节选：'Llama is an accessible, open large language model (LLM) designed for developers, researchers, and businesses to build, e'；`review_status` 原文 `pending`。
- [donnemartin/gitsome](a1-small-20261206T030657Z/07-candidate.json) 根对象 `repo.commit` 原文 `d7c57abc7cb66e9c910a844f15d4536866da3310`，`repo.license` 原文 `UNKNOWN`；`purpose` 节选：'An <a href="https://github.com/works-with/category/desktop-tools">Official Integration</a> for GitHub and <a href="#for-'；`review_status` 原文 `pending`。
- [gorakhargosh/watchdog](a1-small-20261206T030657Z/08-candidate.json) 根对象 `repo.commit` 原文 `0867957e1b3883f19cd8f93df8b8fa7e5d4ebe30`，`repo.license` 原文 `Apache-2.0`；`purpose` 节选：'Python API and shell utilities to monitor file system events.'；`review_status` 原文 `pending`。
- [PyCQA/isort](a1-small-20261206T030657Z/09-candidate.json) 根对象 `repo.commit` 原文 `e45081c143d000978be92d086e47d770a876b994`，`repo.license` 原文 `MIT`；`purpose` 节选：'isort is a Python utility / library to sort imports alphabetically and automatically separate into sections and by type.'；`review_status` 原文 `pending`。
- [mahmoud/boltons](a1-small-20261206T030657Z/10-candidate.json) 根对象 `repo.commit` 原文 `d31d821d56c8f7756af9c30a864077f2e5855321`，`repo.license` 原文 `UNKNOWN`；`purpose` 节选：'**Boltons** is a set of over 230 BSD-licensed, pure-Python utilities in the same spirit as — and yet conspicuously missi'；`review_status` 原文 `pending`。

[audit.json](a1-small-20261206T030657Z/audit.json) 根对象给出许可已识别数量、usage_unknown 数量、冲突字段和 Store 回读数字。9 条新增候选逐条与 SQLite payload、审核 JSONL 比较一致且 pending；Store 当前 projects=11、review 事件=2，审核 JSONL=11 行。本轮未写审核事件，既有审核不计本轮成果。

所有候选 `quality.risks` 原文含 `reproducibility: UNKNOWN; tests not executed; README commands are untrusted`、`lineage: UNKNOWN; benchmark source inventories and clone groups incomplete; human review required`。测试文件清单与依赖/CI 路径在各 metadata 的 evidence 中；没有将文件存在当作真实测试可运行，没有读取保留集或独立 Oracle。污染未证实清除。

[discover_projects.py](../../data_factory/discover_projects.py) `github_search` 原文 `if tree.get("truncated")`，并从固定 commit 树取 blob SHA；`parse_license` 原文 `spdx != detected` 时返回 UNKNOWN。未知/多许可证不予自动放行。`discover` 原文 `"implicit_inputs": ["UNKNOWN"], "spec_level": 0`，候选任务仍是通用未审核建议，不能作为项目专属可执行任务。

[storage.py](../../data_factory/common/storage.py) `Store.save_project_candidate` 原文 `identity = digest(row["repo"]["url"].rstrip("/").lower())`；`Store.append` 原文 `conflicting immutable record ID`。boltons 旧记录与新候选 commit 相同，内容不同（字段见 audit.json）；这是内容冲突而非新 commit 覆盖，未重写旧记录。名称排除未命中不证明克隆族或来源污染已清除。

## 缺口与下一步

检索混入强化学习环境、模型仓库、金融接口，不能保证“小型后端工具”相关性；README 首段甚至会抽到词源说明。应收窄规模与用途筛选、复核许可证与项目专属任务。所有测试运行与 lineage 仍 UNKNOWN，须补隔离环境下的固定依赖、测试命令、独立执行证据及克隆族/污染审核。

A1 后续补可配置且保留历史的批次入口、统一预算、失败恢复和同仓内容冲突记录；当前编排没有变成产品能力。先补齐上述证据并重验，再扩到 50–100。A1 未闭环，不勾选、不进入 A2。

## 验证与测试改动清单

定向 `.venv-df/bin/python -B -m unittest discover -s tests -p test_screening.py -v`：9 项通过、0 跳过，0.465 秒。这是本地测试，不代替真实网络证据。另完成 9 条新增候选的 Store/审核 JSONL 回读与重复保存检查。

无代码/测试改动，无新增跳过，无断言放宽。未跑本轮全量双模、D1/D2 或冻结审计，不声称其重新通过。未改 BIR/BCS、coverage、Validator、认证、Primitive 准入/安装、教师配置或正式导出状态。

## 对 BIR/BCS 机制的改动

无。只新增本轮报告、抓取证据及候选审核清单；SQLite 候选已持久保存，本地数据库依仓库规则未跟踪。
