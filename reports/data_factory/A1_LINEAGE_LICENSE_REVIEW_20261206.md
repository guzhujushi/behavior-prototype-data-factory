# A1 lineage 映射与许可证范围审查（2026-12-06）

结论：本轮完成了新增 TODO 所要求的有界来源映射、克隆指纹比对及四项特殊许可证审查，**不等于 A1 通过**。4 个冻结标杆项目已核实仓库、commit 对象及根树；10 个候选作固定文件/函数指纹比对，未发现所覆盖范围内的命中。仍有 BackendForge 56 个应用的权威上游映射、CoderEval 53 个来源仓库的上游 commit 等缺口，两路都 HOLD。

许可证结论有所推进：tqdm 的复合许可不能改判 MIT-only；gitsome 自有目标文件有明确 Apache-2.0 声明；boltons 根许可是带具体措辞差异的三条件 BSD 风格文本；**当前拟审的 Llama 3 源码范围有“不得用于改进其他大语言模型”的明确限制，不能经纯函数抽象绕过**。原机器 UNKNOWN 均未修改。目标区域的必要依赖与独立执行仍保留为后续事项，本轮不作抽取、ingest、认证或导出。

## 结论总表

| 项目 | 实测结果 | 判定边界 |
|---|---|---|
| 4 个冻结标杆来源 | 4 个仓库/commit 对象核实；显式根树重取后条目一致 | 冻结表不改，来源别名另做审计 |
| 精确文件克隆 | 10 候选的 1,538 个 ≥200 字节 Python Git blob 对比 4 标杆的 143 个 blob，命中 0 | 只说明精确文件内容未命中指定版本 |
| 结构函数克隆 | 候选 15,791 个函数节点对比 5 份公开输入的 2,017 个函数节点，命中 0 | 基准输入未去重；不是 2,017 个独立任务或完整语义克隆排除 |
| 候选版本校验 | 实际解析的 1,659 个 Python 文件全部与原 commit 的 Git blob 一致 | 归档 export-ignore、大小/解析限制如实披露 |
| 数据行解析覆盖 | CoderEval Python 230/230；HumanEval 164/164；MBPP 974/974；HumanEval+ 164/164；MBPP+ 378/378 | 只访问公开源码/身份字段，不使用测试、Oracle 字段作比对 |
| 未覆盖 | 候选 5 个 Python 文件解析失败、1 个 202,209 字节文件超 AST 上限 | 不把遗漏当 PASS；路径见逐项产物 |
| 权威来源映射缺口 | BackendForge 56 项上游仓库/commit 未证实；CoderEval 53 项上游 commit 未证实 | 数据集或 release commit 不冒充上游应用 commit |
| 本轮许可范围 | 4 项均形成明确审查记录；Llama 3 当前范围为阻断 | 许可身份识别不等于正式来源批准 |
| 原新增 9 条分路结果 | Task：4 待审、5 拒绝；Primitive：8 待审、1 当前范围拒绝；批准均 0 | 5 项任务拒绝含 4 个原用途软拒绝及 1 个 Llama 3 当前范围硬阻断；不整仓抛弃其他潜在范围 |
| boltons | 额外审查既有项目许可，两路 pending | 不计新候选；不重存冲突记录、不修改旧项目 payload |
| Store | projects 11→11，review 34→54；原有项目哈希全部一致 | 追加 20 条分路事件，新增 approved=0；正式产出增量均 0 |

## 1. 输入与来源/commit 映射

基线 main `57f7214`，只执行其 A1“补 lineage 映射 + 许可证适用范围审查”。先读 [冻结排除表](EXCLUSION_v0.1.md)、本轮 TODO 及前轮分路结果；没有改生产代码、冻结协议或排除表。全部候选仍使用首轮固定 commit，未以当前 HEAD 代换。

主要证据入口：

- [source-commit-mapping-ledger.json](a1-lineage-license-20261206/source-commit-mapping-ledger.json) 根对象 `rows`：逐项区分 source_commit、snapshot_commit、release/hosting revision 和未证实字段；`source_commit_null_means` 原文 `Not proven; never replaced by current upstream HEAD or a benchmark snapshot SHA`。
- [candidate-index.json](a1-lineage-license-20261206/candidate-index.json) 与各 NN-tree.json：10 个候选的仓库、固定 commit 和全量树；[归档身份](a1-lineage-license-20261206/candidate-archive-identities.json) 固定下载 URL 与归档 SHA256。
- [原始 API 请求记录](a1-lineage-license-20261206/api-requests.json)：首段抓取 58 次、上限 110，含受控失败；补充元数据、tag/commit 核对的输入/HTTP/对象关系分别保存在对应 JSON。全部免费官方 GitHub/API 及公开下载，无模型或付费调用；未读取/修改 configs/.env，未输出 gh stderr 或凭证。

### 1.1 四个冻结标杆项目

| 冻结名称 | 核实仓库 | 冻结 commit |
|---|---|---|
| cosmic-python | cosmicpython/code | 17215904806967ee80a71ce0c6f771932382ed0f |
| click | pallets/click | 08b803cf32ceb2ae6a772c62d5da42757a897d44 |
| requests | psf/requests | 3c7baaa05ab4aa49cc819ce3a819d260de19c157 |
| voluptuous | alecthomas/voluptuous | 92c6bafbfe1dbad2ad0f95a104e2c680bc440252 |

cosmic-python 不能直接猜成 cosmic-python/code。本轮首次错误地址返回失败，记录保留；[官方书籍第 4 章](https://github.com/cosmicpython/book/blob/master/chapter_04_service_layer.asciidoc) 的 chapter code tip 原文 `git clone https://github.com/cosmicpython/code.git` 给出真实身份，随后按冻结 SHA 恢复。

[frozen-commit-object-verification.json](a1-lineage-license-20261206/frozen-commit-object-verification.json) 的 `actual_commit` 核实四个 SHA 确为 commit。复核时发现，以 commit 参数取得的原树响应 sha 字段与 commit 对象中的根 tree SHA 不同，不能拿两者直接作相等断言；本轮保留该失败，再按 commit 指向的真实根 tree SHA 重取。[frozen-root-tree-reconciliation.json](a1-lineage-license-20261206/frozen-root-tree-reconciliation.json) 的四项 `entries_equal_to_initial` 均为 true，比较 path/type/mode/blob 逐条一致、未截断，因此初始文件指纹输入得以独立核实。没有放宽成“忽略不一致即可通过”。

另发现名称匹配缺口：[mechanical-exclusion-alias-check.json](a1-lineage-license-20261206/mechanical-exclusion-alias-check.json) 原文 `"exclusion_url_only":false`、`"table_url_only_matches":[]`；加冻结 commit 后则命中对应 SHA。[discover_projects.py](../../data_factory/discover_projects.py) `exclusion` 名单原文 `"cosmic-python"`；[contamination.py](../../data_factory/contamination.py) `ExclusionTable.matches` 按已收录名称/commit 逐项匹配。当前纯 URL 名称匹配不能自动识别 cosmicpython/code 这一别名；本轮用显式映射审计，未改匹配器、未把无名称命中当作安全清除。该缺口仍须纳入后续门禁补齐。

### 1.2 其他冻结评测来源

| 来源 | 本轮固定输入 | 上游映射的实际状态 |
|---|---|---|
| CoderEval | 官方仓库 edd43a9444f4186ab60487a2b8149ce283313b63；Python 数据 SHA256 与前轮一致 | 43 Python + 10 Java 仓库身份已投影；53 个上游 commit 未从所核实的身份元数据得到证明 |
| HumanEval | openai/human-eval b9453e8f1865df0a0057a1383767caa400acfbcf 的官方数据 | 固定公开基准源码输入；不虚构外部应用来源 |
| MBPP | google-research/google-research 2925645f4e882dcadff978000a422cc1a22127fe 的 mbpp/mbpp.jsonl | 同上；只保留 mbpp/ 树条目，未把整个研究仓库纳入候选 |
| HumanEval+ | 官方加载器 HUMANEVAL_PLUS_VERSION=v0.1.10，资产独立 SHA256 固定 | 注解 tag 已解到 release 仓库 commit 68cd26d53a0dec69f85eafe1f82a2a74155a2bd6，不把 tag 对象 SHA 当 commit |
| MBPP+ | 官方加载器 MBPP_PLUS_VERSION=v0.2.0，资产独立 SHA256 固定 | release 仓库 commit 64fc4195b858a17cdfdb3324f0baf37939144e14；不是上游应用 commit |
| BaxBench | logic-star-ai/baxbench de885cd93d561682e203a5a0d57c33b08aac6f5e；公开数据托管 revision 另固定 | 未声称完整的外部来源/克隆映射或测试源码比对已完成 |
| LiveCodeBench | runner 28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24；公开数据仓库 revision 另固定 | 官方 runner 默认 release_v1、README 列多版本；未替用户选择冻结 release 或基座截止日，未完成题目来源/解答代码覆盖 |
| BackendForge | 论文 2607.11042v1 Appendix B 的 56 个应用标签 | 56 个权威上游仓库/commit 映射仍为 null，不能做完整克隆排除 |

逐行来源、文件/符号及原文在 [benchmark-metadata-evidence.json](a1-lineage-license-20261206/benchmark-metadata-evidence.json)：例如 EvalPlus `evalplus/data/humaneval.py` 的 `HUMANEVAL_PLUS_VERSION = "v0.1.10"`、`mbpp.py` 的 `MBPP_PLUS_VERSION = "v0.2.0"`，以及 LiveCodeBench `load_code_generation_dataset` 的 release 参数和 load_dataset 身份。只读取加载器/README 的来源与版本声明，未执行其代码或 trust_remote_code。数据资产 SHA、托管 revision、注解 tag 解引用见 [release-and-hosting-metadata.json](a1-lineage-license-20261206/release-and-hosting-metadata.json) 与 [release-tag-resolution-and-search.json](a1-lineage-license-20261206/release-tag-resolution-and-search.json)。

BackendForge 核对了[原论文 Appendix B](https://arxiv.org/html/2607.11042v1)，其中原文 `We intend to release the benchmark artifacts`，且表格只有应用标签，不能由此制造仓库/commit。GitHub 命名检索完整返回 41 项，但未从本轮材料确认与作者归属相连的权威映射；检索结果不是官方来源证明，也不证明当前全网不存在已发布数据。未把可能同名的项目或当前上游 HEAD 冒充冻结来源。

## 2. 克隆比对方法、命中数与遗漏

[frozen-exact-clone-comparison.json](a1-lineage-license-20261206/frozen-exact-clone-comparison.json) 对全部 10 个候选原固定树中 ≥200 字节的 Python 文件，用 Git blob SHA 作精确内容比对，包含 tests/vendor 路径：候选 1,538 个，标杆 143 个，命中 0。该结果不能覆盖同来源其他版本、剪贴函数、改名或语义近似。

[codereval-function-clone-comparison.json](a1-lineage-license-20261206/codereval-function-clone-comparison.json) 与 [extended-public-function-comparison.json](a1-lineage-license-20261206/extended-public-function-comparison.json) 的 `method` 明确：逐函数/方法/嵌套函数 ast.dump；移除行列属性和前导 docstring，保留标识符、常量、注解和装饰器；候选原 AST dump 长度小于 200 的不比较，归档 Python 文件大于 200,000 字节的另记遗漏。函数指纹采用 SHA256。Python/AST 环境与脚本输入哈希在验收记录中固定，不作为跨 Python 版本等价证明。

| 候选 | 比较函数节点 | CoderEval 命中 | 其他四份输入命中 | 解析失败 / 超大小 |
|---|---:|---:|---:|---:|
| tqdm | 502 | 0 | 0 | 0 / 0 |
| cookiecutter | 461 | 0 | 0 | 2 / 0 |
| tushare | 458 | 0 | 0 | 0 / 0 |
| Gymnasium | 2,020 | 0 | 0 | 0 / 0 |
| streamlink | 4,267 | 0 | 0 | 0 / 0 |
| llama-models | 404 | 0 | 0 | 0 / 0 |
| gitsome | 4,197 | 0 | 0 | 3 / 0 |
| watchdog | 1,146 | 0 | 0 | 0 / 0 |
| isort | 709 | 0 | 0 | 0 / 1 |
| boltons | 1,627 | 0 | 0 | 0 / 0 |

五份基准输入共 1,910 行、解析出 2,017 个函数节点，含相互重复的 base/Plus 来源，不算新增任务。基准解析行数分别为 230、164、974、164、378，全部输入行有函数节点；候选 15,791 个节点不是 coverage 分母，也不是可信任务/Primitive 数量。1,659 个实际解析文件的内容与固定树 Git blob 对应关系逐条通过，见 [candidate-python-blob-verification.json](a1-lineage-license-20261206/candidate-python-blob-verification.json)。

遗漏路径：cookiecutter 的 tests/hooks-abort-render/hooks 下两个模板钩子文件；gitsome 的 xonsh/ply/doc/makedoc.py、xonsh/ply/example/GardenSnake/GardenSnake.py、xonsh/ply/example/unicalc/calc.py；isort 的 tests/unit/test_isort.py（202,209 字节，未进入 AST 比较，但仍在精确文件 blob 比较范围内）。未为了得到“全清除”抹去解析失败或改变 200,000 字节规则。

公开基准原始代码只在内存/临时区作哈希输入，未写进候选、artifact 或训练来源；输出只有身份、commit、输入哈希、节点数、指纹及命中定位。本轮不访问基准 test/oracle_context/base_input/plus_input/assertion 等字段，也未把 H1–H20、冻结开发任务、独立 Oracle 作为比对输入。没有运行基准或候选代码。AST 解析仅服务污染指纹，不构成候选挖掘或区域行为验收。

## 3. 四项许可证适用范围

全部固定原文、Git blob、SHA256、具体来源 URL 见 [license-source-evidence.json](a1-lineage-license-20261206/license-source-evidence.json)。代码文件只保存前导许可/注释头与完整文件哈希，不持久保存实现正文；根许可/相关政策完整保留。审查逐项见 [license-scope-review.json](a1-lineage-license-20261206/license-scope-review.json) 的 facts，结论追加进本轮各分路产物及审核事件。

### 3.1 tqdm：复合许可与具体文件例外

固定文件 `pyproject.toml` / `project.license` 原文 `MPL-2.0 AND MIT`；`LICENCE` / `Exceptions or notable authors` 原文 `* files: *`、`MPL-2.0 2015-2026`，其 MIT 例外具体指向 `tqdm/_tqdm.py` 等历史路径。当前拟审 `tqdm/std.py` 不能未经证明就套用这个历史路径例外，更不能把 AND 改为 OR 或 MIT-only。

依 [MPL 2.0 正文](https://www.mozilla.org/en-US/MPL/2.0/) 1.10、3.1–3.4 及 [Mozilla FAQ](https://www.mozilla.org/en-US/MPL/2.0/FAQ/) Q6–Q12/Q22，需保留适用许可/归属通知，复制或修改受覆盖源码时继续审文件范围义务；源码与可执行分发还有对应的来源提供/通知要求。这里只完成文本身份与范围识别，不推导训练数据、权重或下游发布的一揽子许可结论。原 UNKNOWN 不改，具体区域/必要依赖及使用方式仍待后续。

### 3.2 gitsome：自有文件正面证据，第三方范围另审

固定 `LICENSE.txt` / preamble 原文 `gitsome is licensed under Apache 2.0:`；`gitsome/utils.py` 与 `gitsome/__init__.py` / file license header 均明确引用 Apache License, Version 2.0。对这两个自有文件，许可身份已有直接文本支持，不能仅因 GitHub NOASSERTION 就说“没有许可证”；也不能把它推广到 gitsome/lib/github3、xonsh 或完整依赖。

[Apache 2.0 第 4 节](https://www.apache.org/licenses/LICENSE-2.0) 的许可副本、修改通知、归属保留和适用 NOTICE 义务仍需保留；后续目标区域要另核必要依赖。原机器 UNKNOWN 保留，Primitive 路线仍因共同 lineage/区域证据 pending；任务路线用途软拒绝不改成整仓拒绝。

### 3.3 boltons：三条件 BSD 风格，保留原措辞

固定根 `LICENSE` / grant 原文 `Redistribution and use in source and binary forms, with or without`，之后明确三项条件：源码保留版权/条件/免责；二进制材料复现这些内容；第三项原文 `The names of the contributors may not be used to endorse or`，要求先取得书面许可。

与 [SPDX BSD-3-Clause 参考文本](https://spdx.org/licenses/BSD-3-Clause.html) 对照，确认三条件 BSD 风格的具体授权与义务，同时记录 contributor-only 等措辞差异，不静默改写为“精确 SPDX 匹配”。具体模块/第三方例外留到区域阶段；原 UNKNOWN 与原冲突项目 payload 均不改。按新 TODO 为既有 boltons 追加两路 pending 许可审查事件，区别于前轮“未审核 boltons”的历史状态，不将其计作本轮新增项目。

### 3.4 llama-models：版本分目录，当前 Llama 3 范围硬阻断

根 `LICENSE` 是 README 指向，不能当作统一宽松授权。固定 `docs/license_header.txt` 与 `models/llama3/tool_utils.py` 的文件头明确指向 models 下各具体模型目录的 LICENSE；当前所指区域因此对照 `models/llama3/LICENSE`、对应 USE_POLICY。

该 LICENSE / 1.b.v 明确限制用相关材料或结果 `to improve any other large language model`，并只给出 Meta Llama 3/其派生版本例外；另有 1.b.i 的命名/展示、1.b.iii 的 notice、使用政策和第 2 节商业条件。当前通用训练来源并未证明符合该例外或取得单独授权，因此本轮拒绝当前 Llama 3 来源范围的通用其他模型改进用途。**这不是用途软拒绝，不能把同一来源的 is_json 等小函数重新命名就洗掉许可限制。**

其他模型目录有各自条款；本轮保存其固定许可/政策供范围核对，但不把 Llama 3 限制自动外推成整仓所有未来范围永久禁止，也不反向拿 Llama 4 或其他版本条款批准当前 Llama 3 文件。没有声称用户接受了协议、拿到例外授权或满足特定商业身份。原 UNKNOWN 保持，未抽取、执行或训练使用该来源。

## 4. 分路事件、持久化与不可变核对

本轮新增 [lineage-license-20261206/](a1-dual-track/lineage-license-20261206/) 及其 [index.json](a1-dual-track/lineage-license-20261206/index.json)，原已提交分路产物全部保留。九条原新增候选 + 一条既有 boltons 按实际 Store record_id 追加 `:task`、`:primitive` 事件，共 20 条。每条 reviewer 写明 `no admission approval` 并引用内容寻址 artifact；事件只有 pending/rejected，新增 approved=0。

[review-store-audit.json](a1-lineage-license-20261206/review-store-audit.json) 原文 `"all_project_hashes_unchanged":true`；projects 11→11，review 34→54。原机器 UNKNOWN、不变原项目、boltons 冲突不重存；没有修改 task_candidates、primitive_candidates、Schema 或 Store 语义。[storage.py](../../data_factory/common/storage.py) `Store.review` 原文 `self.append("review", digest(event), event)`，只追加。分路事件仍是人工可读证据，没有生产消费方自动批准、回写 pending 或改变导出资格；原有历史 approved 事件未被冒称本轮审批或删除。

## 5. 验证、修复记录与执行边界

验收包括：四个 commit 对象与显式根树条目复核；1,659 个候选 Python blob 校验；五份公开输入全行函数解析；逐仓命中/遗漏数字核算；许可每条引用回查固定文本；10 份内容寻址 artifact 哈希与 Store 项目不变核对；全产物 safe() 敏感载荷检查。机器汇总见 [validation.json](a1-lineage-license-20261206/validation.json)，证据文件哈希见 [evidence-manifest.json](a1-lineage-license-20261206/evidence-manifest.json)。这些是审计执行校验，不是来源准入 PASS。

修复过程如实保留：

1. Cosmic 仓库别名最初猜错，随后以官方章节链接纠正；原失败未抹掉。
2. Gymnasium 归档含大体积非代码资源，30MB 上限阻断；先核对树总量，再显式以 128MiB 有界重取，见 acquisition-recovery.json，部分零命中未当清除。
3. HumanEval 系列 canonical_solution 常只有缩进函数体，最初只解析出 11/164 与 23/164 行；改为组合原 prompt 的签名与 canonical body，最终两份均 164/164，见 comparison-recovery.json。没有访问测试字段或修改基准。
4. commit 与 tree SHA 不能直接相等比较，已按真实根 tree 另取并核对全部条目，保留初次失败。
5. 一次库内宽匹配检索误命中历史 trial 产物，随后缩为文档/来源元数据查找；这些历史任务正文没有作为本轮指纹、候选或训练输入，源输入清单可逐项追溯。

无生产代码、测试或配置改动；本轮没有重跑前轮 4 项目的执行矩阵，也没有重跑本仓库全量双模、D1/D2、冻结审计，不宣称它们重新通过。未增改 skip、放宽断言或更改 coverage 分母。临时区只放下载输入和一次性编排；固定 URL、commit、哈希、方法参数及结果长期留仓。

## 6. 未闭环缺口与下一步

- 取得/核实 BackendForge 的权威应用→仓库→commit 映射及可比对源码；53 个 CoderEval 上游 revision 仍须恢复，不能用各上游当前 HEAD 填空。
- 补明确的 LiveCodeBench 冻结 release/题目来源映射与其他尚未覆盖的代码/语义克隆证据；本文 0 命中不支持“无污染”结论。
- 补齐 canonical alias 与原冻结排除身份的一致覆盖；本轮审计发现不自动变成生产匹配器已修复。
- 目标区域的完整必要依赖与真实独立验证仍是后续事项；保留每路目标/引用，不在本轮丢弃。gitsome 的明确自有许可、boltons 的条件文本、tqdm 的复合义务都须继续随来源携带，Llama 3 当前范围保持硬阻断。

A1 保持未勾选、两路来源批准数均为 0，不扩到 50–100。本轮不启动 A2；其前置仍按新 TODO 是“有独立审核通过的 Primitive Source”，不是等待任务路线整体通过。

## 对 BIR/BCS 机制的改动

无。未改 BIR、BCS、Schema、coverage、Validator、认证、安装、正式准入、正式导出或付费开关。只有审计报告/证据、内容寻址 artifacts 和追加分路审核事件。

## 测试改动清单

无测试文件改动、无新 skip、无断言放宽。AST 指纹与哈希校验为只读静态审计，不是目标区域功能测试；本轮延期的区域独立执行仍保留在 TODO。
