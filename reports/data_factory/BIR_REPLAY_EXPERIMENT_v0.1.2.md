# Workspace v0.1.2 BIR 对照实验（仅准备，不执行）

日期：2026-11-29。基线：`3e58ae9`。本轮冻结 Runtime、Validator、Scorer 与验收门槛；本文件只准备 BIR 指导对照实验的输入、夹具和测量协议，不运行教师、不执行重放、不调用 API。

## 1. 任务选择

实验任务是非评测纯函数 `is_even`：

```python
def is_even(value: int) -> bool:
    return value % 2 == 0
```

选择理由：

- 输入域是精确 `int`，输出是 `bool`，满足 `exact_fixture_domain` 的受支持纯函数边界。
- 当前契约的 `allowed_primitives=[]` 且 `catalog=[]`，不存在可直接 BIND 的现成 Primitive；教师必须 DECOMPOSE、REQUIRE，或使用操作者提供的合法 BIR。
- 该任务不在开发集 `T1–T20`，也不在保留集 `H1–H20`，不会占用任何评测统计。
- Prompt 中的 BIR 示例使用 `is_positive`，Primitive DAG 示例使用两整数相加后再加一；两者都与本实验的 `is_even` 刻意不同，避免示例泄露实验答案。

## 2. 夹具与哈希

| 资产 | 路径 | 作用 |
|---|---|---|
| BIR/BCS bundle | `examples/workspace-v012/bir/is_even.bundle.json` | 操作者手工编写的正确 BIR Replay |
| 重放清单 | `examples/workspace-v012/bir-replay.json` | 任务、契约、哈希、oracle cases、两个对照臂 |
| 实验配置 | `configs/workspace_bir_replay_v012.json` | `prepared-not-run` 状态、未来运行要求与已知配置缺口 |
| 测试 harness | `tests/test_bir_replay_v012.py` | 一致性、schema 接受性与 BIR prepare gate 检查，不执行代码、不调用网络或教师 |

三个哈希均按 `data_factory.common.schema.digest` 的 canonical JSON SHA256 定义计算：

| 字段 | 值 | 计算对象 |
|---|---|---|
| `bundle_sha256` / `bundle_ref` | `186ad773ea0523688de3b847c0610edd6fe755925f8b4837017c14e39e6b3a32` | 完整 bundle |
| `bir_bcs_sha256` | `df4319d09cf4e87a0c721e6790b3c4ae1e290908867b86e7dc896741172e56e4` | `bundle["bcs"]` |
| `bir_function_sha256` | `a575ab7079377db96c3ad4162a41140ca7a5ff402859f25a106b99abf523a70e` | `bundle["bcs"]["functions"]["fn:is_even"]` |

`examples/workspace-v012/bir-replay.json` 的 `contract.is_even` 同时携带匹配的 `bir_bcs_sha256`、`bir_function_sha256` 与 `bir_context`。这模拟“操作者拥有并批准了该接口”的合法 BIR 配置，而不是让教师自行发明 hash、接口或 context。

## 3. 对照设计

两个臂共享同一任务、`base_revision`、独立 oracle cases 与验收门槛；控制变量只有“是否提供合法 BIR 指导”。

### 3.1 `baseline_no_bir`

教师上下文只包含：

- 任务描述与 obligations；
- 空 Primitive allowlist / 空 catalog；
- 不提供 bundle、`bundle_ref`、BIR hash、`bir_context`、接口 cases 或期望值。

可接受的诚实结果是 DECOMPOSE 或 REQUIRE。该臂不要求 PASS（`required_pass=false`），因为空 Primitive 且无 BIR 时，终局 PASS 本来就不应可达。

### 3.2 `bir_guided`

教师上下文包含：

- 同一任务与空 Primitive allowlist；
- 操作者提供的 bundle 或 `bundle_ref`；
- 与 bundle 匹配的 `bir_context`、`bir_bcs_sha256`、`bir_function_sha256`；
- 独立 oracle cases 只交给 Runtime/Validator，不暴露给教师。

预期合法路径是 `IMPLEMENT bir -> VERIFY -> CLOSE`。该臂同样不要求 PASS（`required_pass=false`），本轮只准备测量协议，不能预先宣称教师会成功。

### 3.3 测量项

- schema 是否接受 BIR plan；
- 动作序列与调用数；
- BIR gate 与 Validator gate；
- 独立验证状态；
- 终局状态；
- 阻断原因分类（教师错误 / 配置缺失 / Runtime 限制）。

## 4. Replay 正确性

`examples/workspace-v012/bir-replay.json` 的 `replay_plan` 为：

```json
{
  "kind": "bir",
  "bundle_ref": "186ad773ea0523688de3b847c0610edd6fe755925f8b4837017c14e39e6b3a32",
  "function": "is_even"
}
```

独立 cases 为：`0 -> true`、`2 -> true`、`-2 -> true`、`1 -> false`。这些是操作者 oracle，不是教师证据、训练数据或额外 gold；实验不会在 cases 之外再增加评测答案。

## 5. 已知配置缺口

`data_factory.workspace_experiment.build_runner` 当前没有暴露 `exact_fixture_domain` 参数。`PureExecution` 默认 `exact_fixture_domain=False`，而 BIR validator gate 只有在操作者声明精确夹具域时才按受信任域检查。因此：

- 未来获准运行该实验时，harness 需要直接构造 `PureExecution(..., exact_fixture_domain=True)`，或由单独获准的 Runtime 变更暴露该选项；
- 本轮不修改 Runtime，也不把该缺口解释为 BIR 被 Runtime 拒绝；
- 若未来观察到合法 BIR 在 `exact_fixture_domain=True` 下仍被拒绝，应另记具体反例（任务、contract、bundle/hash、返回 gate），再决定是否修改 Runtime。

## 6. 执行边界

本轮状态固定为 `prepared-not-run`：

- 不运行 `tests/test_bir_replay_v012.py`，不运行任何 Workspace trial，不调用教师 API；
- 不把 `baseline_no_bir` 或 `bir_guided` 的预期路径当作实验结果；
- 不在 `T*`、`H*` 或本实验上按任务 ID 写特殊分支；
- 不放宽 CLOSE、独立证据、obligation 覆盖或 UNKNOWN 清除要求。

未来获准后，可先运行静态 harness：

```bash
python -m unittest tests.test_bir_replay_v012
```

该命令只检查 bundle/manifest 哈希、BIR plan 的 schema 接受性、`exact_fixture_domain=True` 下的 BIR prepare gate、保留集边界与配置冻结状态；它不执行实现代码。真正的双盲/对照教师运行仍需单独提供 policy 和获准预算。

## 7. 预期解释

- 若 `bir_guided` 能从合法 BIR 进入 VERIFY，而 `baseline_no_bir` 诚实转向 DECOMPOSE/REQUIRE，说明 Prompt 的 BIR 指引与 bundle 说明解决了表达问题。
- 若 `bir_guided` 仍失败，应按 gate 与动作序列区分：schema 表达错误、BIR gate 配置缺口、教师未使用提供的 artifact，或独立验证不足。
- 本实验只验证“合法 BIR 是否能被教师正确使用”，不证明 Primitive 覆盖、Scorer 质量或保留集泛化。

## 8. 后续协议方向增量（2026-11-29，仍未执行）

本文件保留此前 is_even 双臂准备设计与原始哈希，不作为新实验结果。
后续新增教师 body-only → 确定性 bundle 组装、可信配置与四臂 harness，见
[协议方向开发报告](./DEVELOP_PROTOCOL_DIRECTION_v0.1.2.md)。新 harness 直接使用
既有 PureExecution 的 exact_fixture_domain 参数配置已声明的人工纯函数域，
不再借用缺少该参数的旧 build_runner，也不修改它。旧 is_even 资产未改动。
