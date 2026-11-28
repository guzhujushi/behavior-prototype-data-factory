# 工单：M3 最小实现 + 导出准入（给 GPT Work，Plus 最后一天）

目标：让一条 mode="real" 的 reasoning_action 记录能正式导出，
其他仍按原原因拦截。按 A→D 顺序做，D 是正式开工的门。

## 工单 A：live 入口强制可见片

* 文件：`data_factory/cli.py`（live 分支，约 37–45 行）、`data_factory/common/client.py`（`request`，约 49 行）。
* 现状：live 把整个 fixture JSON 原样发给模型，不切分；注释说“调用方提供可见片”，
  但 shipped fixture 含 `reference` / `hidden_tests` 占位字段。
* 改动：live 入口只接受可见片（task 的 target/description/obligations/unknowns/
  permissions/catalog + caller 提供的 base_revision）；含 reference/hidden_tests
  直接报错拒绝，不发请求。
* 验收：冒烟仍通过；含隐藏字段的 fixture 被拒绝，零次网络调用。

## 工单 B：修 degenerate DECOMPOSE（先做，改动最小）

* 文件：`prompts/reasoning_teacher.md`（教师提示词里那句
  “Propose one allowed action at the provided base revision. DECOMPOSE may add required children.”）。
* 现状：3 个真实试验里模型都提 DECOMPOSE 空 params，MockRunner 全判
  FAIL（`data_factory/adapters/workspace.py` 的 `propose` 要求 children 非空且唯一）。
* 改动：只改提示词——DECOMPOSE 必须列 ≥1 个 child；单体任务拆成恰好一个 child
  （任务本身），或明确用哪个非 DECOMPOSE 动作。不改 MockRunner，不加新动作。
* 验收：重跑 `reports/data_factory/trial-3-units/` 里 3 个任务，期望 3/3 PASS 门。
  不过就继续调提示词，不要放宽门。

## 工单 C：M3 最小真实 Workspace（只做 D2 那条路）

* 文件：`data_factory/adapters/workspace.py`（现在只有 `MockRunner`）、
  `data_factory/reasoning_teacher.py`（`replay` 现在只走 Mock）。
* 现状：CLOSE/VERIFY 一律回 UNKNOWN（“M3 and independent evidence unavailable”）；
  D2 第二段（取规则 → 重验 → 独立测试判定）跑不通。
* 改动：加一个最小 RealRunner，只接 D2 的路：REQUIRE 后从允许的本地来源文件
  取取消规则（来源记下来，不许编）；受影响节点局部重验，STALE 证据重验，
  不拿旧 PASS 当新证据；独立测试判定结果。其他路径仍走 MockRunner。
* 验收：D2 第二段跑通，留一条 staging 样本（输入、依赖版本、真实反馈、
  独立测试证据齐全，可重放、可验证）。

## 工单 D：导出准入接通（正式开工的门）

* 文件：`data_factory/dataset_export.py` 的 `export`（约 40–74 行）。
* 现状（按代码，正式导出被拦截的原因按顺序）：
  1. `mode != "real"` → mock_or_fixture；
  2. `exclusions_verified` 为假 → exclusions_unverified；
  3. quality 任意一项不过 → quality_quarantine
     （sensitive 为假、license == allowed、contamination == clean、review == approved）；
  4. structural 不是 PASS 或 terminal == FAIL → failed_candidate；
  5. task_type 是 reasoning_action/recovery/preference/scorer
     → M3_evidence_import_unavailable；
  6. task_type 是 semantic → independent_evidence_import_unavailable；
  7. 其他 → trusted_training_admission_not_connected。
* 改动：接通 2、3、5 三处——exclusions_verified 由排除表 v0.1 + lineage/clone
  分组（`groups()` 已存在，按 lineage/clone_hashes/task_family 分组）算出；
  quality 由 license 审查、contamination 检查、人工审核 approved 接入；
  reasoning_action 的 M3 证据由工单 C 的 RealRunner 导入。
  其他拦截原因一个不许动。
* 验收：一条 mode="real"、review=approved 的 reasoning_action 记录能导出
  （train/validation/test JSONL 写出）；其余记录仍按原原因被拦截，
  逐条原因计数可查。

## 不在本次工单里

* Qwen3.5-4B 部署到拯救者（基线用的另一条线，拯救者现在关机）。
* 批量生产（10 个单元人工审核试产审完再定）。
* 放宽 MockRunner 或导出器的任何拦截。
