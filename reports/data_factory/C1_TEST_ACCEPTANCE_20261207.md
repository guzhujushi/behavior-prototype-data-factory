# C1 测试复核（2026-12-07）

结论：本次定向回归 49 项全部通过，但 **C1 首阶段任务库验收未通过**：当前正式 Store 没有任务记录，没有可逐题验收的新增 10 题清单。机制回归和 fixture 不计合格任务；C1 保持未勾选。本次按用户“按 TODO.md 中的 C1 来进行测试”执行测试复核，未生成新任务。

## 结论总表

| 检查 | 结果 |
|---|---|
| 冷启动及协议方向回归 | 16/16，OK，23.132 秒 |
| 工程修复、恢复与生成回归 | 11/11，OK，23.740 秒 |
| 指定 d1-d2 发现命令 | 6/6，OK，0.899 秒；该目录实际仅包含 D1 Oracle 测试 |
| D1 与教师 fixture 回归 | 10/10，OK，19.079 秒 |
| D2 回归 | 6/6，OK，12.622 秒 |
| 正式 Store | primitives=12、projects=11、review=94；heads=0、ledger=0；无 tasks 频道 |
| 可证实的新增合格任务 | 0；首阶段差额 10，后续阶段差额 20/50 |
| C1 四关逐题验收 | 无新增清单可运行，不能判为通过 |

## 逐项证据

- [TODO.md](../../TODO.md) C1 原文“首阶段目标为至少 10 个合格任务”；[计划](PLAN_50_TASKS_20261129.md)“自动化校验”要求“schema 合法”“有可信接口/BCS”“有独立 Oracle 且 Oracle 本身能跑通（正例过、反例不过）”“能被加载进 Store 且可 smoke 运行”。本次没有发现可据此逐题核验的新任务清单，不能以回归测试数替代任务数。
- 对 `data/index.sqlite` 使用 SQLite URI `mode=ro` 并执行 `PRAGMA query_only=ON`，运行 `SELECT channel,count(*) FROM records GROUP BY channel` 及 heads/ledger 计数，结果见总表。比 C0 的旧库存有所增长，但新增频道记录不是新增合格任务的证据。本结论限本次正式 Store 与现有冷启动材料，不推断仓库外库存。
- [protocol_coldstart.py](../../data_factory/protocol_coldstart.py) `sample` 原文 `semantic='NOT_RUN', training_eligible=False`；`_candidates` 原文 `allow_execution=False`。[execution_v012.py](../../data_factory/adapters/execution_v012.py) `PureExecution.prepare` 原文 `pure composition linked; not independently verified`。生成或准备通过不能代替独立业务验收。
- [protocol_suite.py](../../data_factory/protocol_suite.py) `build_jobs` 原文 `frozen = definitions[entry['source_unit']]`；[C0 报告](C0_COLDSTART_DATA_AUDIT_20261206.md)已核实为冻结开发任务复用，不得计为新增任务。
- [representative_tasks_v013.json](../../configs/representative_tasks_v013.json) `expansion.status` 原文 `blocked-pending-independent-task-evidence`；`existing_semantic_tasks: 6` 是配置声明，不能代替逐题证据。

## 可复现命令

在仓库根目录执行，全部退出码 0：

```bash
.venv-df/bin/python -B -m unittest discover -s tests -p test_protocol_direction_v012.py -v
.venv-df/bin/python -B -m unittest discover -s tests -p test_p0_engineering_repairs.py -v
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
.venv-df/bin/python -B -m unittest discover -s tests -p test_d1_and_teacher_trials.py
.venv-df/bin/python -B -m unittest discover -s tests -p test_d2_pilot.py
```

最初重定向到 `/tmp/c1-*.log` 被环境以只读文件系统拒绝，三条命令尚未启动；随后直接运行并取得以上完整退出结果。未将该次启动失败计为测试失败或通过。

## 缺口清单与下一步

1. 按 C1 来源优先级建设至少 10 个新独立任务，明确唯一 ID、类别、来源及与冻结集的隔离证据。
2. 每题关联可信接口、独立 Oracle 来源及正反例、Store 加载、Runtime smoke 证据；全部通过后才计数。
3. 分别统计组合、query、recovery、纯 BIR；真实项目逆向任务缺口单列，不用简单任务掩盖。
4. 形成逐题验收清单，再供 C2a 接线使用。本次不启动 C2a/C3、真实教师调用或正式导出。

## 对 BIR/BCS 机制的改动

无。代码、协议、Validator、认证、coverage、正式配置均未修改。

## 测试改动与验证边界

测试源码与断言未改，未新增跳过或放宽断言。49 项为上述五条命令的测试项合计，不代表 49 个独立任务；教师相关输出明确为 HTTP fixture/mock，不计真实生产轨迹。本次只新增报告，未运行全量常模、-O 模及其冻结检查，不声称全量双模通过或冻结违规为零。正式导出配置仍为 false；未读取、打印或写入密钥，未将独立 Oracle 内容放入报告或教师输入。
