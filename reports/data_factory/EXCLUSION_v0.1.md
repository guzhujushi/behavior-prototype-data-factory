# 污染排除表 v0.1（2026-11-28）

目的：训练候选绝不能采这些来源，否则评测失真（漏题 / 预训练里见过）。

## 排除：4 个标杆项目（只做评测基准，不做训练候选）

这 4 个都是公开知名仓库，几乎肯定在基座预训练里见过。自建基准只能测
IR 还原保真度 / 复用 / 回溯，不能当泛化证据。

| 项目 | commit |
|---|---|
| cosmic-python（chapter_04_service_layer） | 17215904806967ee80a71ce0c6f771932382ed0f |
| click | 08b803cf32ceb2ae6a772c62d5da42757a897d44 |
| requests | 3c7baaa05ab4aa49cc819ce3a819d260de19c157 |
| voluptuous | 92c6bafbfe1dbad2ad0f95a104e2c680bc440252 |

## 排除：公开评测集来源

* CoderEval 任务来源仓库（230 Python + 230 Java，真实开源项目函数）
* BaxBench 任务来源（28 场景 × 14 框架）
* BackendForge 任务来源（56 个重写后端任务）
* HumanEval+ / MBPP+ / LiveCodeBench 题目来源

## 规则

* 采候选前先查本表 + lineage/clone 分组（后者尚未建立，v0.1 只先冻名单）。
* 泛化证据用 LiveCodeBench（pin release，只取基座训练截止日之后的题）。
