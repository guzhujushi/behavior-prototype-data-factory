# Schema 修复后真实教师验收

运行日期 2026-11-28（本地日期与前次相同，目录加任务后缀以保留原证据）。模型为本机免费路由的 `deepseek-reasoner`；原题、可见片、Mock Workspace 门槛和 180 秒超时不变，独立 Store 与 run-id。真实请求总上限 7 次（B 首轮 3、复测最多 3、D2 1）。

## 旧证据与修复

旧 Store 显示 B 首轮三次的 response mode 均为 `json`，复测三次为 `json_schema`，D2 一次为 `json`。B 默认现改为 `json_schema`。通用教师入口的 `auto` 保持原有模式顺序，在 JSON object 回退时将完整 schema 放入 system prompt，旧的无 schema JSON 缓存显式拒绝并要求新 sample ID；不改变缓存键构造、重试、预算、门槛或 schema 枚举。D2 回退记录保存实际系统提示词。

## 工单 B 首轮

实际 3 次请求，原 Mock Workspace 门槛 **2/3**；这只是 mock contract，并非语义通过。完整结果见 [b-first.json](b-first.json)，请求和公开响应见 [Store](b-first-store/)。

| 原题 | 动作 | 原门槛 | 说明 |
| --- | --- | --- | --- |
| order-total | DECOMPOSE：sum、clamp | PASS | 仅 mock contract |
| click-decorator | DECOMPOSE：implement-decorator、add-tests | PASS | 理由称原子任务仍选择分解，策略需要审查；仅 mock contract |
| requests-get | 无 | NOT_RUN | 请求超时 |

## 教师驱动 D2

1 次真实请求；教师提供符合结构的 REQUIRE，query 为授权事实 `order.cancellation_policy`。本地脚本负责 VERIFY、CLOSE；来源读取、独立 Oracle 六例及 `--verify` 重放均 PASS。初始可见片不含取消规则内容。[响应](d2-response.json) · [可见片](d2-visible.json) · [staging](d2-staged.jsonl) · [重放](d2-verify.json) · [Store](d2-store/)。候选仍待审，不代表训练准入。

## 自动测试

- `.venv-df/bin/python -B -m unittest discover -s tests -v`：75 项，74 通过、1 跳过（dataset extras 缺失）；包含新增的默认 Schema 和回退测试以及旧的两条拒绝回归。
- `.venv-df/bin/python -B -O -m unittest discover -s tests -v`：75 项，74 通过、1 跳过。
- `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`：6 项通过。

## 复现

先安全地将本机授权环境变量载入当前 shell，勿打印凭据。B：`.venv-df/bin/python -B -m data_factory.teacher_trials --live --root NEW_STORE --run-id NEW_RUN`。D2 使用 [操作说明](../../../examples/d2/README.md) 的 `--visible-slice`、单次教师请求、`--request-hash` 和 `--verify`，将临时配置设置为 `max_total_calls=1`、`max_retries=0`、reasoning `response_mode=json_schema`。

## 工单 B 独立复测

3 次请求，原 Mock Workspace 门槛 **0/3**：order-total 和 click-decorator 均由 deepseek-reasoner 选择 `CLOSE`，原门槛因缺少 M3 与独立证据返回 UNKNOWN；requests-get 超时，门槛未运行。两次 CLOSE 是策略选择问题，不代表已完成任务。[复测结果](b-retest.json) · [Store](b-retest-store/)。首轮及复测合计 6 次 B 请求、2 次超时，加 D2 1 次，共 7 次真实请求；3/3 目标未达成。
