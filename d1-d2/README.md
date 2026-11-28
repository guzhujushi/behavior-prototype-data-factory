# D1 / D2 验收

## D1 订单聚合

任务接收一个精确整数列表，单位为分，输出加总结果，负数归零。独立参照实现见 `d1_order_total.py`，固定预期值见 `d1_cases.json`。

```bash
work=$(mktemp -d)
python -B -m data_factory.d1_pilot --root "$work"
python -B -m data_factory.d1_pilot --root "$work" --sum-primitive list.int_count
python -B -m data_factory.d1_pilot --root "$work" --sum-primitive int.increment
python -B -m unittest discover -s d1-d2 -v
```

正常运行冻结种子目录、provider 声明和代码摘要，并在该快照里检索和绑定 `list.int_sum`、`int.clamp_nonnegative`。五个用例执行实际 provider，结果和固定预期值逐条比较。JSON 输出包含快照和证据摘要。提供 `--snapshot HASH` 可重用相同快照。当前实现发生变化时旧快照报告 `STALE`。

反例 `list.int_count` 与求和输入输出类型兼容，但在业务 Oracle 上失败。反例 `int.increment` 在绑定阶段因类型冲突失败。两个反例命令均退出 1。该执行入口只开放 D1 需要的少量现有纯 provider。

## D2 订单取消

用户描述保留取消规则缺失。D2 会记录 `REQUIRE` 的授权来源、`VERIFY` 的独立业务结论和 `CLOSE` 的终局状态。源规则变化使旧证据失效，未经过重验时禁止关闭。已有本地脚本路径，以及从 Store 导入已捕获教师动作的路径。可复现命令和人审导出见 [D2 说明](../examples/d2/README.md)。

2026-11-28 的早期 live 冒烟使用 `tests/df_fixtures/teacher.json`。记录中 `deepseek-chat` 用时 6.76 秒并提出 `REQUIRE`，查询为 `missing business fact`。`deepseek-reasoner` 用时 132 秒并提出 `REQUIRE`，查询为 `What is the business rule for cancelling an order?`。两次都停在提议阶段，经过新运行器的教师完整轨迹另行验收。

[连续开发验收](../reports/data_factory/CONTINUOUS_DEVELOPMENT_ACCEPTANCE.md) 分别记录历史教师结果、HTTP fixture 和本地真实执行证据。
