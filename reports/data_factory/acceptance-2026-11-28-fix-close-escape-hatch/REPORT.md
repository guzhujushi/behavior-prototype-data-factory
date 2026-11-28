# CLOSE 提示词修复验收

本机日期为 2026-11-28，与上一轮相同；本目录使用任务后缀，未覆盖旧证据。源码变更仅限 `prompts/reasoning_teacher.md`：CLOSE 要求既有实现和证据，只用于收尾确认；未实现任务不得因未发现问题或无事可做而 CLOSE，按情况选 REQUIRE、CLARIFY、DECOMPOSE 或 DEFER，不得编造事实或阻塞。MockRunner、schema 和各门槛未改。

真实工单 B 使用原三题、原可见片、默认 json_schema、模型 deepseek-reasoner、独立 Store 和 run-id，最多三次请求，每次超时 180 秒。[原始结果](results.json) · [Store](store/)。Mock contract 通过不等于语义通过；超时题没有提案，不能据此认定未选择 CLOSE 或提案具体。

## 测试

- `.venv-df/bin/python -B -m unittest discover -s tests -v`：75 项，74 通过、1 跳过（dataset extras 未安装）。
- `.venv-df/bin/python -B -O -m unittest discover -s tests -v`：75 项，74 通过、1 跳过。
- `.venv-df/bin/python -B -m unittest discover -s d1-d2 -v`：6 项通过。

复现：安全加载本机授权环境变量后运行 `.venv-df/bin/python -B -m data_factory.teacher_trials --live --root NEW_STORE --run-id NEW_RUN`；勿打印或保存凭据。

## 真实教师结果

共发出 3 次请求，3 次均超时；原 Mock Workspace 门槛 0/3，三题均为 NOT_RUN，未收到任何提案。

| 题目 | 模型动作 | 门槛 | 原因 |
| --- | --- | --- | --- |
| order-total | 未收到 | NOT_RUN | 请求超时 |
| click-decorator | 未收到 | NOT_RUN | 请求超时 |
| requests-get | 未收到 | NOT_RUN | 请求超时 |

实际返回的 CLOSE 提案数为 0，但没有任何模型输出，因此无法验证模型是否避免 CLOSE，也无法验证三个提案是否具体；验收未通过。没有 CLOSE rationale 可记录。未重试或更换模型。
