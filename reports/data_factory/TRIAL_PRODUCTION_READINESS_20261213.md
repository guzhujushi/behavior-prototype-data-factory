# C1 试生产就绪包报告（工单 09）

- 日期：2026-12-13
- 范围：只做“试生产就绪”检查与启动前计划；**本包未发任何真实教师/网络调用**，
  停在“可以开始试生产”之前；真实调用等用户指令。
- 检查器：`data_factory/trial_readiness.py::assess_readiness`（纯函数：不读 `.env`、
  不读密钥值、不发网络、不写 Store），CLI 入口 `main`。

## 结论（先行）

- 机械判定 **verdict = NO_GO**（现行 `configs/data_factory.json` +
  `configs/c1_first_batch_manifest.json`，`approved_manifests` 为空）。
- 两项未决：**network-enabled = BLOCKED**（`network_enabled=false`，须用户拍板开启）、
  **manifest-approved = PENDING_USER**（manifest digest 未批准，须用户在启动时注入）。
- 其余 5 项 PASS：manifest 有效、付费关闭、免费路由、批次预算相容、search 支出为 0。
- `training_eligible=false` 恒定；付费、训练、正式导出全部保持关闭。
- 本包未改 `configs/`、未自批 manifest、未动冻结 wire/coverage/标准/历史/保留集。

## Go/No-Go 检查表

判定规则：全部项 PASS 才 GO；任一 BLOCKED 或 PENDING_USER 即 NO_GO。
`assess_readiness` 对 `approved_manifests` 默认为空，**批准只能由用户在启动时注入，本包不自批**。

| # | 检查项（id） | 状态 | 证据 | 谁来解 |
|---|---|---|---|---|
| 1 | manifest-valid | PASS | `configs/c1_first_batch_manifest.json`：`"version":"c1-batch-v1"`，顶层键精确 {version, jobs}，10 题 ID 唯一（c1-01…c1-10），每行键精确 {id, task, base_revision, evaluator_ref}，task 均为对象且通过 `public(task)`。检查器逐项镜像 `run_batch` 校验（`teacher_batch.py::run_batch`：`if set(manifest) != {'version', 'jobs'} or manifest['version'] != 'c1-batch-v1': raise ValueError('unsupported C1 manifest')`；`if not jobs or len({r['id'] for r in jobs}) != len(jobs): raise ValueError('batch requires unique task IDs')`；每行 `set(row) != {'id', 'task', 'base_revision', 'evaluator_ref'}` 或 id/base_revision/evaluator_ref 非非空串即 `raise ValueError('invalid public manifest entry')`，随后 `public(row['task'])`） | 无需动作（运行时守卫复核） |
| 2 | manifest-approved | **PENDING_USER** | 现行 `digest(manifest)=2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc` 不在 approved_manifests（默认为空）；`run_batch` live 守卫：`digest(manifest) not in approved_manifests` 即 `raise ValueError('live run requires a current reviewed manifest and same-Store free client')`；同守卫还要求 `type(teacher) is ExplorationClient`、`teacher.mode == 'real'`、`transcripts is None`、`teacher.client.store.root == store.root` | **用户**：启动时显式批准并注入 digest（CLI `--approved-digest` 或 `run_batch(approved_manifests=...)`），并注入 mode=real 的同 Store 免费客户端 |
| 3 | network-enabled | **BLOCKED** | `configs/data_factory.json`：`"network_enabled": false`；守卫：`cfg.get('network_enabled') is not True` 即拒绝（同句 `raise ValueError('only an explicitly enabled free provider is supported')`） | **用户**：拍板开启 `network_enabled=true`（本包不许改 configs/） |
| 4 | paid-closed | PASS | `configs/data_factory.json`：`"paid_provider_enabled": false`、`"max_paid_budget": 0`；守卫：`cfg.get('paid_provider_enabled') is not False or cfg.get('max_paid_budget') != 0` 即拒绝 | 无需动作（维持现状） |
| 5 | routing-free | PASS | `routing.high_level_decomposition = "reasoning"`，`providers.reasoning.paid=false`（university，免费）；付费 provider `precision`（paid=true）未被路由；守卫：`provider = cfg['providers'][cfg['routing']['high_level_decomposition']]`，`provider.get('paid') is not False` 即拒绝 | 无需动作（维持免费路由） |
| 6 | batch-budget | PASS | `max_total_calls=20`、`timeout_seconds=360` 为正整数，`max_retries=2` 为非负整数；调用上界 = 题数 × 每题 call 上限 × (有效传输重试 + 1) = 10 × 1 × (0+1) = **10 ≤ 20**，余量 10（见“run 计划”）。已核事实：`teacher_client.py::ExplorationClient.__init__` 第 42 行 `config['max_retries'] = 0`（本轮只读核对），配置值不被教师客户端消费、不计入上界 | 无需动作（现状相容）；若某题多步回合需 >1 call，上界相应上升，**用户**拍板调 `max_total_calls` |
| 7 | search-money | PASS | 口径：批次通道禁止支出；守卫：`if search.get('max_money', 0) != 0: raise ValueError('positive spending is outside this batch lane')`；config 未配置 search 块，按守卫默认 0 计 | 无需动作；启动时 `--limits` 文件的 search 段须保持 `max_money=0` |

机械检查实录（`.venv-df/bin/python -m data_factory.trial_readiness --config configs/data_factory.json --manifest configs/c1_first_batch_manifest.json`，退出码 1）：

```json
{
  "items": [
    {"detail": "版本 c1-batch-v1，10 题 ID 唯一，顶层键与每行结构精确匹配、task 均为对象且通过 public(task)（run_batch 同口径校验）", "id": "manifest-valid", "status": "PASS"},
    {"detail": "manifest digest 未批准：须由用户在启动时显式批准并注入 approved_manifests；同时须注入 mode=real 的 ExplorationClient 且与运行 Store 同根。本包不自批", "id": "manifest-approved", "status": "PENDING_USER"},
    {"detail": "network_enabled=false：run_batch live 守卫要求 network_enabled is True；改 configs/ 须用户拍板，本包不修改", "id": "network-enabled", "status": "BLOCKED"},
    {"detail": "paid_provider_enabled=false 且 max_paid_budget=0，付费通道关闭", "id": "paid-closed", "status": "PASS"},
    {"detail": "routing.high_level_decomposition → “reasoning” 存在且 paid=false；付费 provider ['precision'] 未被路由", "id": "routing-free", "status": "PASS"},
    {"detail": "调用上界 = 题数 10 × 每题 call 上限 1 × (有效传输重试 0 + 1) = 10，对照 max_total_calls=20，余量 10：不超限，与“每题一次+失败隔离”计划相容（失败题记 BLOCKED、不盲目重发）；config 的 max_retries=2 被 ExplorationClient.__init__ 强制覆盖为 0，不计入上界", "id": "batch-budget", "status": "PASS"},
    {"detail": "search.max_money 口径：批次通道禁止支出；config 未配置 search 块时按守卫默认 0 计，启动时 --limits 文件的 search 段也须保持 max_money=0", "id": "search-money", "status": "PASS"}
  ],
  "job_count": 10,
  "manifest_digest": "2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc",
  "training_eligible": false,
  "verdict": "NO_GO"
}
```

## run 计划（用户拍板后执行，本包未执行）

### 每题一次

- C3 首轮口径（TODO.md C3 项）：“首轮每题执行一次，优先验证生产链路是否稳定，
  再增加教师模型和独立采样次数”。即 10 题每题 1 次 run，不做多采样。

### 预算预留与调用上界

- 公式：**调用上界 = 题数 × 每题 call 上限 × (有效传输重试 + 1)** = 10 × 1 × (0+1) = **10**，
  对照 `max_total_calls=20`：余量 10。
- 已核事实：`teacher_client.py::ExplorationClient.__init__`（第 42 行）
  `config['max_retries'] = 0`，教师客户端不发生传输层重试；configs 的 `max_retries=2`
  只被检查器按非负整数校验，不计入上界（本轮已只读核对该强制段；原报告
  “teacher_client 不在允许读集”表述不准确，在此更正）。
- 每题 call 上限按“每题一次”基线取 1（`CALLS_PER_JOB=1`，
  `data_factory/trial_readiness.py` 模块常量，属本就绪包的计划值，非配置）。
  若某题多步回合需要 >1 次教师 call，上界相应上升，须用户拍板调 `max_total_calls`
  （改 configs/ 须用户决定）。
- 单题超时 `timeout_seconds=360`（学校免费教师默认超时）。

### 失败隔离

- `run_batch` 对每题单独 try/except：失败题记 `status='BLOCKED'`、
  `business_verified=False`、`error_type` + `category`
  （`'INFRASTRUCTURE_ERROR' if isinstance(error, OSError) else 'CONFIGURATION_BLOCKED'`，
  `teacher_batch.py::run_batch`），不阻塞其他题，异常值不入 Store（隐私注释：
  “Keep exception values private”）。
- 失败不盲目重发：失败题不在同批次内重跑；是否补跑由失败分类后决定（见下）。
- 批次级串行锁：`fcntl.flock`（`teacher-batch-<digest(run_id)>.lock`），
  Harness 另限所有 Store 用户（`run_batch` 源码注释）。

### checkpoint 对账

- 批次输入登记：`store.append('raw', 'teacher-batch-input:' + digest(run_id), ...)`，
  带 `batch_signature`（含 manifest、search、harness_limits、allow_execution、
  provenance、教师指纹、代码版本）。
- 每题一行：ref = `'teacher-batch-job:' + digest([batch_signature, batch_key, row['id']])`，
  含 `checkpoint_ref`、`business_verified`、`result_ref`。
- 恢复对账：同 `run_id` 重跑时，已存在行直接复用；带 `checkpoint_ref` 的行经
  `audit_checkpoint` 审计（`teacher_batch.py::run_batch`）；已完成题不重做。

### 429/限流与额度风险、暂停恢复口径

- 已核事实：路由目标为 `reasoning`（university，免费）；传输重试强制 0
  （`teacher_client.py:42` `config['max_retries'] = 0`，本轮只读核对），
  批次调用上界即 10 次（每题一次）；`timeout_seconds=360`。
- 429/超时行为：传输层不盲目重试（有效重试 0），该题失败隔离
  （`run_batch` 每题 try/except 记 `status='BLOCKED'`），不阻塞其他题、
  同 `run_id` 恢复时 checkpoint 对账跳过已完成题。学校免费通道的具体
  限流阈值**未证实**，不编造数字；集中 10 题、量级 10 次调用存在触发
  限流（429）或耗尽当日额度的风险。
- 暂停恢复口径：遇 429/限流/额度不足 → 暂停批次，**不盲目重发**；
  恢复后以**同一 `run_id`** 续跑，checkpoint 对账自动跳过已完成题；
  额度确认由用户在启动前完成（见拍板清单）。

### C2a/C3 同批证据复用清单与缺项补跑规则

- 依据 2026-12-08 决议（用户批准，TODO.md C2a 项）：“C2a 真实 10 题验收与 C3 可在
  满足双方证据要求时复用同一批真实运行结果，避免无意义重复消耗模型额度；复用须
  逐项核对两边证据清单，缺项补跑、不凑数。C2a 消费 C1 的版本化任务 manifest。”
- C3 侧证据清单（逐项核对基准，TODO.md C3 项）：
  1. 实际模型响应及可见上下文
  2. Primitive 检索和绑定
  3. 推理动作和 Workspace 状态
  4. Validator 反馈
  5. 独立 Oracle
  6. 失败和恢复过程
  7. Token/调用次数和预算
  8. 终局及可重放证据
- C2a 侧要求（TODO.md C2a 项）：显式免费教师配置、统一批次预算、恢复、失败隔离、
  持久证据汇总；先 fixture 后真实 10 题各一次验收；独立 Oracle 隔离、正式导出关闭；
  消费 C1 版本化任务 manifest。
- 缺项补跑规则：两边清单逐项核对，仅缺项补跑；补跑题明确标注为补跑，
  不得用 fixture/离线记录充数（“Mock、fixture、生成记录或回归测试数量”
  不计入真实证据，TODO.md C1 项）。
- 失败分类口径（TODO.md C3 项）：区分模型错误、协议错误、配置阻塞、Validator
  能力不足和业务验证失败；**不得将基础设施或配置阻塞直接作为模型负样本**。

## 启动前用户须拍板清单

1. **开启 network**：`configs/data_factory.json` 的 `network_enabled` 改为 `true`
   （用户决定；本包未改）。
2. **批准 manifest**：用户显式批准 C1 manifest 并在启动时注入 digest
   （现行 `2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc`）；
   注入方式：`--approved-digest` 或 `run_batch(approved_manifests=...)`；本包不自批。
3. **免费额度确认**：确认学校免费通道额度足以覆盖量级 10 次调用（每题一次）
   （具体额度未证实，需用户核实）。
4. （条件项）**调用预算确认**：有效传输重试已核实为 0，调用上界 10 ≤
   `max_total_calls=20`（余量 10）；configs 的 `max_retries` 被 `ExplorationClient`
   强制覆盖为 0、不生效；若某题多步回合需 >1 call，用户拍板调 `max_total_calls`。

## 声明

- **本包未发任何真实教师/网络调用**；真实调用等用户指令。
- 批次结果恒 `training_eligible=false`（`run_batch` 返回固定值）；**正式导出保持关闭**。
- 付费关闭（`paid_provider_enabled=false`、`max_paid_budget=0`、免费路由）。
- 本包未改 `configs/`、未自批 manifest、未动冻结 wire/coverage/标准/历史/保留集。
- 未证实事项一律标注“未证实”，不编造额度数字。

## 改动清单

- 新增 `data_factory/trial_readiness.py`：`assess_readiness(config, manifest, *, approved_manifests=()) -> dict`
  与 `main(argv=None) -> int`；纯函数检查（7 项），结果 5 个固定键
  （verdict/items/manifest_digest/job_count/training_eligible）；digest 与
  `run_batch` 同源（`data_factory.common.schema.digest`，sha256 over canonical JSON）。
  manifest-valid 逐项镜像 `run_batch` 校验：顶层键精确 {version, jobs}、每行键精确
  {id, task, base_revision, evaluator_ref}、task 为 dict 且通过 `teacher_tools.public`
  （拒绝 oracle/密钥类字段）；batch-budget 上界按有效传输重试 0 计
  （`ExplorationClient.__init__` 强制 `max_retries=0`，teacher_client.py:42 只读核对）。
- 新增 `tests/test_trial_readiness.py`：16 用例（见下）。
- 新增本报告 `reports/data_factory/TRIAL_PRODUCTION_READINESS_20261213.md`。
- 未改任何既有文件；`configs/` 零改动。

## 对 BIR/BCS 机制的改动

- **无**。本包只新增只读检查模块，不改 teacher_batch / TeacherHarness /
  AssemblyPolicy / SearchRunner / scorer / validator / wire / coverage / 冻结协议。

## 测试改动清单

- 新增 `tests/test_trial_readiness.py`，16 用例全绿：
  `.venv-df/bin/python -m unittest tests.test_trial_readiness -v` →
  `Ran 16 tests ... OK`（2026-12-13 fix 轮，本机实测）。
  覆盖：现行 config+manifest → NO_GO（network=BLOCKED、approved=PENDING_USER、
  paid=PASS）；全绿 config+已批准 digest → GO；付费 provider 被路由 → NO_GO；
  `max_paid_budget>0` → NO_GO；manifest 版本错 / ID 重复 → NO_GO；
  调用上界超限（`max_total_calls=5`）→ batch-budget BLOCKED（detail 断言
  “上界 10 超过 max_total_calls=5”）；
  函数不修改入参；`main` 对现行配置返回 1 且输出不含密钥类字段值
  （以探针值注入 `api_key_env`/`model_env` 验证不泄漏）；`main` 默认不 GO；
  `main` 在用户注入 `--approved-digest` 且全绿时返回 0/GO。
- fix 轮新增 4 用例：manifest 额外顶层键（`unexpected=1`）→ NO_GO 且
  manifest-valid=BLOCKED（全绿配置 + 注入坏 manifest 的 digest）；
  task 非对象（`"not-an-object"`）→ NO_GO 且 BLOCKED；
  task 含私有字段 `oracle_cases` → NO_GO 且 BLOCKED（public 同口径拒绝）；
  batch-budget detail 断言含有效传输重试 0、上界 = 10、余量 10 与
  max_retries 被强制覆盖为 0 的注明。
- 未跳过、未放宽任何既有测试（原 12 用例既有断言全部保留）。
- 按本单约束未跑全量双模/D1/D2（验收窗口按 verify.md 执行）。

## 更正记录（2026-12-13 fix 轮）

- 本轮验收 FAIL（ds，2026-12-13 22:09）：两个阻断在本单允许的三个文件内就地修复，
  未改其他文件、未做 git 操作、`configs/` 零改动。
- 阻断 1：`_check_manifest_valid` 未镜像 `run_batch` 校验（顶层键未要求精确
  {version, jobs}、task 未要求 dict、未调 `public(task)`），坏 manifest 仍判 GO
  （ds 复现：`unexpected=1` → GO；`jobs[0].task="not-an-object"` → GO）。
  修复后同口径（全绿配置 + 注入坏 manifest 的 digest）下，上述两例及
  `oracle_cases` 例均 NO_GO 且 manifest-valid=BLOCKED（本轮本机实测）。
- 阻断 2：预算/重试语义与真实消费不一致。已核事实：
  `teacher_client.py::ExplorationClient.__init__` 第 42 行
  `config['max_retries'] = 0`（本轮只读核对）。检查器上界改为
  题数 × 每题 call 上限 × (有效传输重试 0 + 1) = 10，对照
  `max_total_calls=20` 余量 10；代码 detail 与本报告全部位置的
  “语义未证实/最坏 30”、“20（含传输重试）/10–20 次”、“teacher_client
  不在允许读集”表述已删除或改写；JSON 示例用修复后 `main` 实测输出重生成
  （退出码 1、verdict=NO_GO、manifest_digest=2b33f9da1de3d6683c1697aad85b79f05d1c133c811efe1af7cccc9bd94a5ebc
  不变）。
- 验收已确认通过项未动：现行配置 NO_GO（network BLOCKED、
  manifest-approved PENDING_USER、其余 PASS）、全绿 GO、付费路由/正预算 NO_GO、
  输出无密钥、`training_eligible=false`、不自批、不改 `configs/`。
