# Data Factory 试产开工状态 v0.1（2026-11-28）

> 历史快照说明：以下“绿灯/红灯”保留 v0.1 当时状态。任务 1–3 合入后的当前能力与门槛见文末“当前更新”。

“开工”指：可以开始 10–20 个单元的人工审核试产，不是正式批量生产。
正式批量仍被设计拦截（导出器 0 行、M3 真实 Workspace 未建），今天做不完，
也不该今天硬做。

## 绿灯（已验）

* 57 项测试全过（skipped=1）：`.venv-df/bin/python -B -m unittest discover -s tests`
* 干跑：`{"mode":"DRY_RUN","network_calls":0,"writes":0}`
* 教师单端点 live：`deepseek-chat` 6.76 秒 200；`deepseek-reasoner` 132 秒 200
  （timeout 已放到 180 秒）。预算 20 次已用 7 次。
* 离线逆向：`examples/roundtrip.py` 可翻，bundle_ref + inventory + coverage 正常。
* D1 Oracle 6 项全过：`d1-d2/test_d1_oracle.py`
* M2 快照 v0.1 已冻：`reports/data_factory/M2_SNAPSHOT_v0.1.md`
* 污染排除表 v0.1 已冻：`reports/data_factory/EXCLUSION_v0.1.md`
* D1/D2 任务包：`d1-d2/`（任务描述 + Oracle + 正反样例）

## 红灯（仍堵，试产期间绕开，不硬闯）

* 正式导出仍拦截：证据/审核未接入准入，正式训练样本 0 行（设计如此）。
* M3 真实 Workspace 未建：D2 第二段（取规则 → 重验 → 独立测试判定）跑不通，
  只能做第一段 REQUIRE。
* 晋升入口未接通：新 Primitive 只能存 Candidate，不能升 Verified。
* 真正的检索器（BM25/向量）未建：D1 绑定检查是候选级。
* lineage/clone 分组未建：排除表只有名单，没有血缘核查。

## 不在开工路径上（别混进来）

* Qwen3.5-4B 部署到拯救者：那是之后“未训练 Qwen 跑基线”用的，
  试产开工不需要它。拯救者现在关机，部署等开机后再做。

## 开工后的第一步

* 挑 10 个单元（先从 D1 + 已逆向的 4 个标杆切片里挑小单元），
  走 reverse → teacher → 人工审核，逐条记结果，失败归因到哪一层。
* 10 个审完，再决定要不要扩到 100–300 个。

## 当前更新（任务 1–3 合入后）

* BM25 检索器、通用 M3 Runner、可信 Primitive 晋升、冻结排除表检查、lineage/clone 声明索引和 M3 review+replay 准入已实现。
* 全量测试为 132 项：131 通过、1 项按原设计跳过；D1/D2 相关回归 16 项全过。
* 正式导出仍默认关闭，真实教师业务轨迹和被准入的正式样本仍为 0；Mock/fixture 不能作为训练数据。
* 仍缺真实 M3 Runtime、真实 provider/许可证据、自动近似克隆发现、排除表升级流程及公共项目安全执行验收。
