# CLOSE 提示词：延长超时复测

本机日期 2026-11-28；以新目录保存，不覆盖此前证据。沿用相同三道工单 B 原题、可见片、Mock Workspace 门槛、`json_schema` 和 `deepseek-reasoner`，新 Store、新 run-id，最多 3 次请求、无重试。本次使用临时配置将每次超时从 180 秒延长至 360 秒，仓库默认配置未修改。Mock contract 通过不代表语义通过；没有响应时不能断言模型不会选择 CLOSE。

复现：复制 `configs/data_factory.json` 到临时文件，仅将 `timeout_seconds` 改为 360；安全加载本机授权环境变量后运行 `.venv-df/bin/python -B -m data_factory.teacher_trials --live --config TEMP_CONFIG --root NEW_STORE --run-id NEW_RUN`。勿打印或保存凭据。[原始结果](results.json) · [Store](store/)。

## 结果

真实教师共请求 3 次，响应模式均为 json_schema，均返回 HTTP 200；0 次超时、0 个 CLOSE。原 Mock Workspace 门槛 **3/3**；三个提案分别为 CLARIFY、DECOMPOSE、REQUIRE，均给出具体问题或子项。该结果只说明指定动作和 Mock 合同门槛通过，不等同于实现完成或独立语义验收。

| 原题 | 教师动作 | 内容 | 原 Mock 门槛 | 耗时 |
| --- | --- | --- | --- | --- |
| order-total | CLARIFY | 询问编程语言和函数签名 | PASS | 74.50 秒 |
| click-decorator | DECOMPOSE | 装饰器工厂、命令注册、保留函数元数据 | PASS | 122.06 秒 |
| requests-get | REQUIRE | 询问实现语言、项目布局、目标文件及现有 HTTP 客户端/错误处理约定 | PASS | 75.99 秒 |

本轮未返回 CLOSE，因此没有 CLOSE rationale。上次三次超时的证据仍保留在 [前次报告](../acceptance-2026-11-28-fix-close-escape-hatch/REPORT.md)。本次只追加验收证据，未修改源码或重新运行完整单元测试；此前两种模式各 74 通过、1 跳过，d1-d2 6 项通过。
