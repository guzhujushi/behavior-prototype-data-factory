# Workspace v0.1.2 数据集划分：开发集与保留集

日期：2026-11-29。基线：`3e58ae9`。本文件只定义实验输入边界，不运行任务、不调用教师 API、不改变 Runtime/Validator/Scorer。

## 1. 划分结论

| 集合 | 路径 | 数量 | 本轮用途 |
|---|---|---|---|
| 开发集（dev） | `reports/data_factory/trial-20-units/inputs.json` | 20（T1–T20） | 已用于诊断教师行为；保持不变 |
| 保留集（holdout） | `reports/data_factory/holdout-20/inputs.json` | 20（H1–H20） | 仅准备任务定义；本轮不运行、不调提示词 |

开发集是此前试产与审阅使用的原始 20 单元，已冻结。本轮没有改它的任务文本、`base_revision`、切片元数据或来源记录。

保留集是另写的 20 个未见任务定义，目标覆盖与开发集相近的任务族（解析、组合、配置、分页、库存、装饰器、HTTP、表格宽度等），但不复用开发集的 target 或 description 原文。保留集不是训练数据，也不是教师输出。

## 2. 保留集内容边界

每个保留条目的 `inputs.json` 记录只包含：

- `unit`：H1–H20，仅用于实验目录与统计。
- `task`：`target`、自然语言 `description`、`obligations`、`unknowns`、`permissions`、`catalog`。
- `base_revision`：当前为 `holdout-placeholder-01` 至 `holdout-placeholder-20` 的唯一占位值。
- `slicing`：`fallback-full` 占位元数据；没有固定源码，也没有假装存在成功切片。
- `source_note`：说明没有源码、测试、期望输出、Primitive allowlist 或 BIR artifact。

保留集明确不包含：

- oracle cases、expected outputs、gold 实现或隐藏答案；
- `allowed_primitives`、`binding_contracts`、`satisfied_requires` 等准入配置；
- BIR bundle、`bundle_ref`、`bir_bcs_sha256`、`bir_function_sha256` 或 `bir_context`；
- 任何指向开发集 `T*` 文件的引用或答案片段。

因此，保留集只回答“教师面对未见任务定义时会做什么”，不能单独证明终局 PASS。真正评估时仍需由操作者另行提供独立契约与 oracle；这些配置不得回流到提示词，也不得根据结果逐题调整 Prompt。

## 3. 冻结与解冻规则

1. 开发集在本轮保持冻结，不用新结果改写原有 T1–T20 定义。
2. 保留集在本轮只准备，不运行。不得先在保留集上试跑再回头改 Prompt。
3. 未来冻结保留集时，应在独立、获准的预处理步骤中把 `base_revision` 从占位值改为 `digest(task)`，并重新核对 20 条唯一性；该步骤不属于本轮。
4. 保留集的 `unit` 与 `target` 只用于记录和统计，不允许 Prompt、Runtime 或 Scorer 按任务 ID 分支。
5. 验收门槛保持原样。不得因为保留集或开发集的个别任务而放宽 CLOSE、证据、obligation 覆盖或独立验证要求。

## 4. 保留任务族

| 条目 | target | 任务族 |
|---|---|---|
| H1 | `holdout-parse-port` | 字符串解析与范围校验 |
| H2 | `holdout-join-relative-path` | 路径组合与安全校验 |
| H3 | `holdout-floor-average` | 整数列表聚合 |
| H4 | `holdout-http-status-class` | 状态码分类 |
| H5 | `holdout-truncate-with-ellipsis` | 字符串截断 |
| H6 | `holdout-first-present` | optional 序列选择 |
| H7 | `holdout-parse-boolean` | 文本布尔解析 |
| H8 | `holdout-mask-email-local-part` | 字符串遮蔽与校验 |
| H9 | `holdout-stable-top-scores` | 稳定排序与截断 |
| H10 | `holdout-percent-change` | 有限浮点运算 |
| H11 | `holdout-timed-decorator` | 装饰器与元数据保留 |
| H12 | `holdout-retry-decorator` | 装饰器与异常重试 |
| H13 | `holdout-http-head-status` | HTTP transport |
| H14 | `holdout-session-form-post` | Session、表单与 JSON |
| H15 | `holdout-config-precedence` | 配置合并优先级 |
| H16 | `holdout-cursor-page` | cursor 分页 |
| H17 | `holdout-warehouse-allocation` | 库存分配 |
| H18 | `holdout-batch-reserve` | 幂等预留 |
| H19 | `holdout-display-widths` | 显示宽度 |
| H20 | `holdout-normalize-option-spellings` | 选项拼写规范化 |

## 5. 与 Prompt/BIR 实验的关系

- Prompt 示例只使用非评测小任务：两整数相加后加一、`is_positive`，以及 `str.strip` 的状态转移。它们不是 H1–H20，也不是 T1–T20。
- BIR 对照实验使用独立的 `is_even` fixture（见 `examples/workspace-v012/bir-replay.json` 与 `reports/data_factory/BIR_REPLAY_EXPERIMENT_v0.1.2.md`），与 Prompt 示例刻意分开，避免示例直接泄露实验答案；它不占用保留集，也不把 fixture 结果混入 T/H 统计。
- 本轮不执行任何教师调用或任务重放。所有“预期结果”只作为后续获准实验的测量协议，不是已获得的结果。
