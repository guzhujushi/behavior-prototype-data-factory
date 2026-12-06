# A1 补缺口与双路复核（2026-12-06）

结论：已补真实独立执行、固定版本文件核对、用途收窄及有界 lineage 审核；4 个任务路线保留项目的固定测试命令全部退出 0。按工作期间新增的双路规则，9 条原候选分别评估：Task Source 为 4 待审、5 用途软拒绝；Primitive Source 为 9 待审、0 整仓拒绝。**两路正式审核通过数均为 0，A1 不勾选、不扩量；本轮不启动 A2。** 当前缺口是完整来源/克隆族排除证据，另有复合/未知许可证的审核与目标区域验证；项目测试通过不能代替这些门禁。

## 结论总表

| 检查 | 实测结果 | 边界 |
|---|---|---|
| 固定原 commit 执行 | tqdm、cookiecutter、watchdog、isort 四个原版本 | 没有用最新 HEAD 替代旧候选 |
| 第二轮原测试命令 | 1,968 通过、46 跳过、0 失败/错误；4 命令均退出 0 | Linux / CPython 3.12.3 的已执行矩阵，不是跨平台全功能认证 |
| 监督器诱发跳过补查 | watchdog 高 FD 原测试另跑 1 项通过 | 原全量 XML 的 46 跳过不改写；其中 1 项已补证 |
| Task Source | 评估 9 / 待审 4 / 软拒绝 5 / 批准 0 / 合格任务 0 | 软拒绝不传染 Primitive 路线 |
| Primitive Source | 评估 9 / 待审 9 / 拒绝 0 / 批准 0 / 实产候选 0 | 没有挖掘、ingest、晋升、准入或安装 |
| lineage | 10 个仓库身份；43 个 CoderEval 来源直接比对；56 个 BackendForge 应用名比对 | 直接命中均 0；不是全局代码污染清除 |
| 批内克隆比较 | 四份归档间 ≥200 字节 Python 文件原文哈希、去 docstring 的 AST 哈希均无跨仓重复 | 不覆盖重命名/语义克隆或完整外部评测来源 |
| Store | 项目仍 11 条，原有项目哈希全部不变；review 最终 34 条 | 未回写原候选 pending；boltons 未保存或审核 |
| 正式来源、Primitive、任务、轨迹、导出增量 | 全部 0 | 没有自动准入 |

## 1. 适用规则、筛选与不可变记录

交付按当前 main `8a2a3b3` 的 [双路调整](A1A2_DUAL_TRACK_ADJUSTMENT_20261206.md) 执行。该报告 M1 原文：`用途不匹配是软拒绝`、`已入库的 9 条因不可变`、`project:<digest>:task` 与 `project:<digest>:primitive`。不改 Schema、Store、消费方或正式导出。初期按旧 TODO 对 5 项作了整仓用途拒绝；发现新增双路规则后**保留原事件，追加 5 条全局 pending 更正及 18 条分路审核事件**，没有删除历史。旧 [scope-and-task-review.json](a1-followup-20261206/scope-and-task-review.json) 与 [store-audit.json](a1-followup-20261206/store-audit.json) 属旧口径阶段证据，最终结论以 [双路索引](a1-dual-track/index-20261206.json) 为准。

[storage.py](../../data_factory/common/storage.py) `Store.review` 原文 `event = {"record_id": record_id, "decision": decision, "reviewer": reviewer}`、`self.append("review", digest(event), event)`，只能追加，不能回写候选。分路事件 reviewer 明示 `no approval` 并带对应 artifact 哈希。最终每仓产物按原 record_id 索引保存在 [a1-dual-track/](a1-dual-track/)，并作为内容寻址 artifact 写入 Store。没有把补充评估伪装为 project_candidate 新字段，也没有修改原 task_candidates 或 primitive_candidates。

| 项目 | Task Source | Primitive Source 的审查指针 | 共同门禁 |
|---|---|---|---|
| tqdm | 待审；批处理时间格式化 | tqdm/std.py / format_interval | 复合许可证及 lineage 待审 |
| cookiecutter | 待审；本地模板上下文操作 | cookiecutter/generate.py / apply_overwrites_to_context | lineage 待审；显式可变效果 |
| tushare | 软拒绝：金融行情接口 | tushare/util/dateu.py 路径存在；语义未证实 | 许可/来源及独立区域证据不可省略 |
| Gymnasium | 软拒绝：强化学习环境 | gymnasium/utils/colorize.py 路径存在；语义未证实 | 同上 |
| streamlink | 软拒绝：流媒体客户端 | src/streamlink/utils/num.py 路径存在；语义未证实 | 同上 |
| llama-models | 软拒绝：模型仓库 | models/llama3/tool_utils.py 路径存在；语义未证实 | UNKNOWN/定制许可不得视为许可通过 |
| gitsome | 软拒绝：交互式 GitHub shell | gitsome/utils.py 路径存在；语义未证实 | NOASSERTION、内嵌来源与 lineage 待审 |
| watchdog | 待审；路径模式过滤 | src/watchdog/utils/patterns.py / filter_paths | CPython 派生依赖及 lineage 待审 |
| isort | 待审；导入文本规范化 | isort/api.py / sort_code_string | lineage 待审；不证明转译器已支持 |

上述路径/符号/测试引用及原文均在各分路产物的 `task_source.proposal` 或 `primitive_source.potential_scope`。四个候选归档文件数/总字节依次为 80/446980、333/1107922、126/1085071、180/2090901，见各 NN-files.json；只选择小范围工具行为，未将热门度视为适用性证明。五个软拒绝项目**没有被整体丢弃**；本轮未执行其项目测试，也没有将其 Primitive 区域标为验证通过。boltons 不在上述 9 条补评中，首轮不可变冲突原样保留。

项目专属候选任务的文件、函数/符号及原文例证：

- `tqdm/std.py` 的 `format_interval` 原文 `Formats a number of seconds as a clock time, [H:]MM:SS`；建议秒数到时间字符串，原测试 `tests/tests_tqdm.py::test_format_interval`。
- `cookiecutter/generate.py` 的 `apply_overwrites_to_context` 原文 `Modify the given context in place based on the overwrite_context.`；候选明确就地修改、合法选择和异常，不假称纯函数；原测试 `test_apply_overwrites_sets_default_for_choice_variable`。
- `src/watchdog/utils/patterns.py` 的 `filter_paths` 原文 `Filters from a set of paths based on acceptable patterns and`；候选显式消费返回迭代器，原测试 `tests/test_patterns.py::test_filter_paths`。
- `isort/api.py` 的 `sort_code_string` 原文签名见产物 `source_quote`；候选只处理代码字符串和显式 Config，原测试 `tests/unit/test_api.py::test_sort_code_string_mixed_newlines`。

这些建议仅在补充评估中替代通用目标作为人工审查依据，**不修改不可变候选里的通用建议，不新建正式任务**。四个选定函数的原测试在第二轮项目测试中实际 PASS，但没有进行抽取后的独立 Primitive 验证。

## 2. 独立执行与版本证据

原固定 commit、仓库 ID、当前 fork/parent/source 元数据及归档 URL/哈希见 [sources.json](a1-followup-20261206/sources.json)。GitHub fork 元数据是本轮观察值，不证明历史上从未复制代码。cookiecutter 第一次提取因保守拒绝全部符号链接而中止；确认只有四个指向归档内部的 docs 相对链接后，使用 Python tarfile 的 `data` 过滤器恢复，见 [恢复记录](a1-followup-20261206/02-fetch-recovery.json)，没有放开越界路径或外部链接。

[归档核对](a1-followup-20261206/archive-pin-verification.json) 的 `checks` 比对固定 commit 官方树里的 Git blob SHA：tqdm 80 项、cookiecutter 333 项、watchdog 126 项、isort 180 项。cookiecutter 两个 CRLF fixture 原始 blob 比对不同，但 `.gitattributes` 原文 `*crlf*  text=auto eol=crlf`；只在计算哈希时归一化 CRLF→LF，即得到两个期望 blob，见 [换行归因](a1-followup-20261206/archive-pin-reconciliation.json)。没有修改执行用 fixture。tqdm 归档受 export-ignore 影响缺少部分仓库文件（完整列表在核对 JSON），不宣称其归档等于 Git tree 全量工作副本；本轮实际测试命令范围见下表。

[隔离探针](a1-followup-20261206/isolation-probe.json) 根对象原文 `"host_repository_visible": false`、`"credential_environment_keys": []`、`"interfaces": [[1, "lo"]]`；导入路径为 `/work/src/tqdm/__init__.py`。bubblewrap 使用 `--unshare-all --clearenv --cap-drop ALL`，只读挂载系统目录和 wheels，单项目临时副本可写；没有挂载本仓库、configs/.env、gh 凭证或独立 Oracle。网络下载与运行分开，运行时禁网。资源限制为 CPU 600 秒、内存 4 GiB、单文件 100 MiB、墙钟 900 秒、FD 1024；高 FD 补查单独明确设为 2048。

[environment.json](a1-followup-20261206/environment.json) 固定本次 Python 二进制哈希、3.12.3、bubblewrap 0.9.0 及平台。依赖 61 个 wheels 共 32,235,006 字节；全部精确版本与 SHA256 见 [wheel-lock.json](a1-followup-20261206/wheel-lock.json)、[requirements.lock](a1-followup-20261206/requirements.lock)。只从免费 PyPI 下载 wheel，没有在项目 .venv-df 安装任何依赖。上游未锁的测试依赖由本轮解析后冻结；不是声称完整复用了各项目 uv.lock 的开发工具环境。watchdog requirements-tests.txt 的五项固定依赖均保留原版本。

每个 NN-execution-v2.json 保留完整 bubblewrap 参数、环境变量、分阶段固定命令及退出码；各自虚拟环境离线安装依赖、离线安装固定源码后执行：

| 项目 / 证据 | 原测试命令（共同追加 --junitxml） | 通过 / 跳过 / 失败 / 错误 |
|---|---|---|
| [tqdm](a1-followup-20261206/01-pytest-v2.xml) | python -m pytest tests/ | 163 / 16 / 0 / 0 |
| [cookiecutter](a1-followup-20261206/02-pytest-v2.xml) | python -m pytest tests/ | 379 / 4 / 0 / 0 |
| [watchdog](a1-followup-20261206/08-pytest-v2.xml) | python -m pytest tests/ | 562 / 24 / 0 / 0 |
| [isort](a1-followup-20261206/09-pytest-v2.xml) | python -m pytest tests/unit/ | 864 / 2 / 0 / 0 |
| [watchdog 高 FD 补查](a1-followup-20261206/08-highfd-followup.xml) | python -m pytest tests/test_inotify_c.py::test_select_fd | 1 / 0 / 0 / 0 |

项目 / 模块 / 函数 / 区域四级证据分别记在双路产物的 `independent_execution_levels`：项目为上述已执行矩阵；模块没有另跑独立验证；函数是原测试在项目套件中 PASS；区域与抽取后候选均未执行。项目级成功不提升模块/区域认证等级。

复核时按原 commit 下载归档并核对归档及 blob 哈希；按 requirements.lock 下载并核对 wheels；在新临时目录重建 `/work/src` 与独立 venv，按 NN-execution-v2.json 的 prefix/env/stages 逐项重放。归档和 wheels 本体暂存 /tmp，不作为长期脚本；固定 URL、哈希、命令和日志留仓。系统库未封装为容器镜像，证据只覆盖这台 Linux/Python 环境。

## 3. 首轮失败、修复与跳过披露

首轮日志和 XML 全保留。tqdm 为 165 通过/13 跳过/1 失败：使用 `0.0.0+a1.<sha>` 的归档构建标签使版本测试前三段不全为整数。第二轮改用合法开发版本标签 `0.0.0.dev0+a1.<sha>`，保留开发标签、不冒充上游 release，没有改测试或断言。

cookiecutter 首轮 376/4/3：target 目录安装被子进程覆盖 PYTHONPATH 后丢失依赖，且没有隔离 passwd/home 映射。第二轮改用真实独立 venv 与指向临时目录的合成 passwd，修复这两类基础设施问题。isort 首轮 860/2/4：CLI 不在子进程 PATH，两个原生示例插件未安装；第二轮 venv 恢复 CLI，离线安装固定归档内的三个示例插件及固定 natsort 后通过。watchdog 首轮已 562/24/0，通过后因统一修复后的环境再执行一次。没有用删测或缩小第二轮命令来消除失败。

[execution-summary.json](a1-followup-20261206/execution-summary.json) 逐个保存所有测试跳过名、原因和首轮失败。第二轮 46 项跳过包括：

- tqdm 16 项：numpy/dask/keras/tkinter 等可选依赖未安装、Python 3.14+ 接口、本机 CPU 时间不可靠等上游条件；性能条件跳过比首轮多 3，故通过项数从 165 降到 163（另有修好的版本测试），未隐瞒变化。没有安装重型可选栈或伪称该矩阵通过。
- cookiecutter 4 项：原 Windows-only 条件。
- watchdog 24 项：Windows/FreeBSD/Python 3.13+ 条件、集合级平台跳过、sudo 环境条件及 FD 条件。`test_unmount_watched_directory_filesystem` 原标记 `skipif("GITHUB_REF" not in os.environ, reason="sudo password prompt")` 使需 sudo 的代码未执行，没有调用 sudo。`test_select_fd` 原标记遇 FD≤1024 跳过，这是本轮监督器上限导致，已用 FD=2048 单独执行原测试通过，不修改原全量 XML。
- isort 2 项：原 TODO duplicate-handling skip、Windows 路径条件。没有扩大 skip 或降断言。

这是外部真实项目的独立测试数字，不是本仓库 460 项全量套件数字。本轮没有生产代码/测试改动，未跑新的本仓库全量双模、D1/D2 或冻结审计，不声称它们重新通过。

## 4. lineage、许可证及仍未通过的硬门禁

[EXCLUSION_v0.1.md](EXCLUSION_v0.1.md) 规则原文 `采候选前先查本表 + lineage/clone 分组`；[contamination.py](../../data_factory/contamination.py) `ExclusionTable.matches` 原文 `for name in self.names`、`for commit in self.commits`。本轮使用原表（路径、哈希与名单快照见 [lineage-review.json](a1-followup-20261206/lineage-review.json)），没有修改冻结表，也没有读取 H1–H20 或开发保留任务。

CoderEval 使用[官方仓库](https://github.com/CoderEval/CoderEval)固定 commit `edd43a9444f4186ab60487a2b8149ce283313b63`。在内存中仅投影 `project` 来源字段，保存 43 个仓库身份、文件 SHA256 和 230 条计数到 [codereval-projects.json](a1-followup-20261206/codereval-projects.json)，不输出或持久保存代码、题目、测试或 oracle_context。10 个候选无直接仓库身份命中；未把候选依赖某库等同于候选来自该库。

BackendForge 依据[论文 Appendix B](https://arxiv.org/html/2607.11042v1) Tables 4–7 的 56 个公开应用标签仅做名称比对，见 [backendforge-name-screen.json](a1-followup-20261206/backendforge-name-screen.json)，没有复制规格或测试。直接标签命中 0；论文标签不提供固定上游仓库/commit 映射。待核实地址 BackendForge/BackendForge 返回 404，**不能由此断言官方来源不存在或已排除污染**。BaxBench 核对[官方仓库](https://github.com/logic-star-ai/baxbench)固定 commit 的 README/来源清单路径，见 [benchmark-provenance-index.json](a1-followup-20261206/benchmark-provenance-index.json)；未获取题目/测试，未取得完整跨来源克隆映射。

四份归档批内文件和 AST 指纹无跨仓命中；算法、阈值和比较范围在 lineage-review.json 的 `algorithm`，**这不是完整的评测代码指纹库比对**。`copy_markers` 是启发式命中，部分 `imported from` 或“来自 cookiecutter.json”是误报，不能当真实派生关系。真实正例为 watchdog `src/watchdog/utils/backwards_compat.py` 的原文 `This file includes unmodified functions copied from Python 3.13's standard library`；第三方许可与全文来源证据在 [08-third-party-provenance.json](a1-followup-20261206/08-third-party-provenance.json)。isort 集成测试 fixture 还标注 `Taken from bottle.py`，本轮只执行其 unit 命令，没有冒称整仓来源独立。

许可口径：原新增 9 条中 3 个 UNKNOWN，连同冲突未新增的 boltons，首批 10 个有 4 个 UNKNOWN，两种计数不冲突。tqdm 原提取器没有覆盖 `LICENCE` 拼写；固定源码 pyproject 原文 `license = {text = "MPL-2.0 AND MIT"}`，LICENCE 有文件/作者例外，不能改成 MIT-only 或自动放行。gitsome LICENSE 含 Apache 2.0 文本，但 GitHub 为 NOASSERTION；boltons 是三项 BSD 风格许可文本，但同样 NOASSERTION。这些证据作为补充审查，原机器 UNKNOWN 不改；llama-models 定制/未知许可仍是共同门禁，不能经局部提取绕过。

## 5. 缺口与下一步

1. 补齐权威的评测来源/commit 映射与可审计克隆族比对（尤其 BackendForge 上游映射及其他冻结评测来源）；无法证明清除时两路都 HOLD，不把 0 直接名称命中写成无污染。
2. 对复合/未知许可证完成适用范围审查，继续保留原不可变候选与 boltons 冲突。
3. 按分路产物选择目标模块/函数，补完整必要依赖与独立区域证据；五个任务软拒绝项目可继续审查 Primitive 价值，不能因领域大而整仓排除，也不能因接口简单跳过共同硬门禁。
4. A2 前置依新 TODO 是“有经独立审核的 Primitive Source 可挖”，不再等待任务路线整体通过；目前该路线批准数为 0，故本轮不启动挖掘/ingest。候选挖掘实现属于后续工单，不在本轮冒称已完成。

## 对 BIR/BCS 机制的改动

无。未改正式协议、Schema、coverage、Validator、认证、安装、准入、消费方、导出或付费配置。只新增验收/分路证据、内容寻址 artifacts 和追加审核事件。

## 测试改动清单

本仓库及外部源码的测试文件均未人工修改，0 新增 skip 标记、0 放宽断言。平台/可选依赖/性能/资源条件引起的全部跳过及补证已在第 3 节逐项披露。没有把函数原测试 PASS 当作抽取后 Primitive 已认证。

原始失败日志与 JUnit XML 保留 pytest 输出中的行尾空白；全路径 git diff --check 会据此提示 whitespace，本轮不清洗原证据。排除这些原始 .log/.xml 后，其余暂存文件 diff --check 通过。
