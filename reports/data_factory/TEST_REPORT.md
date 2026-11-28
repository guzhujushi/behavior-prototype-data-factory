# Data Factory 准备阶段实际验收

2026-11-28，Linux x86_64，CPython 3.12.14。

基线在任何 Data Factory 修改前运行，原有 33 项普通/-O 全部通过，固定错误注入回归结果与上轮一致。新增后共 57 项，普通/-O 均全部通过，0 失败、0 跳过。压缩包解压后的两档 57 项及 JSON/Parquet smoke 也已实际通过，解压日志见 unpacked-tests.txt、unpacked-tests-opt.txt 和 unpacked-smoke.json。日志为 baseline.txt、baseline-opt.txt、all-tests.txt、all-tests-opt.txt。命令均在源码根目录。

```bash
python -B -m unittest discover -s tests -v
python -B -O -m unittest discover -s tests -v
python -B -m tests.measure_validator
python -B -m data_factory.demo /tmp/df-demo-new --parquet
python -B -m data_factory.smoke_dataset examples/data-factory-demo/datasets-debug
```

| ID | 实测状态 | 证据范围 |
| --- | --- | --- |
| DF-T01 | PASS | 原 33 项及 measure_validator 回归，两个优化档实际重跑 |
| DF-T02 | PASS，HTTP fixture | Schema→function→JSON 回退、非法 JSON、拒答/截断、429、超时、有限重试和假密钥不落盘 |
| DF-T03 | PASS，HTTP fixture | provider 路由、调用预算、付费 opt-in 拒绝、dry-run 零网络/零目录写入 |
| DF-T04 | PASS | 独立 sample ID 两次请求、相同 ID 重放、重启 Store 后恢复 |
| DF-T05 | PASS | query 变更传入官方 GitHub API fixture，固定 save 工具拒绝 path/approved，多次保存去重 |
| DF-T06 | PASS | 高星但测试/许可未知仍 pending，审核追加事件保留原记录 |
| DF-T07 | PASS，已提供 lineage | Fork/镜像、clone、family 连通分组，排除整组、秘密隔离和许可不明阻止准入；自动污染表核验待办 |
| DF-T08 | PASS | ast 全跨度和装饰器信息，方法/闭包 L0-only，未选单元保留 |
| DF-T09 | PASS，真实 validator | 原版内核正常目标 PASS，旧 revision/越界/义务改动拒绝，悬空引用 FAIL，基线未改 |
| DF-T10 | PASS，真实 validator | unsupported 保留 UNKNOWN，字符串 cond/未知 op FAIL |
| DF-T11 | PASS | 默认精确输入域 UNKNOWN，可信 fixture 才打开；保留原 provenance 和 final gate |
| DF-T12 | PASS，真实差分 | fallback -3→-4 的局部 PASS、Oracle FAIL 分别记录 |
| DF-T13 | PASS，真实差分 | 原始两个函数 fixture lowering/oracle；模拟超时返回 TIMEOUT，不标成功 |
| DF-T14 | PASS | L0/L1、同能力 reuse、同名异义 FAIL、无 provider/未知外部效果 UNKNOWN、catalog 未变 |
| DF-T15 | PASS | 教师 Verified 字段拒绝、provider 版本不兼容拒绝、只写 Candidate |
| DF-T16 | PASS，Mock | 一步 replay、事件与可读报告；隐藏答案未进入 visible，禁止训练导出 |
| DF-T17 | PASS，仅 Mock contract | 新 UNKNOWN 的合法分解可保留；删除义务 FAIL；真实 M3 未验收 |
| DF-T18 | PASS，仅 Mock contract | 共享起点、独立候选、重复拒绝、预算不返还；终局始终 UNKNOWN |
| DF-T19 | PASS | 空分母 null、未运行概率/标签未知，未以少义务或便宜成本放行硬错误 |
| DF-T20 | PASS，固定比较 fixture | 已执行正确优先于便宜错误；未探索不作负例、不同状态不可比 |
| DF-T21 | PASS，实际库读回 | JSONL/Parquet 实际导出并用 datasets 读回，字段/manifest/hash/group 检查；Mock 只 debug，正式 0 行 |
| DF-T22 | PASS | 重启、CAS 旧版本冲突、4 线程同 ID 幂等写、JSONL 重建恢复和版本 STALE 过滤 |
| DF-T23 | PASS，静态边界 | README 注入仍数据、拒绝越权参数/显式秘密，公网代码未执行、凭据未读取 |
| DF-T24 | PASS | CLI dry-run 结构化输出、真实 validator 耗时、demo 依据事件生成报告 |

固定 16 候选统计继续为检出 10/10、误拒绝 0/4、逃逸 1/5，执行覆盖 5/16，明确拒绝 10/16、UNKNOWN 1/16、未执行 11/16、基础设施错误 0。小样本仅用于回归。远程教师与公网发现实际调用为 0；依赖安装使用包索引网络。测试中的 httpx transport 是本地模拟。原 Oracle 仅运行仓库自建源码 fixture。

## 开发中失败和修复

首轮 DF-T21 期望同组重复输入产生两条数据，实际正确去重为一条。测试已改用同项目不同可见输入，并继续验证分组相同。独立 smoke 又发现当前 datasets/pyarrow 组合读零行 Parquet 报 BatchSize=0。smoke 现先用 Parquet 元数据排除空 split，明确记录跳过空文件数，非空文件同时由 datasets 与 pyarrow 读回。最终 demo 的 JSON/Parquet 各读回 1 行，跳过 2 个空 Parquet split，见 dataset-smoke.json。

## 验收结论

DF0–DF6 的准备接口及所列受限路径已实际交付。DF-T17 的真实 Runtime 条件未验收；DF-T16/18 的 Mock 不能作为真实教师业务轨迹。正式 Primitive 晋升、独立证据导入、训练准入、远程 Provider 端点兼容、真实污染排除和公共项目安全执行继续阻塞，详见 BLOCKERS.md。本报告不授予正式批量试产或训练资格。

## 2026-11-28 全链路任务 3 复测

任务 3 在 `codex/chain-promotion-export` 上增加 M2 可信晋升、冻结排除表检查、lineage/clone 索引和通用 M3 导出准入；D2 通道保持原行为。本次新增 16 项单元测试，并执行一次由本地夹具驱动的端到端演练。详细结果见 `PROMOTION_EXPORT_REPORT.md`。

```bash
.venv-df/bin/python -B -m unittest discover -s tests -v
# Ran 132 tests in 74.104s
# OK (skipped=1)
```

结果为 131 项通过、1 项因可选 Dataset 依赖缺失按原设计跳过；既有 116 项基线全部保持通过，D1/D2 相关回归 16 项全部通过（其中 D2 6 项）。本次未调用真实教师或外部 API，未消耗 API 额度，未新增依赖。

正式导出默认关闭的边界不变。演练中 Mock 记录虽为 `terminal=PASS` 且带本地审核，仍以 `mock_or_fixture` 拒绝；只有在本地 real-mode-shaped fixture、可信审核、可重放轨迹和完整证据同时满足时才验证到放行路径。该 fixture 不是真实教师业务轨迹，不构成质量或泛化验收。
