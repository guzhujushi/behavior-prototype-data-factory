# Workspace v0.1.2 离线入口（未运行）

[Mock 清单](./mock-batch.json) 是人工写的功能夹具，不是教师样本。
教师只读任务、节点状态、公共接口和可信事实；`trusted_contracts`、
`oracle_cases`、`mock_actions` 不作为教师上下文。

以下命令仅供之后获得执行授权时使用，本次开发没有运行：

```bash
PYTHONDONTWRITEBYTECODE=1 .venv-df/bin/python -m data_factory.workspace_batch \
  --manifest examples/workspace-v012/mock-batch.json \
  --config configs/workspace_v012.json --root /tmp/workspace-v012 --run-id mock-01 --dry-run
```

去掉 `--dry-run` 可记录 Mock 轨迹，默认仍禁止独立执行，因此不应预期终局 PASS。
需要执行纯函数验收时，在本配置的独立副本中将 `execution_enabled` 设为 true，
并同时传 `--allow-execution`；两者缺一不可。CLI 没有 live/API 选项，不读取 `.env`。
为了按本文件的固定动作顺序演练，在独立配置副本中将 `beam_width` 和
`candidates_per_state` 都设为 1；多候选实验应另写同状态候选夹具。
不要修改旧试产配置来启用本入口。

已经保存的轨迹可不调用策略/验证器地检查：

```bash
PYTHONDONTWRITEBYTECODE=1 .venv-df/bin/python -m data_factory.workspace_batch \
  --root /tmp/workspace-v012 --run-id mock-01 --inspect
```

头指针使用 Store CAS；输入、配置、代码、评估器版本变更会拒绝原 run ID 的恢复。
候选事件写 `workspace_events`，结果写 `workspace_runs`，不进入旧 `m3_runs/tasks`
训练准入通道。失败和剪枝候选保留快照，不生成 preference/SFT 数据集。

可信契约的 `allowed_primitives` 表示独立的语义准入依据，不能取自 BM25 排名。
组合中间步骤的类型写入 `binding_contracts`，不能把根输入类型套到所有步骤。
`oracle_cases.covers` 由评估器指定必要义务。若实现依赖查询事实，gold suite 的
`fact_revisions` 必须明确固定当前查询 ID 和 revision；旧 gold 不会验证新事实。

纯函数 worker 仅支持固定 seed provider 或现有 Validator/lower 支持的 BIR。
Python 资源限制与 audit hook 不是内核安全沙箱，不能执行未知仓库代码。
文件、网络、数据库、副作用、async、完整服务实现仍不在此入口执行范围内。

增量 Runtime 正式入口为 `python -m data_factory.workspace_experiment`，只构造
SearchRunner/Workspace；C/D/E 旧脚本须显式 `--legacy-m3`，仅供历史复现。
[SpecLevel 清单](./spec-levels.json) 支持 `--spec-level 0/1/2`，使用独立 root/run-id，
配合 [frontier 配置](../../configs/workspace_frontier_v012.json) 的单候选预算。
该清单含人工 Mock 动作，不是策略效果对照实验；不要将其通过率归因于模型。
[Runtime 修改报告](../../reports/data_factory/RUNTIME_FIX_REPORT_v0.1.2.md) 提供
全部未执行的验收命令、状态/契约边界与统计修正。
