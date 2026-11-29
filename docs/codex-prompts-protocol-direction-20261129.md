# Codex 提示词：协议方向调整——补齐实验配置与 BIR 组装（a21d8e4 之后）

## 背景

读最新 `FAILURE_ATTRIBUTION_v0.1.2.md`、`BIR_REPLAY_EXPERIMENT_v0.1.2.md` 及相关源码。

当前 4/20 成功主要受实验配置限制：15 题无独立 Oracle，全部缺完整 BIR 配置。

本轮冻结核心 Runtime、Validator、Scorer。

## 任务（仅开发代码及测试用例，不执行测试、不调用 API、不启动训练）

1. **补齐受支持任务的可信 BCS、接口摘要、子契约及独立 Oracle；不支持的任务单列。**
2. **修正 Prompt：教师禁止修改可信 BCS 及证据，但允许自主生成 BIR body。由确定性工具组装 bundle，复用现有校验链。**
3. **建立四组对照**：人工 BIR Replay、Python→BIR、教师直接 BIR、有无示例，使用相同契约与 Oracle。
4. **复用现有逆向转译器，准备协议冷启动数据生成脚本**，支持 Python→BIR、Primitive 组合、状态—动作及错误修复样本。
5. **记录真实教师 proposal、Context Slice 及 Validator 反馈**，避免只保存统计汇总。
6. **分开统计**：全部任务成功率、可执行任务成功率、协议错误率、业务错误率和配置阻塞率。

## 约束

- 不重写 Runtime、不放宽验收、不泄露 Oracle、不针对任务 ID 硬编码。
- 分支上改，不要直接动 main。改完后把分支名与 diff 摘要告诉用户，等验收后再合。

## 交付

增量源码、配置、开发报告及测试命令。
