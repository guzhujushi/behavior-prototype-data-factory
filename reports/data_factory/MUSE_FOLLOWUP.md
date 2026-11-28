# Muse 测试反馈复核

2026-11-28，CPython 3.12.14。根据 TICKETS_M3_EXPORT_v0.1.md 核对当前实现。

| 工单 | 实测与处置 |
| --- | --- |
| A | 修复前，本地 CLI 客户端替身收到 replay fixture 内的 reference 和 hidden_tests。修复后，CLI 在创建 Store 前拒绝此输入。公共客户端也拒绝缺 revision、额外字段和 catalog 里的同名评测字段。回归断言 ledger 保持空。正例通过 HTTP MockTransport 检查实际消息只含可见字段及 base_revision。 |
| B | 旧 Mock 对空 children 返回 FAIL，对当前任务 ID 作为唯一 child 返回 PASS。现提示词要求独立、具体、非空且唯一的子任务。原子目标选择适用的其他动作。更改提示词或输出 Schema 后，live job 使用新的回放签名。 |
| C | 本轮仍使用 Mock。D2 取规则、局部重验和独立验收尚待真实 Workspace。 |
| D | 正式 Dataset 仍按现有门槛拦截。 |

工单提到三次真实试验及 reports/data_factory/trial-3-units/，本次附件为工单文本，未取得该目录或原始响应。B 的三次模型效果尚未重跑。本轮零次教师端点调用。MockRunner 和 Dataset 准入规则维持现有行为。

实际运行：

```bash
PYTHONPATH=/tmp/muse-df-test-deps python -B -m unittest discover -s tests -v
PYTHONPATH=/tmp/muse-df-test-deps python -B -O -m unittest discover -s tests -v
python -B -m data_factory.reasoning_teacher --live --dry-run --input tests/df_fixtures/teacher-visible.json
```

普通及优化档各 59 通过、0 失败、0 跳过。合法可见片的 dry-run 返回 network_calls=0、writes=0。数据集可选依赖按上一版的版本安装到临时目录。原始输出见同目录 muse-followup-unittest.txt 与 muse-followup-unittest-opt.txt。
