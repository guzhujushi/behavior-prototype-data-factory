# A1 上游 revision 恢复与目标区域验证（2026-12-06）

结论：**Task Source / Primitive Source 均 HOLD，A1 不勾选、不扩量、不进入 A2。** 本轮取得 BackendForge 发布方目录的 **56 项上游仓库归属**（55 项可核实当前稳定仓库身份，1 项原地址 404），但 56 项原始上游 revision 仍无法证实。CoderEval 53 项已逐项检查公开身份字段，并核实共享的官方 revision 议题及有界镜像元数据；尚无可证明的原始逐仓 checkout revision。作者给出的一个 gopad 历史 commit 是旁证，不冒充整个原始评测来源的精确版本。

8 个未被许可硬阻断的原分路目标完成隔离区域验证，**121/121 检查通过、0 跳过**；完整实现所需依赖、实际导入文件哈希与许可文本随证据保留。结果只证明本报告明确范围内的执行行为，**不构成独立 Oracle 认证、语义核覆盖、来源清除或正式准入**。Llama 3 当前范围没有抽取或执行，硬阻断保持；原机器 UNKNOWN、原项目 payload、别名匹配器均不改。

## 1. 范围、输入与结论总表

基线为 main `d2d9986`。工作项仅为 [TODO.md](../../TODO.md) A1“再下一轮”及本轮用户列明的六条边界。没有改生产代码、配置、协议、测试断言或冻结排除表。新增的是审计脚本、报告/证据和追加的分路审核材料；原已提交报告保持原样。

| 事项 | 本轮证据 | 剩余边界 |
|---|---|---|
| BackendForge 56 项 | 发布方固定目录逐项给出 source_application；论文标签全部对上；55 个稳定仓库身份核实 | 1 个上游地址 404；56 个精确上游 revision 均未知；hosting snapshot 不是上游 commit |
| CoderEval 53 项 | Python 43 / Java 10，原数据全部 460 行的身份字段投影；逐项记录恢复依据和缺口 | 原始逐仓 revision 仍未证实；gopad 作者历史版本仅列旁证；没有拿当前 HEAD 填空 |
| LiveCodeBench | 固定 runner 的 v1–v6、固定托管 revision 的 release→文件映射、平台/身份字段 | 完整逐题固定版本来源表未从有界接口取得；release 与截止日由用户决定 |
| 区域执行 | 8 区域、121 检查、0 FAIL / SKIP；加载的 57 个项目源码文件全部匹配固定 Git blob | 任意动态输入、可选插件/平台、语义克隆和正式认证不在通过范围 |
| Llama 3 | 沿用原固定许可范围审查 | 当前范围硬阻断，不执行、不换名、不重划范围绕过 |
| 别名匹配器 | 沿用 cosmicpython/code 缺口记录 | 本轮只记录，没有修生产机制 |
| 来源批准/正式生产 | 两路均无新增批准 | A1 留未勾选；任务、Primitive、安装、导出增量均为 0 |

总入口为 [证据目录](a1-recovery-region-20261206/)。静态来源比对沿用 [上一轮报告](A1_LINEAGE_LICENSE_REVIEW_20261206.md) 的方法和限制；本轮没有把旧的 0 指纹命中扩写为“无污染”。

## 2. BackendForge：恢复归属地址，不伪造上游版本

[backendforge-56-upstream-mapping.json](a1-recovery-region-20261206/backendforge-56-upstream-mapping.json) 的 `rows` 逐项对应论文 Appendix B 的 56 个标签。新找到 `PKU-ASE-RISE/BackendForge`，固定发布库 snapshot 为 `9be64fd11fa24cda16d6b0c5720ae889b95d55b0`；这只固定本轮读取的发布材料。

归属证据链：

- [作者主页](https://wumengz.github.io/) / News 原文为 `Released the BackendForge benchmark for agentic end-to-end backend generation.`；作者信息与[出版方页面](https://aclanthology.org/2026.findings-emnlp.2236/) 相符。主页没有直接给出上游 56 项 revision，不能从新闻句子推导这些版本。
- [机构公开页面](https://github.com/PKU-ASE-RISE) / README 明确组与 Dezhi Ran 的关系；其仓库 [CITATION.cff 固定证据](a1-recovery-region-20261206/backend-CITATION.cff.json) / `repository-code` 原文 `https://github.com/PKU-ASE-RISE/BackendForge`，作者列表与原论文一致，`url` 明确指向同一论文。
- [目录身份](a1-recovery-region-20261206/backend-task-catalog-identity.json) / `benchmark/tasks.json`：Git blob `7ca91f5fffc01dbea46ce25c2081676ebe12b743`。`source_application` 例如原文 `https://github.com/actualbudget/actual`；该字段来自发布目录，不是按应用名字搜索猜测的仓库。
- [NOTICE 固定证据](a1-recovery-region-20261206/backend-NOTICE.json) 原文 `Upstream project names are retained in the task identifiers`，同时保留原权利人与许可边界。NOTICE、CITATION 和任务目录没有提供逐仓 source commit，不能拿发布库 SHA 或当前上游 HEAD 替代。

目录的三个名称是展开表述：Forem→Developer Community Platform (Forem)、Hoppscotch→Hoppscotch API Development Platform、Twenty→Twenty CRM；用目录自身 id/name 对账，原 56 个论文标签全部保留，不造额外任务。

[逐项身份请求](a1-recovery-region-20261206/backend-identity-requests.json) 共 56 次：55 个 200；`TomBurworthy/kitchenowl` 返回 404。其余记录稳定 repository id、canonical full_name、fork/source 身份，未获取上游 HEAD 来填 revision。404 只说明该已发布地址在本轮请求不可用，没有用另一个同名仓库替换。发布目录恢复了 **56 项归属地址**，不是 56 个已完成源码复现的来源。

有界搜索包括论文、出版方、作者/机构页面、GitHub name/readme/author 检索及 Hugging Face dataset 名称检索。GitHub name 返回 41 项、readme 返回 30 项；检索命中本身没有被当作权威归属。全部输入状态见 metadata-requests、extra/final/backend 请求记录。未读取或执行 BackendForge 的 oracle、参考实现或隐藏测试正文。

**逐项结论：56 个原始上游 revision 均“无法证实”，仍 HOLD。** 55 个可核实身份也不能代表任意历史版本或改名/复制代码已排除。

## 3. CoderEval：53 项恢复账本与停止依据

[codereval-53-recovery.json](a1-recovery-region-20261206/codereval-53-recovery.json) / 每个 `project` 独立列出原始身份字段、任务行数、存在的字段名、revision 字段、恢复依据、旁证和未恢复原因。Python 43 项覆盖 230 行，Java 10 项覆盖 230 行。固定官方数据 snapshot 为 `edd43a9444f4186ab60487a2b8149ce283313b63`；两份输入 SHA256/Git blob 分别见 python/java-input-identity。只投影身份字段，不保存解答、file_content 或 Oracle 正文。

[codereval-issue-7-comments.json](a1-recovery-region-20261206/codereval-issue-7-comments.json) / 作者 `yh1105` 的[公开回复](https://github.com/CoderEval/CoderEval/issues/7#issuecomment-1819946976) 原文：`Sorry, I did not store the commit hash for each repo.` 回复还说明公开 Docker 是重新实现的环境，部分项目版本已有变化。因此，即使从 Docker 找到一个 checkout，也必须区分“公开执行环境的版本”和“原始评测来源的版本”。

该作者提供了 `gopad/gopad-python` 历史版本 `3c0460de7efc383436d5c77223d05be62367311a`。[独立 commit 对象证据](a1-recovery-region-20261206/codereval-gopad-author-revision.json) 证实这个历史 commit 存在；作者措辞是能在这个版本找到所谈 standalone 内容，不是逐仓原始 snapshot 清单。本轮列为 `historical_author_witness`，不填成已恢复的原始 source_commit。

其他恢复路径包括：官方 release 清单、commit/revision 议题搜索、相关 issue 的元数据、模型输入 zip 的目录（未使用其 prompt 正文）、官方 Docker 简介，以及公开 Drive 镜像的元数据扫描。官方简介只给 Python `/home/travis/builds/repos` 与 Java `/home/travis/builds/java/CoderEval-Java-projects` 等路径，未给 revision。

镜像大小为 **7,389,037,056 字节**。直接 Range 初次只返回下载确认 HTML；确认后验证了 `206` 与 `bytes 0-511/7389037056`，没有把初次失败当最终不存在。最后一次扫描严格限定 96 次 Range、16 MiB、6000 个 tar 头；只检查目录与符合语法的 git ref 元数据，不运行镜像、不保存代码/Oracle 正文。实际在 96 次 Range / 12 MiB / 1175 个 tar 头处停止，只遇到 atmosphere 目录，取得 git refs=0；这不是 53 个项目全部查过 git refs。实际停止点、覆盖目录、git refs 和未覆盖部分见 [codereval-image-metadata-scan.json](a1-recovery-region-20261206/codereval-image-metadata-scan.json)，以该机器记录为准，未扫描到的项目不算检查通过。

**本轮未取得可证明的原始 53 项 checkout revision；逐项 HOLD，不以当前 HEAD 或数据集 snapshot 填空。** 达到本轮有界停止条件后，不继续扩大镜像下载或无限搜索。

## 4. LiveCodeBench：供用户选择的冻结选项

这里只准备选项，**没有选择任何 release、截止日或正式评测集合**。[lcb-freeze-options.json](a1-recovery-region-20261206/lcb-freeze-options.json) 固定 runner `28fef95ea8c9f7a547c8329f2cd3d32b92c1fa24` 与官方托管 revision `0fe84c3912ea0c4d4a78037083943e8f0c4dd505`，两者不能互相替代。

数字与日期来自 [runner README 固定证据](a1-recovery-region-20261206/lcb-runner-pinned-metadata.json) / Dataset Versions，例如 `release_v6` 对应 `1055 problems`、结束月份 Apr 2025。它们是官方声明，不冒称本轮独立重数。

| 可选累计 release | 官方题量 | 官方题目月份 | 对应累计原始文件 | 优点 / 代价（本轮判断） |
|---|---:|---|---|---|
| release_v1 | 400 | 2023-05～2024-03 | test.jsonl | 集合最小，适合历史对齐；可用的新时间段最短 |
| release_v2 | 511 | 2023-05～2024-05 | 上项 + test2.jsonl | 增加 111 题，成本增量较小；2024-05 后无覆盖 |
| release_v3 | 612 | 2023-05～2024-07 | 上项 + test3.jsonl | 再增加 101 题；更多重复运行成本，仍可能早于模型截止日 |
| release_v4 | 713 | 2023-05～2024-09 | 上项 + test4.jsonl | 覆盖延至 2024-09；累计集合仍包含旧题 |
| release_v5 | 880 | 2023-05～2025-01 | 上项 + test5.jsonl | 跨至 2025，时间筛选空间更大；全量运行成本更高 |
| release_v6 | 1055 | 2023-05～2025-04 | 上项 + test6.jsonl | 这批选项中覆盖最晚、最多；不能自动说明更适合某基座或无污染 |

[lcb-loader.json](a1-recovery-region-20261206/lcb-loader.json) / `ALLOWED_FILES` 的累计映射通过 AST 字面量解析核实，没有 import/执行远程 loader。`v1`～`v6` 是单独增量块，`vX_vY` 是块区间，不能与 `release_vN` 累计版本混计。`release_latest` 是别名，不作为已选冻结版本。

题目来源映射分两层：

| 映射层 | 已核实内容 | 尚缺内容 |
|---|---|---|
| release → 固定托管文件 | 上述六个累计映射，固定 loader 哈希 | 实际冻结后还应固定文件哈希和最终题目白名单 |
| 题目 → 竞赛来源 | `CodeGenerationProblem` / `Platform` 中的 LeetCode、AtCoder、Codeforces；身份键 `platform`、`question_id`、`contest_id`、`contest_date` | 本轮没有取得完整、与指定 revision 对齐的逐题来源行表；不凭题名猜 URL 或源码仓库 |

公开 viewer 的有界请求未能取得映射：首批 rows 失败，备用 splits=501、单行 rows=404，未认证 GitHub 备用查询=403；见 [接口记录](a1-recovery-region-20261206/lcb-mapping-fallback.json)。失败不意味着数据不存在，也不以第三方镜像或动态 main 替代固定版本。保留该明确缺口，两路 HOLD。

用户最终选择需要同时明确 **release、托管 SHA、模型训练截止日依据和题目时间窗**。[官方说明](https://livecodebench.github.io/) / Contamination 使用训练截止日之后的题目构建时间窗；累计 release 含旧题，单选 v6 不能代替这一步。如果可用题目结束时间不晚于有效截止日，则本组 release 无法提供该模型所需的后截止日子集。该条件是选择依据，不在本轮替用户下结论。

## 5. 目标区域、必要依赖与独立执行

[region-execution-index.json](a1-recovery-region-20261206/region-execution-index.json) 固定每项原归档 SHA256、源文件 SHA256/Git blob、原文切片跨度、实际命令、环境及日志。[region-dependency-license-ledger.json](a1-recovery-region-20261206/region-dependency-license-ledger.json) 列原模块静态 import、必要闭包、实际导入源码与许可；[外部依赖许可](a1-recovery-region-20261206/region-external-dependency-licenses.json) 保留固定 wheel 的许可字段/原文与系统 six/Python/setuptools 的版本/许可证据。原 61 个 wheel 的版本和 SHA256 沿用前轮 wheel-lock，不重新解析浮动依赖。

| 原分路目标 | 本轮执行边界与必要依赖 | PASS / FAIL / SKIP |
|---|---|---|
| tqdm/std.py / tqdm.format_interval | 原包调用 + 保留原 staticmethod 文本的类包装闭包相互对照；函数只需 builtins | 12 / 0 / 0 |
| cookiecutter/generate.py / apply_overwrites_to_context | 原完整模块；递归、列表别名/选择、嵌套键、布尔转换，保留 YesNoPrompt.process_response 与 rich InvalidResponse | 11 / 0 / 0 |
| tushare/util/dateu.py / year_qua | 原文 year_qua + _quar 闭包；仅 builtins int，不需要未调用的 pandas/行情接口 | 16 / 0 / 0 |
| gymnasium/utils/colorize.py / colorize | 完整原模块直载，保留 color2num、Mapping/Final；不执行环境/模型 package initializer | 37 / 0 / 0 |
| streamlink/utils/num.py / to_float | 完整原模块直载，保留 overload、typing、math；标量转换、NaN/Inf 和异常开关 | 19 / 0 / 0 |
| gitsome/utils.py / TextUtils.get_tokens | 原文 get_tokens→_safe_split→_shlex_split，保留类名/方法文本、shlex 和真实 six.PY2；不需要该闭包未访问的 Completion/META_LOOKUP_GH | 7 / 0 / 0 |
| watchdog/utils/patterns.py / filter_paths | 原完整模块；_match_path→_full_match→_get_sep 与真实 backwards_compat.translate；保留 Python 兼容实现许可 | 9 / 0 / 0 |
| isort/api.py / sort_code_string | 原完整模块及真实 Config/_config/sort_stream 依赖；显式空 settings_file/settings_path、src_paths 等；不启用额外 formatter | 10 / 0 / 0 |
| **合计** | **8 个原目标，源实现不改** | **121 / 0 / 0** |

原文定位例证：`generate.py` / `apply_overwrites_to_context` 原文 `Modify the given context in place based on the overwrite_context.`，所以测试明确检查原地列表别名，而不把它描述成纯函数；`utils.py` / `_safe_split` 原文 `except:` 后 `return text`，所以未闭合引号会返回字符串而非词列表，测试保留这个实际边界；`patterns.py` / `_full_match` 原文 `Replicate for python <3.13`，因此 Python 3.12 的兼容实现也进入依赖/许可范围。以上固定 blob、符号、行号及必要原文在依赖账本和执行产物中可交叉核对。

原任务路线四项沿用已有 proposal，新增区域检查不制造合格任务；用途软拒绝的四项只在 Primitive 路线的既有潜在路径内选函数，没有把 Task 软拒绝改成批准。gitsome 的 fuzzyfinder 等未执行方法没有被计入该闭包；也没有宣称完整 gitsome 模块已可独立导入。tushare 闭包不需要 pandas，但这不构成绕过整仓硬门禁的许可：共同 lineage 仍 HOLD，结果不能用于 A2 挖掘或训练。Llama 3 因硬阻断完全不做区域执行；boltons 本轮沿用既有许可/冲突审查，未另造未选定的区域。

隔离使用 bwrap `--unshare-all --clearenv --cap-drop ALL`，只挂只读系统运行时及单个工作目录，仓库和凭证没有挂入，环境不带教师/API 凭证，不安装联网依赖。每项 stdout 记录实际模块路径/哈希、已安装分发版本、环境键名及 `host_repo_exists=false`。当前范围的 57 个项目加载文件均匹配固定树 blob；系统/外部依赖另列哈希，不能把 wheel 版本等同上游污染已经排除。

**独立性的含义仅是隔离执行和单列区域预期检查。** 这些预期来自公开目标行为和本轮审计用例，不是本项目独立 Oracle，不是新的正式认证。动态 Python 对象回调、任意插件/配置、所有操作系统及全输入空间未获证明；isort 的 source finder 可能查看文件系统，不能由字符串用例通过推导全局无 I/O。

重放入口：[region_probe.py](a1-recovery-region-20261206/region_probe.py) / `main`。命令用显式 `--scratch`、`--archives`、`--previous-runs` 指定位置。原固定归档与 wheel 可以按前轮 archive-identities / wheel-lock 重建；此前环境的离线构建命令在前轮 execution-v2.json 中保留。脚本保留仓库中的长期副本，临时源正文仅在隔离工作目录中；所有 probe 在本轮留存 SHA、blob 和结果，不作为 Primitive 抽取产物。

## 6. 失败、修复、验证与分路事件

1. 普通宿主沙箱最初不允许 bwrap 创建 NETLINK_ROUTE；8 次失败的命令/错误均保留在 sandbox-attempt。随后通过宿主 bwrap 执行，内部仍隔离网络和仓库，没有放开被测代码网络。
2. isort 初次显式传 `formatter=''`，真实 Config 把它解释成插件名而报 FormattingPluginDoesNotExist；失败记录保留在 region-attempt-1。修正审计调用以使用默认 formatter，未改来源实现、跳过测试或放宽预期；最终 8 项全部通过。
3. 审计脚本补上执行前 Git blob 固定校验及任一子命令失败时的非零退出码，再完成最终重放；不以编排脚本退出 0 取代逐项结果检查。
4. 镜像 Range、LiveCodeBench viewer 等失败单独留证；成功的后续 Range 探测不删除初始失败，也不把未覆盖范围写成 PASS。

5. 分路追加前的审计脚本首次误把 payload 的 record_id 当 Store 主键，原 payload 哈希断言因此失败；当时尚未写 artifact/event，review 仍 54。改为按原 payload 的 record_id 定位，再保留原 digest 相等断言。没有修改 Store 机制或旧项目。
6. 汇总脚本首次误以为指定 d1-d2 目录命令会输出 10/6 两组 unittest 结果；实测只有 6 项。已按实际命令分列，D1 相关 10 项与 D2 6 项在各自测试文件核实，不更改任何测试或跳过规则。见 [审计修复记录](a1-recovery-region-20261206/audit-recovery-notes.json)。

完整验收见 [validation.json](a1-recovery-region-20261206/validation.json) 与 [repository-suite-results.json](a1-recovery-region-20261206/repository-suite-results.json)：常模 **460 项 / 459 通过 / skipped=1，832.834 秒**；-O 模 **460 项 / 459 通过 / skipped=1，840.408 秒**，均退出 0，唯一预期跳过为 DF_T21。指定 `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v` **6/6、0 skip**；D1 相关测试文件 **10/10、0 skip、12.376 秒**，D2 测试文件 **6/6、0 skip、6.367 秒**，均单独执行退出 0，见 [定向验收记录](a1-recovery-region-20261206/d1-d2-targeted-results.json)。冻结检查随双模全量通过，**0 违规**；没有使用过期 verify_release。

[分路索引](a1-dual-track/recovery-region-20261206/index.json) 和 [review-store-audit.json](a1-recovery-region-20261206/review-store-audit.json) 记录：projects **11→11**、review **54→74**，新增 20 个 pending/rejected 事件、10 份内容寻址 artifact，原项目 payload 哈希全相同。原九条候选 Task 为 4 pending / 5 rejected，Primitive 为 8 pending / 1 当前范围 rejected，新增 approved 均 0；既有 boltons 两路 pending 单列，不计新项目。本轮正式来源批准、Primitive 候选、正式安装、合格任务、导出均无新增。原 UNKNOWN 与旧 boltons 不可变冲突不改。新增事件只为 pending/rejected，Llama 3 两路当前范围 rejected 保留；用途软拒绝也不因区域 PASS 自动晋升。

## 7. 剩余缺口与停止条件

- BackendForge：56 个原始上游 revision 无法证实；1 个公开归属地址不可用，不能替换为同名项目。
- CoderEval：53 个原始 checkout revision 不能由现有证据证明；公开重实现环境/作者历史版本与原始来源版本分开保留。
- LiveCodeBench：release/截止日未选；完整固定 revision 的逐题身份行表未取得，更未作解答/语义克隆完整排除。
- 区域验证补了明确边界内的必要依赖和运行证据，但不解除共同 lineage，也不推导任意配置全覆盖、正式 Oracle 或训练许可。
- cosmicpython/code 别名缺口仅记录；匹配器机制修复另批。Llama 3 当前范围硬阻断，不以抽取/改名/范围重划绕过。

上述无法证明清除的项保持两路 HOLD，即为本轮结论，**不再循环追查、不断言无污染**。本轮不自行勾 A1，不扩到 50–100；用户按验收判断 A1。LiveCodeBench 选项已列出，等用户选择，不代选。

## 对 BIR/BCS 机制的改动

无。BIR、BCS、Schema、Validator、认证、安装、coverage 分母、正式 wire、正式导出及付费开关均未改。新增审计脚本与测试结果不属于这些机制的实现或准入证明。

## 测试改动清单

仓库现有测试文件未改、未增 skip、未放宽断言。新增的审计区域 probe 含 121 个检查，是本轮执行证据，不加入正式可信任务或 Primitive 计数。初次环境/调用失败均保留；没有修改第三方原测试文件或源实现。全量双模、D1/D2 与冻结核验的最终数字在 validation 固定后列于 §6。
