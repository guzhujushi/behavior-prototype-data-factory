# 本轮验收（2026-11-28）

## 工单 B：真实教师

从本机环境文件读取已授权免费 reasoning 路由，配置模型 `deepseek-reasoner`。首轮使用原题、可见片、提示词和 Mock Workspace 门槛，实际发出 3 次请求，通过 0/3；逐题记录见 [首轮结果](teacher-b-first.json) 和 [首轮 Store](teacher-b-store/)。

| 原题 | 模型及动作 | 判定及原因 |
| --- | --- | --- |
| order-total | 配置模型 deepseek-reasoner；未收到动作 | 门槛未运行：请求超时 |
| click-decorator | deepseek-reasoner；`implement` | 门槛未运行：动作不在 schema 枚举，且缺少 target、dependencies、obligations |
| requests-get | 配置模型 deepseek-reasoner；未收到动作 | 门槛未运行：请求超时 |

失败归因涉及端点响应超时，以及输出格式和策略选择。JSON 模式发送 `json_object` 而未附 schema，提示词却要求遵守所提供的 schema，可能促成字段缺失；不将格式失败当作 Mock 门槛失败。已添加针对缺字段 REQUIRE 和非法 implement 的回归，保留公开原始响应。历史 0/3 和 fixture 2/3 见 [前次报告](../CONTINUOUS_DEVELOPMENT_ACCEPTANCE.md)，不计入本轮。

首轮复现（先从本地安全加载环境文件）：`.venv-df/bin/python -B -m data_factory.teacher_trials --live --root /tmp/NEW-B-STORE --run-id first`。显式 Schema 复测使用相同命令追加 `--response-mode json_schema`，并使用独立 Store 和 run-id。

## D2

同一 Store 用 `--visible-slice` 生成的 [初始可见片](d2-teacher-visible.json) 仅含规则 ID，不含取消规则内容。发出真实教师请求 1 次，模型 deepseek-reasoner 返回 REQUIRE 和正确 query，但缺少 target、dependencies、obligations，结构校验拒绝，未得到可接回的 request hash，故真实教师驱动 D2 未通过；[响应诊断](d2-teacher-response.json) 和 [Store](d2-teacher-store/) 保留证据。使用 JSON 模式未附 schema 的限制同上。

本地真实业务路径单独执行：本地脚本提供 REQUIRE、VERIFY、CLOSE；授权来源读取、独立 Oracle 和 `--verify` 重放通过。没有教师参与这条本地轨迹。[staged.jsonl](staged.jsonl) 保存 pending 候选，[store](store/) 保存可重放证据。复现：`.venv-df/bin/python -B -m data_factory.reasoning_teacher d2 --root reports/data_factory/acceptance-2026-11-28/store --verify d2:7189cc686f469c3b9222cddca0dcf2a5eca0482f6efb2ac306c8f41d10e86a55`。教师流程参见 [D2 操作说明](../../../examples/d2/README.md)。

## 训练导出

未发现针对本候选的真实人工审核、许可依据及经核实排除表，不代填。以空示例准入文件执行导出，0 行，`exclusions_unverified: 1`，详见 [manifest](export-manifest.json)。候选仍为 pending。测试专用审核验证一条可导出，并验证未审核、来源过期、fixture、版本过期等被拦截；这些均为测试而非真实准入。未批量采样或训练。

复现：`.venv-df/bin/python -B -m data_factory.dataset_export reports/data_factory/acceptance-2026-11-28/staged.jsonl /tmp/NEW-TRAINING --versions reports/data_factory/acceptance-2026-11-28/versions.json --store reports/data_factory/acceptance-2026-11-28/store --admission examples/d2/admission.example.json`。

## 测试

- `.venv-df/bin/python -B -m unittest discover -s tests -v`：74 项，73 通过，1 跳过。
- `.venv-df/bin/python -B -O -m unittest discover -s tests -v`：74 项，73 通过，1 跳过。
- `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`：6 项全部通过。

跳过项为缺少 dataset extras 的 JSONL/Parquet 回读测试。真实教师 D2、工单 B 3/3 和真实训练准入仍未完成。

## 显式 Schema 复测

独立 Store 复测 1 轮，实际 3 次请求，[原始结果](teacher-b-retest.json) 为 1/3。order-total 和 requests-get 均超时，未收到动作、门槛未运行；click-decorator 由 deepseek-reasoner 提出 `DECOMPOSE`，子项为 `implement-decorator`、`preserve-name-docstring`，原 Mock Workspace 返回 PASS（仅 mock contract）。其理由却称不需要分解，动作和理由存在策略不一致，不能把该门槛通过视为真实语义通过。两轮工单 B 共 6 次请求，加上 D2 1 次，共 7 次；无其他模型请求。3/3 未达成。
