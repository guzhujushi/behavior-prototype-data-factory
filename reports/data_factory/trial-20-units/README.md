# 20 单元学校教师试产

基线 `382b981`，分支 `codex/trial-20-units`。本目录仅存试产门控、审核和可重放证据；没有训练导出。

## 复现

首次采集命令（在仓库根目录使用既有 CPython 3.12 环境，不安装或修改依赖）：

```bash
PYTHONPATH=. .venv-df/bin/python reports/data_factory/trial-20-units/prepare.py
PYTHONPATH=. .venv-df/bin/python -u reports/data_factory/trial-20-units/run.py --live --root <新的可写Store绝对路径>
```

`run.py` 仅使用学校 provider、`deepseek-reasoner`、360 秒超时、JSON 模式并附本地 schema。最多 20 次请求，每单元一步，关闭重试与 provider 回退。最终脚本已加入 DNS 预检，解析失败会在预留调用预算前停止；首次缺少预检的失败证据仍完整保留。运行依赖学校 API 的 DNS/HTTPS 可达，以及已有本地凭据。凭据仅在内存读取，未复制配置文件。

`T*.json` 已存在时跳过该单元（包括错误结果）；超时或结构化错误保留后继续下一个单元，不重试。同一 Store 的 M3 resume / Client cache 保持原始事件，不能通过重跑刷新模型答案。全部结果已存在时脚本直接返回，防止空 Store 覆盖原归档；部分结果只允许接原 Store。验收复现使用下方离线 audit 命令。新实验需独立输出目录和 Store，并需新的调用授权；此脚本固定本批输出目录，不用于覆写本轮结果。

## 证据边界

- [inputs.json](./inputs.json) 冻结 T1–T10 原始任务及 base_revision，T11–T20 只有自然语言 task 和 base_revision，没有预期动作。元数据、切片清单、源码快照只用于可信流水线与评测，不向教师传源码或隐藏答案。
- [prepare.py](./prepare.py) 从本地标杆 Git 对象读取固定 commit；cosmic 使用已有 pinned source bundle。新增任务分别取此前十任务未使用的函数/方法，保留原始范围、完整模块 SHA256 与选中单元清单。
- [sources/](./sources/) 为评测侧原始模块快照，只解析，不 import 或执行。真实模块含动态初始化、默认参数或方法等不支持结构时，现有切片器如实保留 full fallback / L0，未人工拼造成功切片。
- [run.py](./run.py) 复用原切片器、BM25、Policy、M3Runner、scorer 和 M3Admission，不改实现或门槛。单步 gate 与 terminal 分开；成功登记问题/分解不意味着业务完成。
- 每个单元 JSON 记录真实动作、schema、Workspace gate、scorer、回放、准入拒绝与完整 M3 run。无独立业务实现及 oracle，语义 UNKNOWN 不升级为 PASS。
- `evidence-store/` 为结束后复制的 Store（SQLite 与内容寻址 artifacts），支持离线 `verify_run`。它是审核证据，不是训练数据；`raw` 只保留公开输出，不保留教师内部推理字段。
- `sandbox-dns-blocked/` 保存首次沙箱网络失败：学校域名 DNS 返回 `gaierror -3`，20 次本地预算预留均在发出 HTTP 前失败，未获得教师输出。该批不进入 20 单元教师结果或 CLOSE 统计。沙箱外 DNS 核实成功后另建 Store，真实请求仍限制 20 次。此处计数必须与真实调用预算区分。
- 4 个标杆项目仍受原污染排除表约束；逐条动作审核不能覆盖项目准入，也不执行 Primitive 晋升。正式导出默认关闭，训练行数为 0。

完整审核见上级 [REVIEW_20_UNITS_v0.1.1.md](../REVIEW_20_UNITS_v0.1.1.md)。

## 首条响应恢复

首条 HTTP 200 输出通过本地 schema 并进入原始响应缓存，但评测上下文文件名 `historical-task-without-source.py` 含有可被 `sk-...` 正则匹配的片段，随后被既有 Store 安全检查拒绝。未削弱扫描规则，仅将试产脚本中的无源码占位文件名改为 `historical_input.py`。`metadata-recovery/` 保留该次落盘失败。

`ResumePolicy` 仅在单元 ID、完整 visible 输入摘要、HTTP transport 与 school reasoning provider 全部一致时复用原响应；原 request hash 与 response sample ID 保留在 M3 evidence，核验脚本会对照缓存和事件。首条恢复没有增加 HTTP 调用，不重新采样。

离线核验：

```bash
PYTHONPATH=. .venv-df/bin/python reports/data_factory/trial-20-units/audit.py
```

此命令只重放已存储的 Workspace 事件、校验来源/响应/分数和准入拒绝，不请求教师或写训练数据。动作内容审核保存在 `reviews.json`，与不可变 Runner 原始证据中的 `pending` 区分；它不是项目级或训练导出的可信准入授权。
