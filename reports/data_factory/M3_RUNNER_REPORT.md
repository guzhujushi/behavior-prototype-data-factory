# M3 通用 Runner 交付报告

## 分支与范围

- 分支：`codex/chain-m3-runner`
- 基线：`main` @ `98644c7`（任务 1 BM25 检索器已合入）
- 未修改 `main`，未 force-push，未执行合并。
- 新增 `data_factory/runner.py` 与 `tests/test_m3_runner.py`；在 `data_factory/adapters/workspace.py` 增加通用 `M3Workspace`；在 `data_factory/common/storage.py` 增加固定 `m3_runs` 通道。
- `data_factory/d2_pilot.py`、D1/D2 准入与试点、DF2、任务 1 的切片和检索实现均未修改。

## 实现结果

通用 `M3Runner` 支持切片计划、单条切片记录或切片列表，并原样保留目标、依赖符号、定义/引用范围、文件与源码哈希。没有可用切片、目标不匹配、slice 证据缺少范围或源码哈希时，显式回退 full，同时在 `context_note` 与 `slicing.fallback` 记录原因；full 模式继续使用任务原有 `source_refs`。

每轮教师只产生一个 `reasoning_action`。Runner 维护带 revision 链的 Workspace 状态，记录决策前快照、可见 slice、BM25 候选及可用性、动作、反馈、后置状态、成本和剩余预算。`REQUIRE` 的候选由 BM25 生成；独立 `BindingOracle` 才可把候选判为绑定，Oracle 缺失、异常、`FAIL` 或 `UNKNOWN` 均不得建立绑定。`VERIFY` 必须由独立 verifier 判定；缺失或异常时 fail closed，`CLOSE` 需要无未决 UNKNOWN 且存在状态未失效的通过验证。任何后续状态变更都会使旧验证失效。

每条 `reasoning_action` 记录保存来源引用、结构/语义/人工复核状态、Oracle/verifier 状态、resume 签名、sample ID、动作哈希、事件哈希和反馈哈希。轨迹索引写入 `m3_runs`；动作与事件分别写入 `events` 和 `tasks`。`verify_run()` 重放原始动作并独立核对记录、快照、事件、状态、模式、终局与 review 状态。resume 命中时先执行同样的重放核对，再返回已记录轨迹；相同签名不会重新采样教师。

## Mock 端到端演练

演练完全使用本地源码夹具、`ScriptedTeacher`、本地 Mock Oracle/verifier 和临时 Store，不调用任何外部服务。

- 输入切片：`status=sliced`，目标 `fn:helper`、`fn:main`，依赖符号 `LIMIT/helper/int/math`，4 个源码范围，源码哈希 `84f4c37cef030622bd9272bbf7e9ed29151140e9af611060847e3db733c48f7d`。
- BM25：`retriever=bm25`，查询为整数求和并 clamp 负值到零；最高候选 `int.clamp_nonnegative`，score `10.557206775469796`，matched terms 包含 `clamp/exact/integer/negative/zero`。
- 动作序列：`REQUIRE → VERIFY → CLOSE`。
- 结果：`status=PASS`、`terminal=PASS`、`mode=mock`、`steps=3`、`phase=closed`。
- 记录：3 条 `reasoning_action` task 记录、3 条 event 记录、1 条 `m3_runs` 轨迹记录。首步证据段为 `sources/review/replay`，绑定 Oracle 与 verifier 均为 `PASS`。
- 重放：相同 resume 签名命中，`replay=true`，教师调用 `0`，事件与首次运行完全一致。
- 审核：`training_eligible=false`、`review_required=true`；`verify_run()` 返回 `status=PASS`、`steps=3`、`replay_mode=recorded-observations`。
- 轨迹签名：`7a3b63fbba4899bc68de235660ea5770b4979bd4bde089fa631ea4648a8f71b3`。

## 测试结果

```bash
.venv-df/bin/python -B -m unittest tests.test_m3_runner -v
# 19 tests, OK

.venv-df/bin/python -B -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
# 16 tests, OK

.venv-df/bin/python -B -m unittest discover -s tests -v
# 116 tests, OK (skipped=1)
```

原基线 97 项（96 通过 + 1 跳过）全部保持；新增 19 项后全量为 116 项，其中 115 项通过、1 项因可选 Dataset 依赖缺失按原设计跳过。D1/D2 回归 16 项全部通过。

## 边界与未执行项

- 本次未调用学校 API、付费 DeepSeek、FreeLLM 或其他真实教师接口，未消耗任何 API 额度。
- 未修改 `configs/.env`、`.venv-df`，未新增依赖；Runner 新代码仅使用标准库和仓库现有模块。
- 未进行真实 M2/M3 业务验证或训练数据验收。Mock/fixture 只证明 Runner、证据与重放合同可运行，不证明任务语义正确，也不能进入正式训练导出。
- 合并与最终验收由验收方执行。
