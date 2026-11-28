# M2 最小绑定：库快照 v0.1.1（2026-11-28）

v0.1.1 为当前工作目录（v0.1 原样保留）。timeout_seconds=180。

## sha256

| 2c599ecb10d4d6d3e5023748c6e7a353ec9751fe414f3a7c18d4d7ef3b1f9838  behavior_proto/data/primitives.json
| 2c62c2f644bf1f08534a7ca58661c5ff1427a56d5aac5647b95e4caf691726b2  configs/data_factory.json
| 3238ad94f477ad49d524edd9864b12974750b8a97949724a0cda440a3fb1a019  data_factory/common/teacher_input.py
| 87eacb5bc43cf7afab987da34582af5db3dc2462b237387c4cbe4d58b23c522d  prompts/reasoning_teacher.md
| 960c1296d1e6add2a6a19d2230f1747f9203a688cbcc856a7f23776131664a64  tests/df_fixtures/teacher-visible.json
| 4b01511e0d416e7368658ed0d312487ddef20cd1e18c546e4124cf3fd41acc25  d1-d2/d1_order_total.py
| f2362de79a46b442348f0ed862c05e160af7d18d00584c3829144c139f2b90e3  d1-d2/test_d1_oracle.py

## 复验

```
sha256sum behavior_proto/data/primitives.json configs/data_factory.json
# 与上表比对，不一致 = 快照已变，须先升级版本再继续
```

## 后续实现状态

2026-11-28 任务 3 已接通可信 Primitive 晋升：模型输入只能生成 Candidate，Verified/Reusable 必须由可信程序或人工持独立测试、许可、污染与复用证据逐级触发，并记录到 `primitive_promotions`。本文件列出的种子与配置 hash 未因该实现改变。
