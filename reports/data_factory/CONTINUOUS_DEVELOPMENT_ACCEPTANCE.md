# D1 / D2 与工单 B 连续开发验收

UTC+08 2026-11-28。基线为 PR #1 合入后的 main。

CPython 3.12.14 下，`python -B -m unittest discover -s tests -v` 和 `python -B -O -m unittest discover -s tests -v` 各跑 72 项、通过 71 项、跳过 1 项（test_DF_T21_export_json_parquet_readback，dataset extras 未装；该跳过与本 PR 无关，自 v0.1 起就有）。`python -B -m unittest discover -s d1-d2 -v` 另通过 6 项。

| 路径 | 实现 | 实际验收 |
| --- | --- | --- |
| A | live 教师输入使用可见片校验 | 保留回归测试，含评测字段时不发请求也不创建目录 |
| B | 三题用原样例输入和原 Mock Workspace 门槛复测，保留每次请求及门槛证据 | 历史报告 0/3。受控 HTTP fixture 重放一次空分解和两次合法分解，原门槛得到 2/3。真实教师复测启动时无 base URL，命令返回 BLOCKED，实际发出 0 次请求 |
| D1 | 固定种子快照、检索、真实 provider 执行和五个独立用例 | 正确求和组合 5/5，兼容类型的 count 在业务 Oracle 阶段 FAIL，错误输入类型在绑定阶段 FAIL |
| C / D2 | 授权规则读取、重验、Oracle、replay。可从同一 Store 接入匹配当前可见片的已捕获教师 REQUIRE | 本地脚本驱动的真实运行通过六个独立用例。真实执行与 HTTP fixture 的首动作交接均在回归中验证，真实远程教师输入仍待实测 |
| D | 训练导出继续验证精确候选、证据、人审、许可和排除表 | 测试专用审核下本地 D2 路径可导出一行。HTTP fixture 被 `mock_or_fixture` 拦截 |

D2 从运行时里读取的规则和测试结论保存在 Store，导出的首动作 prompt 仍只含规则取得前的可见片。提示词摘要参与证据校验，基于旧提示词的 D2 staging 需要重新运行。客户端为每次网络尝试使用独立日志 ID，失败后复用同一 sample ID 时仍保留两次记录，成功时可命中原缓存。同一 Store 内的真实 HTTP 和 HTTP fixture 使用不同缓存键。

教师端点配置、真实三题 3/3 和教师驱动的 D2 首动作仍待实际验收。当前代码只覆盖 D1 的少量内置纯 provider 和 D2 的订单取消局部运行器。正式评测排除表与许可依据仍由操作者核查。
