# 门1：逐候选契约、Provider 与研究复用补证（2026-12-08）

结论：12 个候选新增 **5,778/5,778 有界检查通过**，4 个新自编研究消费流程通过，逐个替换候选的 12 个负对照全部检出。证据补充完成不等于晋升完成：**Candidate=12、Verified=0、Reusable=0；门1仍未完成。** 根目录待办引用的晋升定稿仍缺失；完整用途、契约/异常/效果、独立复用和受信 Provider 是否达到定稿要求尚未证实，不能自造标准或以测试数量授予资格。

本轮不改变门3已完成的结果，不产生正式准入/安装，不建立 C1 任务、不执行教师或正式导出。

## 1. 结论总表

| 项 | 新结果 | 资格边界 |
|---|---|---|
| 身份与源码 | 12/12 从原 batch 的 repo/commit/path/git_blob/SHA 复核后抽取 | 原始 Candidate、历史提案不改写 |
| 契约/异常/效果 | 5,778 项检查；参数不变、全局绑定不变；日期解析记录 open=3 | 有界结果，不是全异常/资源/全域效果证明 |
| Provider | 12 份源/切片/依赖/环境/调用域/失效条件补充 | 研究入口，未发布生产 ABI/域适配器，未写 catalog 或安装库 |
| 复用 | 4 新流程真实调用12候选；12/12 常量 None 替换检出 | 自编研究消费者，非已有外部部署；不擅定满足独立复用要求 |
| 许可 | 原许可/版权引用与本地研究用途逐候选保留 | 未作训练/再分发用途审定；不是 allowed artifact |
| 污染 | 沿用现行用户决定的有界证据+缺口披露 | 已满足项不重复要求无界清洁；缺失原 revision 继续披露 |
| 晋升 | 无新增 primitive_promotions 写入；Verified=0、Reusable=0 | Reusable 与 G4/安装严格分开 |
| 全量双模/D1/D2 | 常模558、-O558均通过；D1 10/10、D2 6/6通过 | 完整双模含冻结检查0违规 |

## 2. 实际复现与身份

[verify_candidates.py](gate1-qualification-20261208/verify_candidates.py) `main` 原文 `source hash mismatch`：先用既有 `checked_source` 复核 Git blob 和批次 SHA，再用 `inventory` 选择唯一 symbol、按原 slice ranges 拼接依赖闭包；没有整体执行第三方四模块。本轮只读 Store 复核12份记录摘要不变、仍全为Candidate，见 [store-readonly-check.json](gate1-qualification-20261208/store-readonly-check.json)；身份表见 [原 inventory](gate1-evidence-20261208/inventory.json)，每个补充文件保留 candidate_id、candidate_record_sha256、source_refs、source_file、source_symbol、source_line、source_quote。

执行使用 `bwrap --unshare-all --clearenv`，只挂载只读源码工作目录及系统 Python/stdlib，禁网、不挂载宿主仓库和凭证，超时60秒。最初受宿主工具沙箱限制无法建立 NETLINK_ROUTE，12 项均没有运行，详见 [sandbox-denied.json](gate1-qualification-20261208/sandbox-denied.json)；获工具权限后仍在同样的 bwrap 隔离内重跑，12 个进程退出0。不能把初次进程失败算成候选行为失败或通过。

在仓库根使用 `.venv-df/bin/python` 执行以下命令；scratch 可选其他显式可写绝对目录。主仓库不导入/运行第三方 source，运行发生在 bwrap 的 `/work`：

```sh
PYTHONPATH=. .venv-df/bin/python reports/data_factory/gate1-qualification-20261208/verify_candidates.py \
  --batch reports/data_factory/a2-candidate-production-20261206/batch.json \
  --output reports/data_factory/gate1-qualification-20261208/execution.json \
  --scratch /tmp/vscode-agent-codex-sandbox-KBojcg/gate1-qualification \
  --reuse-output reports/data_factory/gate1-qualification-20261208/reuse-execution.json
```

## 3. 逐候选行为及不能外推的结论

[probe.py](gate1-qualification-20261208/probe.py) `check` 原文 `type(value) is type(expected) and value == expected`；预期计算不调用候选。原 A2 的72个固定用例没有复制进新 probe。数学网格用排序中位值、模运算、日期 ordinal 等独立计算；URL 用显式预期字符串/分量组合，不调用被测函数产生期望。新检查可能覆盖与历史用例相同的语义类别，不声称用例信息完全无交集。

| 原符号 | 新检查数 | 本轮受限覆盖与缺口 |
|---|---:|---|
| strip_syntax | 15 | import词法、重复关键词、占位串碰撞；不等同 Python 解析器 |
| normalize_from_import_string | 14 | 模块/成员组合与空串；不证明任意空白或所有 Python 语法 |
| bound | 1,356 | 显式 m<=M 整数网格；空默认范围 IndexError；不证明任意大整数资源上界 |
| wrap | 2,244 | 正宽度、至多十周期网格及闭区间端点；非法零/负宽度不执行，不写已支持 |
| absolute_url | 12 | 相对/绝对路径、异常；未覆盖全部 RFC URL |
| prepend_www | 8 | scheme/host、异常；不保证 URL 安全性/所有 userinfo 形式 |
| is_insecure_scheme | 53 | 7x7 scheme表及消费场景；大小写精确，不是通用安全策略 |
| update_scheme | 26 | 24形态/force组合、异常；未覆盖全部 scheme/path/query/fragment 交互 |
| url_equal | 386 | 6个分量差异×64个开关、异常；不等于语义等价/默认端口归一化 |
| url_concat | 20 | 两个位置参数、默认 allow_fragments；不扩到任意 *parts/**kwargs |
| diff_day | 1,605 | 40x40日期网格、非法日期及新消费；非完整字符串/时区语义 |
| get_q_date | 39 | 年份×季度、域外 KeyError；原函数不验证有效日历年份 |

逐项原文和实际 observed errors/effects 见独立的 [contract-errors-effects.json](gate1-qualification-20261208/contract-errors-effects.json)，原始结果见 [execution.json](gate1-qualification-20261208/execution.json)。例如原 `get_q_date` 的 `dt[str(quarter)]` 对季度0/5/-1实际观测 KeyError；原 `wrap` 的 `while x > M:` 不被误说成会拒绝 m>=M，非法域未执行。

`check` 对每次调用保存 immutable arguments snapshot 和 `f.__globals__` 绑定身份快照，均不变；`audit` 只记录 CPython 的 open/socket/subprocess/os相关事件名，不保存潜在敏感参数。只有 diff_day 首次日期解析有3次open，其余所列事件为0。**全局绑定不变不证明所引用对象内部无变化，有限审计不证明所有底层效果。** 没有把这些观测自动转成完整 errors/effects=[] 契约。

## 4. Provider、许可、污染各自成文

[provider.json](gate1-qualification-20261208/provider.json) 12份研究 Provider 证据逐个记录源/切片摘要、实际最小依赖、CPython版本、probe摘要、受限位置参数形态及失效条件。`url_concat` 原始变参接口只以两个位置参数研究调用，不假装已经存在生产适配器。无安装库、catalog/provider/pins 修改；这不是正式 Provider PASS 或完整 ABI 认证。

[license-use.json](gate1-qualification-20261208/license-use.json) 继续绑定4份原许可与版权保留义务，状态 REVIEW_REQUIRED，范围只记本地研究验证；没有把原文保留等同用途许可审定，不评定训练与再分发用途。

污染沿用 [contamination.json](gate1-evidence-20261208/contamination.json) 与 [TODO](../../TODO.md) 门1原文“该项按此标准计为已满足”；用户接受的有界结果不被本轮撤销。`primitive_ingest._verified_evidence_problem` 仍要求 `status == "clean"`：本轮不把有界清除伪造成没有限制的 clean artifact，也没有改生产标准。取得定稿后须保留已批准缺口、明确 artifact 表达，再晋升。

## 5. 复用与负对照

[reuse_consumers.py](gate1-qualification-20261208/reuse_consumers.py) 含4个新自编消费者：

- `import_inventory`：批量 import 预览及索引字段，调用两个解析候选。
- `instrument_panel`：批量指令夹取与方位显示，调用两个数值候选。
- `period_report`：生成四季度报告日期与相对起始天数，串联两个日期候选。
- `media_links`：相对资源解析、显示链接、scheme更新、分段路径及同资产判断，调用六个URL候选。

`evaluate` 有独立写定的结构化预期；不是重命名单函数原用例。主入口原文 `changed[name]=lambda *a,**k: None`：逐个替换依赖使结果不符或抛错，12个变异全部检出。逐候选身份与限制见 [independent-reuse.json](gate1-qualification-20261208/independent-reuse.json)，日志见 [reuse-execution.json](gate1-qualification-20261208/reuse-execution.json)。这是有限研究复用，**不称为外部生产部署、第三方独立审计或已经满足缺失定稿的 Reusable 要求**；也不计C1合格任务。

## 6. 缺口与下一步

1. 提供或定位 `semantic-kernel-promotion-criteria-20261202.md` 定稿；[TODO](../../TODO.md) A2写“B7已定稿”，B7项仍写“草稿按用户决定8/9修订定稿”，仓库无该文件，本轮不能决定哪一份缺失内容算定稿。已在会话请求路径，继续保留等待。
2. 按定稿逐项核对本地研究/训练/再分发用途；明确完整异常/效果与资源边界、受限Provider门禁及独立复用验收要求。现有有限证据不得升级为全域证明。
3. 如须补域适配器或晋升器有界污染表达，先据定稿确定真实结构，再实现并回归；保持candidate不可变、逐级计数和正式准入分离。
4. 对全部达标者按现有 promote 的 Candidate→Verified→Reusable 逐级写证据和authority；失败/未知保留原级，不用“Reusable”代替用户 G4 章。

## 7. 对 BIR/BCS 机制的改动

无。生产代码、wire/schema、Validator、coverage、安装/认证机制、正式配置和历史卷宗均未修改。新增均是本项的可复现报告脚本、JSON证据和报告，没有改写历史报告结论；[此前报告](GATE1_PROMOTION_EVIDENCE_20261208.md) 只追加本次补证索引。

## 8. 测试改动及全量验收

未新增/修改/删除 tests 内用例，未跳过或放宽既有断言。新增报告复现脚本及5778项有限检查、四研究流程和12变异，均如实单列；不把它们加入项目全量数量或当作正式任务。| 检查 | 实际结果 |
|---|---|
| full-normal | 558 项，1071.583 秒，OK (skipped=1)，退出0 |
| full-optimized | 558 项，1082.498 秒，OK (skipped=1)，退出0 |
| d1 | 10 项，33.467 秒，OK，退出0 |
| d2 | 6 项，16.645 秒，OK，退出0 |
| d1-d2 | 6 项，0.964 秒，OK，退出0 |

全量数量保持558，唯一跳过仍为DF_T21；完整双模含冻结检查，0违规，未中断，不用过期 verify_release。结果见 [verification-results.json](gate1-qualification-20261208/verification-results.json)，原始日志见 [checks/](gate1-qualification-20261208/checks/)。
