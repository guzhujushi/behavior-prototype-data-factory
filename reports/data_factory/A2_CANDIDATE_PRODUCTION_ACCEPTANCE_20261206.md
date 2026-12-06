# A2 Script 3 候选生产验收（2026-12-06）

**结论：首批 12 个真实源码 Primitive 已完成函数挖掘、来源绑定、现有 `ingest()` 暂存与去重重放；抽取后独立隔离行为检查 72/72 通过。仅 Candidate 层成立，Verified / Reusable / 本批正式 Admission / 正式 Installation 均为 0。最终全量双模均 471 项 OK、skipped=1，D1 10/10、D2 6/6；冻结审计 0 违规。A2 仅按候选生产验收范围完成。** A1 保持 HOLD；不得用本报告解除来源、许可用途或污染审查的未决项。基线 main `0f1707c`。

## 1. 权限、范围与口径

依据 [TODO A2](../../TODO.md) 原文“首批 10–20 个”“走现有 `ingest()` 暂存”，以及 [决议总表](../../docs/decisions.md) 原文“A1 继续 HOLD，先做 A2/C1”“8 个 Primitive 来源已走过独立审核，挖出只进暂存区”。本轮只从其中 isort、Gymnasium、streamlink、tushare 的已审核固定版本取材；**走过审核不等于审核批准或污染清洁**。历史审核产物中的 `reason` 仍写着 `"HOLD: lineage and precise source-use obligations not cleared; no A2 mining"`；后续“先做 A2/C1、只暂存”的新决议及本轮用户直接要求继续 A2，只覆盖挖掘暂存权限，未解除该 HOLD 的来源门禁。各来源完整审核文件见 [batch.json](a2-candidate-production-20261206/batch.json) `sources.*.review_ref`，原文状态仍为 pending。

新增通用静态挖掘模块 [primitive_mining.py](../../data_factory/primitive_mining.py)，不改既有四脚本 Schema、Store 通道、晋升、认证、准入、安装、导出或协议。网络只读免费官方 GitHub API；配置文件和凭证未修改，未请求教师、未调用付费模型。现有 `reverse_translate` 自动建议、代码块级行为抽象及通用自动契约生成仍未实现；本轮是**静态 inventory + 逐函数显式契约评估 + 暂存**的可复现生产验收，不宣称完整自动化批量生产。

## 2. 改动清单与机制证据

| 结论 | 文件、符号及原文证据 |
|---|---|
| 固定仓库、commit 和 blob 后取源码；同一 reader 内所有树/源码请求共用预算 | [primitive_mining.py](../../data_factory/primitive_mining.py) `SourceReader.read`：`"/git/trees/" + commit`、`"/git/blobs/" + expected`；`SourceReader._get`：`self.calls += 1`、`"GitHub call budget exhausted"` |
| 默认 200KB，检查实际字节数、严格 base64、Git blob SHA 与源码 SHA256 | 同文件 `SourceReader.read`：`self.config.get("mining_max_source_bytes", 200000)`、`base64.b64decode(..., validate=True)`；`checked_source`：`hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw)` |
| 复用既有函数级切片，保留完整必要依赖范围；不执行公网源码 | 同文件 `inventory`：`plan = analyze_slices(source["source"], source["path"])`、`ranges = deepcopy(part["ranges"])`；同名重复定义被拒绝：`if any(len(items) != 1 for items in units.values()): continue` |
| 依赖已机械收集；效果、类型等不由语法推断为已证明 | 同文件 `inventory`：`"effects": "UNKNOWN", "input_output": "UNKNOWN"`；逐函数显式评估见 [batch.json](a2-candidate-production-20261206/batch.json) `candidates[].assessment` 和 `proposal` |
| 原始来源绑定后才进既有门禁，不允许改名洗掉来源 | 同文件 `stage`：`bound["source_refs"] = candidate["source_refs"]`、`result = ingest(bound, store)`；[primitive_ingest.py](../../data_factory/primitive_ingest.py) `_proposal_identities` 包含 `proposal.get("source_refs")`，`ingest` 原文 `state="Candidate"`；命中冻结来源仍只隔离 |
| 行为检查在隔离子进程运行，主机仅 AST 分析、组织产物和入库 | [run_acceptance.py](a2-candidate-production-20261206/run_acceptance.py) `main`：`'bwrap', '--unshare-all'`、`'--clearenv'`、`'--ro-bind', str(work), '/work'`；只挂载系统运行库和单个函数切片工作目录，不挂主仓库、凭证或上游项目 |
| Candidate 不等于晋升或正式安装 | [acceptance.json](a2-candidate-production-20261206/acceptance.json) `after`：`"primitives": 12, "primitive_promotions": 0`；同文件 `verified/reusable/formal_admission/formal_installation` 均为 `0`；[primitive_ingest.py](../../data_factory/primitive_ingest.py) `promote` 原文 `"promotion requires ..."`，本轮未调用 |

本轮真实 API 冒烟读取 streamlink 固定树和 URL 源码，成功请求 **2 次**，显式运行参数 `network_enabled=True, max_total_calls=2`，未改默认关闭的配置。取回 `git_blob=5ae99047ce5a928398117c8b10738649b98d076a`，源码 SHA256 `5d29b10c27fe1473181c31715ca983504df0f1d1b4a9eb93348597c15a6f85b1`，与已有固定树、缓存原字节和随报告保存的源码一致；元数据见 [batch.json](a2-candidate-production-20261206/batch.json) `network_probe`。其他三份源码复用既有 A1 固定归档，逐份重新核对 Git blob，不重复下载。预算覆盖单个 `SourceReader` 的树/blob/重试请求；没有新增跨 discovery 调用或多个 reader 实例的全局预算账本，本批也未组合发现调用，不能宣称该全局批量能力已实现。首次默认沙箱内取源失败，未获得 HTTP 响应；通过执行权限后新 reader 成功完成上述两次请求。网络原始 HTTP 响应未另存，不能把元数据记录说成完整 HTTP 逐字存档。

## 3. 首批候选与独立执行

完整 commit / path / blob / 原文件 SHA256、每个函数及必要依赖范围、候选完整 ID、原始提案和执行命令均在 [batch.json](a2-candidate-production-20261206/batch.json) 与 [acceptance.json](a2-candidate-production-20261206/acceptance.json)。下表按原文件符号引用；行号仅为路标，原源码字节保留不改。

| 原始文件与符号（原文） | 受限输入输出 / 依赖 | 独立用例 |
|---|---|---:|
| [09-_parse_utils.py](a2-candidate-production-20261206/sources/09-_parse_utils.py) `strip_syntax`：`def strip_syntax(import_string: str) -> str:` | str→str；字符串操作 | 5/5 |
| 同文件 `normalize_from_import_string`：`def normalize_from_import_string(import_string: str) -> str:` | str→str；字符串操作；非通用 Python 解析器 | 6/6 |
| [04-acrobot.py](a2-candidate-production-20261206/sources/04-acrobot.py) `bound`：`return min(max(x, m), M)` | 三个精确 int→int，仅显式上下界分支 | 6/6 |
| 同文件 `wrap`：`diff = M - m`、`while x > M:` | 三个精确 int→int；m<M，距边界至多十周期；未测试非法界限/无限循环域 | 9/9 |
| [05-url.py](a2-candidate-production-20261206/sources/05-url.py) `absolute_url`：`if not parsed.scheme:` | str,str→str；stdlib urllib.parse | 4/4 |
| 同文件 `prepend_www`：`if not parsed.netloc.startswith("www."):` | str→str；stdlib urllib.parse；不是 URL 安全认证 | 4/4 |
| 同文件 `is_insecure_scheme`：`target_scheme == "file" and current_scheme != "file"` | str,str→bool；有限 scheme 真值表 | 16/16 |
| 同文件 `update_scheme`：`if force:` | str,str,bool→str；stdlib urllib.parse | 5/5 |
| 同文件 `url_equal`：`(firstp.scheme == secondp.scheme or ignore_scheme)` | 两个 str 与六个可选 bool→bool；有限分量/开关案例 | 5/5 |
| 同文件 `url_concat`：`part.strip("/")` | 两个 str→str；只提出单 part、默认 allow_fragments 的受限调用契约 | 4/4 |
| [03-dateu.py](a2-candidate-production-20261206/sources/03-dateu.py) `diff_day`：`return delta.days` | 两个有效日期 str→int；stdlib datetime | 4/4 |
| 同文件 `get_q_date`：`return '%s%s'%(str(year), dt[str(quarter)])` | int,int→str；季度 1..4；不保证年份有效性 | 4/4 |
| **总计** | **4 项目 / 4 原模块 / 12 函数；只用现有 profile 类型** | **72/72** |

项目级：沿用 A1 历史证据，不在本轮重跑或增记“项目通过”。模块级：四份原模块完成固定身份与静态分析，**未执行完整模块**，不报告模块运行通过。函数级：12 个实际函数在独立进程执行固定预期值检查；区域级：执行 `analyze_slices` 的精确源码范围和必要 imports，不改函数实现。验证宿主为系统 Python，类型契约及机械回归在项目 `.venv-df` 下检查；这不是 Provider 的 Python 3.12 安装认证。

输入输出、依赖、效果、通用性、复用价值和独立验证成本都逐候选记录；纯/确定性只是在精确内置类型和契约子域下的**待验证提案**。`effects=[]` 不代表一般 Python 对象协议、副作用或异常完整性已证明。`provider_proposal=null`，没有新安装 provider；`datetime`、`urllib.parse` 是实际切片引用的标准库依赖，上游 numpy 等模块级依赖未进入这批函数切片，不宣称整个上游依赖包均通过审核。

## 4. 保存、去重、污染与生命周期分账

正式本地 Store 本轮首次暂存前 primitives=0，首次暂存后=12；首轮 stdout 的事后执行记录见 [run-history.json](a2-candidate-production-20261206/run-history.json)，该文件明确不是原始 HTTP 存档。最后一次最终代码重放前后均为 primitives=12 / primitive_promotions=0 / projects=11 / review=94，见 [acceptance.json](a2-candidate-production-20261206/acceptance.json) `before/after`；12/12 `idempotent=true`。未重写旧项目或旧审核记录。正式本地 data 不在 git 内，报告保存了完整入库 payload；可用显式 `--store` 在新目录重建并重放。项目唯一数、原文件数、函数数和执行案例数分别记，不混算。

| 项目 | 本批新增 / 最终状态 |
|---|---:|
| 项目候选 / 新增来源批准 | 0 / 0 |
| 已走独立审核、此次使用的来源 | 4（审核未闭环，不写成 approved） |
| Primitive Candidate | 12 |
| Verified / Reusable | 0 / 0 |
| 本批正式 Admission / Installation / Binding | 0 / 0 / 0 |
| 合格任务 / 真实教师轨迹 / 正式训练导出 | 0 / 0 / 0 |

冻结排除表检查由原 `ingest` 完整复用；单测实证冻结来源不入 primitives，只写 quarantine。**排除表未命中不等于污染清洁**：A1 的未闭环来源版本、训练截止日等缺口保持原样。每个提案 `unknowns` 原文含 `"source contamination clearance pending"`、`"provider certification absent"`，`obligations` 明确“禁止正式训练导出/安装/绑定”。不编造 clean/allowed 证据，不写晋升事件。四份原许可全文见 [licenses/](a2-candidate-production-20261206/licenses/)，标识与保留义务不替代具体用途的许可审核；未从 Llama 3 当前范围抽取任何候选。

## 5. 验收数据与测试改动清单

- 新增 [test_primitive_mining.py](../../tests/test_primitive_mining.py) `MiningTests`：11 项，覆盖固定 blob/请求共用预算、网络默认拒绝、非法 base64/大小/哈希/截断树/软链接、来源身份、篡改源码、同名重复定义、模块副作用拒绝、来源替换拒绝、Candidate 幂等与不晋升、原冻结排除门禁。最终定向运行 11/11。
- 未修改既有测试；未新增跳过，未放宽任何既有断言。
- 自编生产代码、测试、runner 和文档的 `git diff --cached --check` 通过；对全部新增原始证据执行该检查会报 tushare 原源码的 CRLF/尾部空白及原许可证 EOF 空行。为保持 Git blob / SHA256 与许可原文不变，保留这些原始字节，不将全路径 whitespace check 写成通过。
- 独立行为检查首轮受宿主沙箱限制，bwrap 无法创建网络命名空间，12 项均未实际执行；不计通过。获工具执行许可后，隔离运行 71/72，原始失败记录保留在 [first-isolated-attempt.json](a2-candidate-production-20261206/first-isolated-attempt.json)。`url_concat` 尾部斜杠预期由 `https://a/x/y/` 更正为 `https://a/x/y`，依据原源码 `part.strip("/")`；保留精确相等和类型相同断言，不改上游代码、不删用例。最终重跑 72/72。
- 同名定义防护补丁前启动的两次全量运行被中断，退出 130；**不算通过**。最终补丁后的双模全量另起、完整跑完后才用于验收。
- `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v` 实际只发现 **6 项**，全部 OK；它并不会自动发现 tests/ 内的 D1/D2 套件。另实际运行 `test_d1_and_teacher_trials.py` **10/10**（37.498s）、`test_d2_pilot.py` **6/6**（19.244s），均 OK。保留真实发现数字，不把目录测试的 6 项写成 16 项。
- 最终常模：**471 项，963.487s，OK (skipped=1)，进程退出 0**，见 [normal.log](a2-candidate-production-20261206/checks/normal.log)。最终 -O：**471 项，976.815s，OK (skipped=1)，进程退出 0**，见 [optimized.log](a2-candidate-production-20261206/checks/optimized.log)。相对原 460 项新增本轮 11 项；唯一跳过仍为既有 DF_T21（datasets/pyarrow 未装），未增跳过。全量含冻结检查，0 违规；生产协议、Schema、种子及认证代码无差异；未运行已过期 verify_release.py。D1/D2 原始日志见 [checks/](a2-candidate-production-20261206/checks/)。

## 6. 对 BIR/BCS 机制的改动

**无。** BIR v0.2 / BCS v0.1 / Primitive v0.2、profile 类型、Validator、认证、coverage 全有或全无口径、正式数据准入、冻结种子和独立 Oracle 均未修改。源码提案仅暂存，不能用作正式绑定；有状态 Primitive 不在本批安装范围。

## 7. 缺口与下一步

继续补具体候选的许可用途和污染来源审核、完整契约/异常/效果验证、独立复用与 Provider 证据，再沿既有逐级晋升机制处理；正式准入和安装单独决定。后续再排模块级复杂依赖、代码块级抽象、逆向转译器自动输出 Primitive 建议，不把本批受限纯函数样例外推成一般有状态 Python 支持。不开始 A3、C1 或正式训练导出。

## 8. 复现

在仓库根执行（scratch 和 store 均显式指定，建议用新临时目录；不要误把临时验证写入正式 data）：

```bash
PYTHONPATH=. .venv-df/bin/python reports/data_factory/a2-candidate-production-20261206/run_acceptance.py \
  --evidence reports/data_factory/a2-candidate-production-20261206 \
  --scratch /tmp/a2-independent-checks \
  --store /tmp/a2-independent-store
```

命令需要主机允许 bwrap 创建隔离命名空间。源码、配置提案、实际执行结果和内容摘要随报告保存；不会发网络请求、晋升或安装候选。源码仍按原始文件内容哈希校验，CRLF 原字节不重写。最终文件哈希见同证据目录的 manifest。
