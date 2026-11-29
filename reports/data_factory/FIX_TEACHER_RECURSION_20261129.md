# TeacherHarness RecursionError 修复交接（未运行验收）

2026-11-29。分支：`codex/fix-teacher-harness-recursion-20261129`。依据 [修复工单](../../docs/codex-prompts-fix-recursion-error-20261129.md) 和 Muse 的 [独立验收 §D](TEST_TEACHER_HARNESS_v0.1.3.md)。没有修改冻结 Runtime、Validator、Scorer 或验收门槛；未修改 Muse 的既有测试修复和验收报告，未删除旧 Store。

工单要求“测试与验收由 Muse 做”，本会话此前也禁止测试/API。本轮因此只检查源码与既有验收脚本、修改代码/测试/文档和检查差异空白。**未执行复现、项目 import、测试、免费/付费模型调用、业务 worker、导出或训练。** 下文是可从源码确认的缺陷及后续验收方法，不将预期 traceback 或 fixture 当作真实教师证据。

## 发现的循环与错误接入

原 Harness 创建 prompt 时设置 `prompt_view.exploration.history = state.history`，两者是同一可变列表。原异常处理直接将 `failure(error)` 的 details 放进 state.history。SchemaError 的 details.actual 保存 ValidationError.instance 原对象而非快照。

独立验收的临时驱动使用 `WorkspacePolicy` 作为 Harness.producer。该策略使用关闭的 workspace_context_v012 Schema，不能接受 Harness 加入的 exploration 字段，以及 AssemblyPolicy 加入的 protocol 字段，也不返回探索协议所需的 kind envelope。因此在 HTTP 前必然先发生输入 SchemaError。

错误对象通过根输入回指 history，追加失败时形成：

```text
state.history[0].error.details.actual
  -> prompt_view.exploration.history
  -> state.history
```

之后 save → Store.commit → Store.artifact → safe.inspect 递归遍历这个环，无法落下 settled 检查点，冒出 RecursionError。外围 AssemblyPolicy 将它记录为 producer 基础设施错误。它同时解释“ledger=0”和检查点仍保留整笔 30 秒/4096 Token 预留的现象；**预留值本身不能证明模型请求实际运行了 30 秒或发生 HTTP timeout。**

以下是源码复原的预期关键帧，**不是本轮实测 traceback**：

```text
TeacherHarness.propose
  WorkspacePolicy.propose -> common.schema.validate -> SchemaError
  except: state.history.append(error.details.actual points to prompt_view)
  save -> Store.commit -> Store.artifact -> safe -> inspect -> inspect ...
RecursionError
```

当前历史报告没有完整 traceback，不能声称已动态确认原现场每一帧。新用例会用同一个原 workspace_context Schema 的真实拒绝路径（无 HTTP）触发原问题；Muse 应先在修复前快照执行该用例/聚焦驱动，保留原始 traceback，再运行修复后的验收。不要为抓原错误覆盖现有分支文件或删除证据。

## 改动

1. [teacher_harness.py](../../data_factory/teacher_harness.py)：prompt 使用 history/limits 的深复制，避免外部 producer、SchemaError.instance 或错误输出反向引用 Harness 的可变历史；失败详情和失败输出经过公共边界后序列化为独立 JSON 快照，再追加。
2. 同文件：对两个已授权的原版适配器 WorkspacePolicy/ProtocolTeacher，通过 [ExplorationClient](../../data_factory/teacher_client.py) 复用同一 Client 配置、Store、transport，转换到 teacher_exploration 输入/输出协议。只适配精确类型，保留自定义 producer 的行为。不启用原配置中关闭的网络，不改变付费拒绝或重试预算。记录 adapted_from 并纳入 fingerprint，要求新 run/sample 身份，旧历史不覆盖。
3. 同文件：异常持久化为 `teacher-model-error`；traceback_ref 指向全部栈帧的 file/line/function 序列，不保存 locals、源码行或异常 repr。仓库外路径只保留 basename。栈帧仅供本地审计，不加入教师 prompt。RecursionError 明确归为 INFRASTRUCTURE_ERROR；循环/超深错误详情无法安全投影时保留最小诊断，不能再次递归崩溃。
4. [teacher_experiment_v013.py](../../data_factory/teacher_experiment_v013.py)：provenance 使用适配完成后的实际 transport mode，不沿用被验收脚本改成模型名称的旧 mode。
5. [回归代码](../../tests/test_teacher_recursion_fix.py)：六个测试方法，覆盖原 SchemaError 回指、输入快照不可反向污染、无等待的注入超时后恢复、注入 RecursionError 的基础设施诊断、两个旧适配器的两模型 × A/F HTTP MockTransport、网络关闭保持关闭。fixture 中 DEFER 只表示一次合法 proposal，不代表业务成功。

没有提高递归深度、吞掉原始错误、绕过 Schema/权限校验、返还中断预算，或将 ModelError 代替基础设施错误。未修改 deadline 的通过标准；超时与循环是两个独立场景。

## Muse 后续验收

### 基线、聚焦与全量

先在保留的修复前快照中保存普通/-O/D1D2 基线及聚焦失败 traceback；避免 reset 当前含大量既有增量的工作区。修复后在既有 CPython 3.12 环境执行以下命令（本轮未执行）：

```bash
.venv-df/bin/python -B -m unittest tests.test_teacher_recursion_fix -v
.venv-df/bin/python -B -O -m unittest tests.test_teacher_recursion_fix -v
.venv-df/bin/python -B -m unittest discover -s tests -v
.venv-df/bin/python -B -O -m unittest discover -s tests -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
```

当前独立验收报告中的旧基线是普通/-O 各 253 项、252 pass/1 skip，D1/D2 6/6；这是 Muse 的既有结果，不是本轮修复后的计数。新增用例数与实际发现数应以未来测试日志为准。出现新失败，先保存日志和原始记录再修改。

### T1 四组合真实验收

不要直接重用原临时消融脚本：当前 run_experiment 返回一个含 rows/metrics 的对象，代表任务 ID 是 R01 等；原临时脚本把返回值当作 rows，且按 T1 筛选。原脚本也会运行全部代表场景，不符合本工单只验 T1 的范围。

建议沿用既有 [protocol_suite.run_arm](../../data_factory/protocol_suite.py)，从 `build_jobs(load_catalog())` 只取 `id == 'T1'`，并显式构造 TeacherHarness，注入授权的 ExplorationClient（或验证旧 WorkspacePolicy 适配），在每组全新 Store/run-id 上执行：

- provider 仅学校免费 qwen / deepseek-chat；不开 paid_provider_enabled，不加载付费 Key。
- 四组分别为 qwen A/F、deepseek-chat A/F；A 使用 tool_permissions=()、allow_suggestions=False，F 使用默认全部工具及建议。两组固定同一公开上下文、示例开关、契约、Oracle、Catalog、预算与独立执行权限，不将“有无示例”混为工具消融变量。
- Client 的 max_total_calls=12、max_retries=0 是 HTTP 硬总额；外层 SearchRunner 同样 max_total_calls=12。内层 Harness 的调用预算单独记录，不能把外层 12 次决策误认为至多 12 次 HTTP。token/time 同时受现有上限约束。
- `run_arm` 的 arm 可两组都用 teacher_without_example，依靠不同 run-id 和明确 A/F 配置区分；这样示例内容保持相同。显式开启本地独立执行后才能报告业务验证。
- 每组保存提案数、协议通过数、业务独立验证成功数、HTTP ledger、model_calls、known/reserved/missing tokens、耗时和全部错误栈帧。检查真实公开响应/请求哈希，而非仅比较 artifact 数量或断言不同 Store 必须不同。
- 若仍出错，从 `teacher-model-error.traceback_ref` 读取全部栈帧。报告 stage/category/error_type 与实际 HTTP 次数，不从 timeout reservation 推导真实模型耗时。

| 组合 | 本轮真实 proposal 数 | 本轮协议成功数 | 本轮业务成功数 | 状态 |
|---|---|---|---|---|
| qwen A | 未测 | 未测 | 未测 | 交 Muse 验收 |
| qwen F | 未测 | 未测 | 未测 | 交 Muse 验收 |
| deepseek-chat A | 未测 | 未测 | 未测 | 交 Muse 验收 |
| deepseek-chat F | 未测 | 未测 | 未测 | 交 Muse 验收 |

本轮回归测试数：**0（未执行）**。本轮真实模型调用数：**0**。源码修复和用例已准备，不宣称四组合通过、模型能力提升或原现场 traceback 已实测确认。暂不处理 50 题、T11 UNKNOWN 或完整 D 组消融。
