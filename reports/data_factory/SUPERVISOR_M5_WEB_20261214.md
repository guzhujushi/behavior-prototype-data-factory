# M5 Supervisor 轻量操作员 Web UI —— 第九轮收窄 fix 报告

- 报告日期：2026-12-17（M5 工单首跑 2026-12-14 实现超时 rc=124，代码/测试落地未提交；第一轮收尾 fix 于 2026-12-17 完成，即本文件旧 87 行版本；第二轮/第三轮 fix 窗口均被打断，见「二、过程记录」；第五/六轮记录见「十三」、第七/八/九轮记录见「十四」；本轮（第九轮）只把本报告更新为与代码、测试实际状态一致（模块 908 行、测试 711 行 / 29 项）；文件名按工单沿用 20261214）
- 基线：HEAD `ed2dd89`（feat: supervisor M4 …）。M5 工单三文件均未跟踪、未提交：`data_factory/supervisor_web.py`（908 行）、`tests/test_supervisor_web.py`（711 行 / 29 项）、本报告。（仓库另有未跟踪文件 `docs/ARA-R-proposal-20261217.md`，属其他工单，不在本轮范围。）
- 改动范围：本轮（第九轮）只改本报告（数字与行号引用对齐模块 908 行、测试 711 行 / 29 项实际状态）；模块与测试零改动；跨轮累计改动见「一、改动清单」（第五/六轮见「十三」、第七/八轮见「十四」）。

## 结论（先行）

M5 轻量操作员 Web UI（`data_factory/supervisor_web.py`，908 行）与配套测试（`tests/test_supervisor_web.py`，711 行 / 29 项）已可用：六页 Jinja2 服务端渲染（autoescape 全开）+ 标准库 `http.server`，默认仅绑定 loopback（含 IPv6 `::1`），模拟记录带可见 simulated 徽标，签批为逐项确认的人工入口、未接线时 501 且无任何晋升副作用。首轮 ds FAIL 两阻断（timeline/budget 丢逐条 simulated 标注且 Store timeline 映射丢 `source`；`/inbox` 不认真实 M3 `execute_action` 回执字段）与 `::1` 绑定 gaierror 附加项，模块修复均已落地生效，并有累计 8 项回归测试钉住（21 → 29 项：第三轮 4 项、第六轮 2 项、第八轮 2 项，名单见一.1 与十一）。

数字如实：全量收集 945 项（M5 前 916 + M5 29）；全量双模待本轮（第九轮）验收实测、不预写结果——第六轮验收实测（全量双模各 943 OK skipped=1、定向 27 双模 OK、D1/D2 6 OK）为历史，如实保留于十；本轮（第九轮）定向 29 项 OK（协调者实测；2 项回归为第八轮落地、该轮窗口实现超时，见十四）。**对 BIR/BCS 机制的改动：无**。

## 一、改动清单（跨轮累计）

1. `tests/test_supervisor_web.py`（525 → 526 → 627 → 711 行，21 → 25 → 27 → 29 项）：
   - 第一轮收尾 fix（仅 fixture 数据，共 2 处）：`_review_data()` cand-alpha 改为显式 `refs=['ref-cand-alpha-a', INJECT]`；`_budget_data()` tokens 行 `unit` 改为 `f'tokens {INJECT}'`。
   - 第三轮 fix（新增 4 项回归测试）：`test_inbox_complete_m3_receipt_only`、`test_timeline_and_budget_per_row_simulated_badges`、`test_serve_binds_ipv6_loopback`、`test_store_timeline_passes_source_and_renders_simulated_badge`。
   - 第六轮 fix（新增 2 项只读契约回归测试）：`test_store_empty_index_sqlite_untouched`、`test_store_index_bytes_unchanged_after_reads`，25 → 27 项。
   - 第八轮 fix（新增 2 项回归测试）：`test_signoff_confirm_false_not_counted`、`test_store_backed_data_fn_relative_path`，27 → 29 项（627 → 711 行）。
   - 本轮（第九轮）：零改动。
2. `data_factory/supervisor_web.py`（751 → 877 → 908 行；第二轮、第六轮、第七轮 fix 改过；本轮（第九轮）零改动）：
   - （第二轮 fix）`_prep_inbox` 改写为识别 M3 `execute_action` 回执字段，旧 decision 形状兼容映射（见 三.1）。
   - （第二轮 fix）新增逐条模拟判定 `_is_simulated()` 与逐条 simulated 徽标（overview/review/inbox/budget/timeline/签批回执行）；`_make_store_data_fn` timeline 映射补 `source` 透传（见 三.2）。
   - （第二轮 fix）新增 `_Loopback6HTTPServer` 支持 `serve()` 绑定 `::1`（AF_INET6，见 三.3）。
   - （第六轮 fix）新增 `_ReadOnlyStore`（799 行）只读适配，`_make_store_data_fn`（824 行）改走 sqlite3 `mode=ro` 只读连接（删 `Store` 导入、加 `sqlite3`），877 → 908 行（见十三）。
   - （第七轮 fix，三处同行替换、行数不变仍 908 行）`:731` 签批解析仅当 confirm 值精确等于 `'confirm'` 才计入（修第六轮 ds FAIL 的 confirm=false 阻断）；`:810` `Path(index_path).expanduser().resolve()`（修第六轮 ds FAIL 的相对 `--store` 路径阻断）；`:880` `main` 签名补 `-> int`（见十四）。
3. `reports/data_factory/SUPERVISOR_M5_WEB_20261214.md`：本报告。第一轮收尾 fix 新建旧 87 行版本；第四至九轮均就地更新（本轮为第九轮）为与实际一致（本文件无已提交版本，就地更新，不追加“更正记录”）。

## 二、过程记录（首轮 ds FAIL → 第四轮收尾；第五至九轮见十三、十四）

- 首跑 2026-12-14：工单实现超时 rc=124，模块（751 行）与测试（525 行 / 21 项）落地未提交。
- 第一轮收尾 fix 2026-12-17（完成）：补 2 处 fixture 转义探针（根因与修法见第五节）；定向 21 项常模与 -O 双模全绿；产出本报告旧 87 行版本。
- 首轮 ds verify 2026-12-17 08:10：FAIL，两阻断 + 一附加：
  1. （阻断）timeline/budget 页丢逐条 simulated 标注，且 Store timeline 映射（`_make_store_data_fn`）丢 `source` 字段——模拟记录与真实记录在页面上不可区分，违反模块顶层承诺（模块 docstring “simulated records carry a visible ``simulated`` badge”，`data_factory/supervisor_web.py` 15–16 行）；
  2. （阻断）`/inbox` 只认旧 decision 形状，不认真实 M3 `execute_action` 回执字段；
  3. （附加）`::1` 绑定 gaierror：标准库 `HTTPServer` 仅 IPv4，`serve()` 无 IPv6 loopback 分支。
- 第二轮 fix 2026-12-17（模块修复落地生效；窗口实现超时，报告未更新）：修上述三项，修法详见第三节。
- 第三轮 fix（2026-12-17 09:54 启动，10:43 主机断电，被打断）：补上节 4 项回归测试钉住两阻断（21 → 25 项，526 → 627 行）；断电打断窗口，报告未更新（仍为旧 87 行版本）。
- 协调者 2026-12-17 12:19 实测：回归测试已落地；定向 25 项常模与 -O 均 OK；模块 877 行、测试 627 行；仅报告未更新。
- 第四轮：只更新本报告（旧 87 行版本 → 133 行版本）至与实际一致；模块与测试零改动；全量复测待验收（第五至九轮记录见十三、十四）。

## 三、首轮 ds FAIL 两阻断与 ::1 附加项的修法（为什么这么改）

### 三.1 `/inbox` 识别真实 M3 回执字段

- 字段名以 M3 `execute_action` 回执为准；模块 docstring 固定契约（`data_factory/supervisor_web.py` 38–44 行）：“inbox: ``decisions`` [M3 ``execute_action`` receipt: action_kind, decision, source, result, reasons (list of digest summary dicts), reason (digest summary dict), annotations, training_eligible; the legacy decision shape (decision_id/topic/context/options/status/created_at) is normalized into the same columns …]”。
- `_prep_inbox`（450 行）按新字段名取值，旧形状经 `_inbox_field(item, <新>, <旧>)`（371 行）兼容回退：`action_kind`→`topic`/`title`、`decision_id`→`id`、`decision`→`status`、`result`→`context`、`reasons`→`options`（源码：`_inbox_field(item, 'action_kind', 'topic', 'title')`、`_inbox_field(item, 'decision_id', 'id')`、`_inbox_field(item, 'decision', 'status')`、`_inbox_field(item, 'result', 'context')`、`_inbox_field(item, 'reasons', 'options')`）；`decision_id`/`id` 拼在「动作/主题」列前缀，`created_at` 独立成列、缺失留空。
- 行数据补 `source` 与逐条 `'simulated': _is_simulated(item)`；页面模板表头（203 行）：动作/主题｜决策/状态｜来源｜结果/上下文｜原因/选项｜reason 摘要｜标注｜training_eligible｜时间。
- 回归钉住：`test_inbox_complete_m3_receipt_only`（测试文件 271 行）以 `{'simulated': True, 'decisions': [_m3_receipt()]}` 渲染，断言无「未核实」字样、`ESCALATE_HUMAN` / `deterministic_tool` 上页、恰好 1 个 simulated 徽标、`result.evidence_refs` 里的 INJECT 被转义。

### 三.2 timeline/budget 逐条 simulated + Store timeline source 透传

- 新增统一逐条判定 `_is_simulated()`（304 行）：“an explicit ``simulated`` flag or ``source == 'simulated'``”（源码：`return bool(item.get('simulated')) or item.get('source') == 'simulated'`），六个 prep 的逐行数据均带 `'simulated': _is_simulated(item)`；模板在 budget 行（246 行）、timeline 行（260 行）、overview 事件行（173 行，同列渲染 `{{ r.source }}`）等处加逐条 `{% if r.simulated %}<span class="badge">simulated</span>{% endif %}`。
- `_make_store_data_fn`（824 行）timeline 映射补 `'source': event.get('source')`（源码：`steps = [{'ts': event.get('timestamp'), 'step': event.get('stage'), 'model': event.get('model'), 'status': event.get('failure_category'), 'detail': event.get('detail'), 'source': event.get('source')} for event in load_events(store)]`），真实 Store 来源的行也能经 `_is_simulated` 逐条判定并渲染徽标。
- 回归钉住：`test_timeline_and_budget_per_row_simulated_badges`（312 行：现有 fixture → timeline 2 个徽标、budget 1 个徽标；混合数据 → 徽标只在模拟行；干净数据 → 0 徽标）与 `test_store_timeline_passes_source_and_renders_simulated_badge`（651 行：真实临时 Store，`record_event` 写 `source='simulated'` / `'deterministic'` 两条事件，`_make_store_data_fn(tmp)('timeline')['steps']` 透传 source，渲染页恰好 1 个徽标）。

### 三.3 `::1` 绑定 gaierror

- 新增 `_Loopback6HTTPServer(HTTPServer)`（772 行，`address_family = socket.AF_INET6`）；`serve()`（777 行）按 `if host == '::1': return _Loopback6HTTPServer((host, port), handler)` 分流。`_LOOPBACK_HOSTS` 本就含 `'::1'`，loopback-only 口径不变。
- 回归钉住：`test_serve_binds_ipv6_loopback`（556 行）真实绑定 `web.serve(host='::1', port=0, ...)` 并断言 `server.server_address[0] == '::1'`。

## 四、页面清单与数据来源对应表

| 路由 / 页面 | 渲染函数 | 数据来源（`data_fn(page)` 契约） |
|---|---|---|
| `/` 工厂总览 | `render_overview` | M1：`supervisor_events.load_events(store)` + `detect_anomalies(events)`（Store `events` channel）；`_make_store_data_fn` 只读装配（summary/anomalies/recent_events；sqlite3 mode=ro 只读连接，不建表不建目录）；recent 事件行带 `source` 与逐条 simulated 徽标 |
| `/diagnosis` AI 诊断与处理历史 | `render_diagnosis_history` | M2：`diagnose()` 诊断记录（`diagnoses` 列表：状态/根因/模型/建议/成本） |
| `/inbox` 人工决策 Inbox | `render_decision_inbox` | M3 `execute_action` 回执字段（`decisions`：action_kind/decision/source/result/reasons/reason 摘要/annotations/training_eligible/created_at）+ 旧 decision 形状兼容映射（topic/title、id、status、context、options） |
| `/review` Primitive 审核签批 | `render_primitive_review` | M4：`review_packet()` 输出（`packet`：total/by_recommendation/results/auto_promoted） |
| `/budget` 批次与预算 | `render_batch_budget` | 预算快照（`budgets`：name/used/limit/unit/status，逐条 simulated 或由 source 推导；`gates` 准入开关；数值全部由注入数据提供，只读呈现） |
| `/timeline` Workspace 时间线 | `render_workspace_timeline` | Store `events` channel（`load_events` 映射为 steps：ts/step/model/status/detail/source；逐条 simulated 徽标；Store 路径的 `source` 由 `_make_store_data_fn` 透传） |
| `POST /review/signoff` 签批回执 | `make_handler.do_POST` | 注入的 `signoff_fn(candidate_id, reviewer)` 回执原样回显；未注入 → 501 待接线页 |

Store 缺失口径：`_make_store_data_fn(None)`（或目录/`index.sqlite` 不存在）时不建文件，各页渲染“未提供 Store（--store）/ Store 不存在”note，页面显示“无数据”，不编造（有测试 `test_no_store_gives_empty_data_with_note`、`test_store_backed_data_fn_missing_store` 覆盖）。index 不可读口径（0 字节空文件 / 缺 records 表 / 损坏文件）：data_fn 捕获 `sqlite3.Error` / payload 解析 `ValueError`，返回“Store index 不可读（只读）：…”note，不崩、不编造 summary/steps、不写任何字节（测试 `test_store_empty_index_sqlite_untouched`、`test_store_index_bytes_unchanged_after_reads` 覆盖）。

## 五、第一轮收尾 fix 的失败根因与修法（2 处 fixture 转义探针）

失败项 `test_all_pages_key_fields_escaping_and_simulated_badge`（`tests/test_supervisor_web.py`，`RenderTests`）循环六页渲染，逐页断言三件事：含转义后的 INJECT 字面量 `&lt;script&gt;alert(&#34;xss&#34;)&lt;/script&gt;`、不含未转义的 `<script>alert(`、含 simulated 徽标。循环遇第一个缺 INJECT 的页即中断：

- **review 页**（工单指认的根因，属实）：`_review_data()` 里任何字段都不含 INJECT。注意：工单备选“确定性检查 detail”实测**不可行**——`_prep_review()`（`data_factory/supervisor_web.py`）渲染检查列时只拼 `{id}={status}`（`parts.append(f"{_fmt(check.get('id'))}={_fmt(check.get('status'))}")`），detail 根本不上页；真正渲染引用的是 `evidence_refs`（`'evidence': _fmt(item.get('evidence_refs'))` → 模板 `{{ r.evidence }}` 证据引用列）。故 INJECT 放进 `cand-alpha` 的 `evidence_refs`。签批 POST 处理器（`make_handler` 内 `do_POST`）只解析表单字段 `reviewer` 与 `confirm_<candidate_id>`，candidate_id 来自字段名，不读取 `evidence_refs`，签批三项测试（400/501/逐项调用次数）实测不受影响；`test_review_key_fields_and_per_candidate_controls` 断言的 `ref-cand-alpha-a` 保留，复选框计数（2）、无 `checked`、无 `confirm_all` 均不变。
- **budget 页**（修 review 后复跑暴露的同类缺口）：`_budget_data()` 同样无任何 INJECT——gates 值全是布尔（渲染为 是/否），budget 行字段均为固定字面量/None。按同一口径放进确实渲染的 `unit` 字段（`'tokens'` 字样无断言依赖；该页 `未核实` 断言仍由 used/limit/status 三个 None 字段满足）。

两处均为“把探针放进页面真实渲染的数据字段”，使转义断言真实可验；未删、未放宽任何断言，未改任何其他测试期望。

## 六、依赖标注（如实）

- **实际实现**：Jinja2 3.1.6（markupsafe 3.0.4）服务端渲染，`jinja2.Environment(autoescape=True)` 对全部动态文本转义；HTTP 层为标准库 `http.server`（`HTTPServer` + `BaseHTTPRequestHandler`，HTTP/1.1，`Cache-Control: no-store`）——工单固定签名即 `make_handler(*, data_fn, signoff_fn=None)` / `serve(*, host='127.0.0.1', port=0, data_fn, signoff_fn=None, allow_remote=False)`。
- **FastAPI 0.168.1 / uvicorn 0.57.0 已装于 `.venv-df`，但本模块未导入、未使用**（模块 import 仅：argparse/json/socket/sqlite3/sys/http.server/pathlib/urllib.parse/jinja2 + 仓库内 `supervisor_events`；`Store` 不再导入，`index.sqlite` 经 sqlite3 `mode=ro` 只读连接读取）。本报告不声称使用了 FastAPI/uvicorn。
- 无新增依赖，本次未 pip install。

## 七、网络绑定口径

- `serve()` 默认 `host='127.0.0.1'`；合法绑定集合 `_LOOPBACK_HOSTS = frozenset({'127.0.0.1', '::1', 'localhost'})`，非 loopback 主机一律 `raise ValueError`，除非调用方显式 `allow_remote=True`（测试 `test_serve_refuses_non_loopback_by_default` 以 `0.0.0.0`、`192.0.2.1` 实测）。
- `host='::1'` 经 `_Loopback6HTTPServer`（AF_INET6）真实绑定 IPv6 loopback（测试 `test_serve_binds_ipv6_loopback` 实测绑定；gaierror 修复见 三.3）。
- `main()`（880 行，签名 `def main(argv=None) -> int`）固定 `serve(host='127.0.0.1', ...)`，`--port` 默认 8765；`--store` 为可选只读 Store 目录（相对路径经 `:810` `expanduser().resolve()` 解析为绝对路径）。
- 测试内所有真实服务均绑定 loopback（127.0.0.1 或 `::1`）port 0、daemon 线程、finally 中 `shutdown()` + `server_close()`，不残留进程、不绑非 loopback。

## 八、签批逐项确认流程

- 表单每候选一个独立复选框 `name="confirm_<candidate_id>"`：**无预填**（页面不含 `checked`）、**无全选捷径**（无 `confirm_all`；断言复选框数 == 候选数）。
- 审阅人标识 `name="reviewer"`；reviewer 缺失/空白、逐项确认缺失、空 body → 400 且**零执行**（spy 调用次数为 0）。
- 注入 `signoff_fn` 时按确认项逐个调用 `signoff_fn(candidate_id, reviewer)`（多项各调一次，只勾一项只调被确认项）；回执原样回显到签批回执页。
- **未注入 `signoff_fn` → 501 待接线**，页面明示“本请求未产生任何签批或晋升副作用”。
- **candidate_id 的成员与权限校验归后端 `signoff_fn`（及其背后的 policy engine），本前端不承担**，只做逐项确认与回传。
- 模块边界（`ModuleBoundaryTests` 对模块源码断言）：不含 `primitive_ingest` / `HumanReviewer` / `TrustedProgram` / `promote(` / `configs/.env` / `os.environ`，亦不含试点函数名（`flatten`/`from_iterable`/`chain`）——即本模块不调用任何晋升入口、不构造 HumanReviewer、不读 env 文件、不发起网络/教师调用。真实晋升仅由后端正式流程执行。

## 九、前端边界与模拟口径

- **前端不承担认证授权边界**：页面 footer 明示“授权判定归后端 / policy engine，前端不承担认证授权”；本模块无任何认证逻辑。
- **模拟验证不产生真实晋升**：测试内签批全部走注入 spy（`simulated=True`）；501 路径证明无执行器时零副作用；Store 访问断言只读（记录数不变、无新文件；`mode=ro` 只读连接不建表不建目录，`index.sqlite` 字节逐字不变、0 字节空 index 保持 0 字节，index 不可读时降级 note）。
- **`training_eligible` 恒 False**：模块源码含 `training_eligible` 但无 `training_eligible=True`（`test_training_eligible_constant_is_false_in_module` 源码断言）。

## 十、验收数据（只写实测）

- ds/验收实测记录（命令自仓库根目录）：
  - 全量双模：`.venv-df/bin/python -m unittest discover -s tests` 与 `.venv-df/bin/python -O -m unittest discover -s tests` → 第六轮验收实测（历史）：**各 943 OK、skipped=1**（当时全量收集 943 项：M5 前 916 + M5 27）；本轮（第九轮）待验收实测、不预写结果（当前全量收集 945 项：M5 前 916 + M5 29；预期 skipped=1，即 DF_T21：`datasets` / pyarrow 故意未安装，预期跳过）。
  - D1/D2 → **6 OK**（第六轮 ds 实测，历史记录）。
- 第六轮定向 27 项（第六轮 fix 2026-12-17 实测，历史）：
  - `.venv-df/bin/python -m unittest tests.test_supervisor_web -v` → **OK（27/27，Ran 27 tests）**
  - `.venv-df/bin/python -O -m unittest tests.test_supervisor_web -v` → **OK（27/27，Ran 27 tests）**
- 本轮（第九轮）定向 29 项：**OK（29/29，协调者实测）**——2 项新回归为第八轮落地（第八轮窗口实现超时 rc=124，见十四）；`tests/test_supervisor_web.py` 现 711 行 / 29 项。
- 全量双模（本轮第九轮）：**待验收复测**（本轮按约束不跑全量，不预写数字）。
- D1/D2（`.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`，期望 D1 10/10、D2 6/6）：**待本轮验收复测**。
- 冻结审计（随全量套件，期望 0 违规）：**待本轮验收复测**。

## 十一、测试改动清单（瞒报 = 验收失败，如实列全）

- 改过：`tests/test_supervisor_web.py`
  - 第一轮收尾 fix：仅 2 处 fixture 数据（`_review_data()` 的 cand-alpha refs、`_budget_data()` 的 tokens 行 unit），使六页转义探针断言真实可验。
  - 第三轮 fix：新增 4 项回归测试（见一.1 所列 4 个测试名），21 → 25 项。
  - 第六轮 fix：新增 2 项只读契约回归测试（`test_store_empty_index_sqlite_untouched`、`test_store_index_bytes_unchanged_after_reads`），25 → 27 项；纯新增，未修改既有任何一项。
  - 第八轮 fix：新增 2 项回归测试（`test_signoff_confirm_false_not_counted`——签批表单值 `false` 不计入确认；`test_store_backed_data_fn_relative_path`——相对 `--store` 路径），27 → 29 项（627 → 711 行）；纯新增，未修改既有任何一项。
- 跳过：无。
- 放宽断言：无。`test_all_pages_key_fields_escaping_and_simulated_badge` 的全部断言逐字保留；原 21 项测试的期望值零改动（第三轮/第六轮/第八轮均为纯新增，未修改既有任何一项）。
- 模块改动：`data_factory/supervisor_web.py` 第二轮 fix 改过（751 → 877 行，明细见第一、三节）；第六轮 fix 改 `_make_store_data_fn` 为 sqlite3 `mode=ro` 只读适配（新增 `_ReadOnlyStore`（799 行），删 `Store` 导入、加 `sqlite3`，877 → 908 行）；第七轮 fix 三处同行替换（`:731` confirm 精确等于 `'confirm'` 才计入、`:810` `Path(index_path).expanduser().resolve()`、`:880` `main` 签名 `-> int`），行数不变仍 908 行；第八轮 fix 零模块改动；第一轮收尾 fix 零模块改动；本轮（第九轮）零模块改动。

## 十二、对 BIR/BCS 机制的改动：无

本模块只读消费 M1–M4 既有产物（events channel、诊断记录、决策回执、review_packet 结构）与预算快照，不修改 BIR v0.2 / BCS v0.1 / Primitive v0.2 任何冻结语义，不触碰 dossier 的 admitted 字段，不改 coverage 口径，不自动批准任何 Primitive。

## 十三、第五/六轮 fix 记录（2026-12-17 追加，不改历史结论）

- 第五轮（2026-12-17 13:35 启动）：impl 超时 rc=124（14:35 截止），三文件零改动（模块 877 行、测试 627 行 / 25 项、本报告 133 行），HEAD `ed2dd89` 未提交。失败根因：通读大文件耗尽时限、临 patch 时断连；第六轮起按锚点行段直接动手，禁止通读。
- 真阻断复现（协调者 2026-12-17 13:24 ds verify FAIL）：`_make_store_data_fn`（`data_factory/supervisor_web.py:799`）调 `Store(store_path)`（:807），`Store.__init__` 会 mkdir + 建表，把 0 字节 `index.sqlite` 写成 32768 字节（0 → 32768），只读契约破坏。
- 第六轮修法（第六轮窗口）：新增最小只读适配类 `_ReadOnlyStore`——构造收 index.sqlite 的 Path，`records(channel)` 用 `sqlite3.connect(f'{path.as_uri()}?mode=ro', uri=True)` 只读连接执行与 `Store.records` 相同的 SELECT（`SELECT payload FROM records WHERE channel=? ORDER BY id`），逐条 `json.loads`，try/finally 关闭连接；不 mkdir、不建表、不得可写打开。`_make_store_data_fn` 改构造 `_ReadOnlyStore(Path(store_path)/'index.sqlite')`，其余分支逻辑不动；空文件 / 缺 records 表 / 损坏文件引发的 `sqlite3.Error` 与 payload 解析 `ValueError` 在 data_fn 内捕获，降级返回「Store index 不可读（只读）：…」note，不崩、不编造 summary/steps、不写任何字节；目录 / index 不存在的既有降级保持原样。模块 import 删 `Store`、加 `sqlite3`（`socket` 原本已有）。
- 测试：新增 2 项（25 → 27），纯新增、未放宽任何既有断言；定向双模 27/27 OK（常模与 -O，第六轮实测）。
- 环境项 `/tmp/mi-pilot` 已由协调者恢复，本轮未动。

## 十四、第七/八/九轮 fix 记录（2026-12-17 追加，不改历史结论）

- 第七轮（2026-12-17）：窗口实现超时 rc=124，但模块修复落地，修第六轮 ds FAIL 两阻断 + 一处签名，均为同行替换、模块仍 908 行：
  1. 相对 `--store` 路径阻断（第六轮 ds FAIL）：`--store` 传相对路径时 `_make_store_data_fn` 无法定位 index.sqlite → `:810` 改 `self._index_path = Path(index_path).expanduser().resolve()`；
  2. confirm=false 阻断（第六轮 ds FAIL）：签批表单 confirm 值非精确 `'confirm'`（如 `false`）时也被计为有效确认 → `:731` 改为仅值精确等于 `'confirm'` 才计入（`if any(value.strip() == 'confirm' for value in fields[key])`）；
  3. `:880` `main` 签名补 `-> int`（`def main(argv=None) -> int`）。
- 第八轮（2026-12-17 18:24 impl 超时 rc=124）：2 项回归测试落地，钉住上述两阻断：`test_signoff_confirm_false_not_counted`（测试文件 517 行）、`test_store_backed_data_fn_relative_path`（测试文件 669 行）；测试 627 → 711 行、27 → 29 项，纯新增、未放宽任何既有断言；协调者实测定向 29 OK。
- 第九轮（2026-12-17，本轮）：只改本报告（数字与行号引用对齐模块 908 行、测试 711 行 / 29 项，含把 `_make_store_data_fn` 行引用由 799 改 824、测试行引用按现文件更新）；模块与测试零改动；全量双模待验收实测、不预写。

第六轮 ds FAIL 两阻断及修法（各一句）：
- 相对 `--store` 路径：相对目录未解析为绝对路径、index.sqlite 定位失败 → 第七轮 `:810` `Path(index_path).expanduser().resolve()` 修复。
- confirm=false：表单值 `false` 被误计为有效确认（false 计入）→ 第七轮 `:731` 仅精确等于 `'confirm'` 才计入修复。
