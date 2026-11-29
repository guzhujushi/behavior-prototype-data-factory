# Codex 提示词：修机制分支的 8 个回归 error（只改一个旧测试）

## 背景

分支 `fix/teacher-mechanism-20261129`（基底 a922c4c），Muse 验收结果：live T1 四组合 **4/4 PASS**（qwen-F、deepseek-chat-F 都翻过来了），机制本身已达标；但全量回归 277 测试里有 **8 个 error**，挡住合并。

## 问题

8 个 error 全是同一个测试的 8 个参数组合：

`tests/test_teacher_recursion_fix.py::TeacherRecursionCases::test_authorized_legacy_policies_use_exploration_input_and_output_protocol`

报错：`KeyError: 'tools'`（第 140 行 `self.assertEqual(bool(sent['exploration']['tools']), full)`）。

原因：本分支 `data_factory/common/client.py` 的改动把 `tools` 从发给模型的 exploration view 里剥掉了（P1-8 上下文优化，工具定义改放 JSON schema / system prompt）。live 试产证明 tools 经 schema 仍可用（F 组调了工具且全 PASS），所以是**测试过时、不是功能坏了**。

## 任务

只改这一个测试，把断言改到新协议上：

- 不再断言 `sent['exploration']['tools']` 存在与否；
- 改为断言工具在新位置上可用：Schema 的 tool 分支（`exploration_schema(commit=False)` 的 tool 相关分支）或 native tool menu，按 `full` 参数区分（full=True 时工具应出现，full=False 时不应出现）。
- 其余断言（exploration input/output protocol 的其他部分）保持不动；不要改被测代码，不要改其他测试。

## 约束

- 仍在分支 `fix/teacher-mechanism-20261129` 上改，绝不直接动 main。
- 仅修改测试用例，不执行测试、不调用 API。改完提交到本分支，Muse 来跑全量回归验收。
- 若你认为剥掉 `tools` 本身是错的（协议不该这么改），不要直接改测试来迁就——先说明理由，等 Muse 定夺，不要顺手改回代码。
