# M2 最小绑定：库快照 v0.1（2026-11-28）

目的：冻住 Primitive 库与配置，之后检索/绑定/执行可复现。改库要升级版本，
不能热改——热改会让查询与链接不一致（BLOCKERS.md #1）。

## 快照内容（sha256，2026-11-28 13:52 核验）

| 文件 | sha256 |
|---|---|
| behavior_proto/data/primitives.json | 2c599ecb10d4d6d3e5023748c6e7a353ec9751fe414f3a7c18d4d7ef3b1f9838 |
| behavior_proto/data/body/int.clamp_nonnegative.json | bfea68bc1f4e19cf5c708ff562068cf784d8e838f36d6d7448f152001c0ff6b3 |
| configs/data_factory.json（timeout_seconds=180） | 2c62c2f644bf1f08534a7ca58661c5ff1427a56d5aac5647b95e4caf691726b2 |
| tests/df_fixtures/teacher.json | 4ec72f2783b467bfc4ebd56ae49223bb36fe4e3e0274759c103379365c7dde09 |
| tests/df_fixtures/project.json | 2e15ebc63a0b35fe7fb1ca274fcad8e444f9037881712ab3dec5cb55f88153b6 |
| tests/df_fixtures/primitive.json | 758d63dd87210fcb4cdabcad58b52aa0e98c3ec5dca659709a60ec68540a2bbb |
| d1-d2/d1_order_total.py | 4b01511e0d416e7368658ed0d312487ddef20cd1e18c546e4124cf3fd41acc25 |
| d1-d2/test_d1_oracle.py | f2362de79a46b442348f0ed862c05e160af7d18d00584c3829144c139f2b90e3 |

种子 Primitive：12 个（revision 均为 1），见 primitives.json。
其中 D1 用到：`list.int_sum`、`int.clamp_nonnegative`。

## 复验命令

```
sha256sum behavior_proto/data/primitives.json configs/data_factory.json
# 与上表比对，不一致 = 快照已变，须先升级版本再继续
```

## 边界

* 本快照只冻“当前文件”，不冻检索器——真正的可复现检索（BM25/向量）还没建，
  D1 的绑定检查目前是候选级（描述/签名可区分），不是检索器输出。
* 晋升入口仍未接通：新 Primitive 只能存成 Candidate，不能升 Verified。

> 2026-11-28 后续实现说明：以上两条保留为 v0.1 当时边界，不再代表当前能力。BM25 检索器已合入；`primitive_ingest` 已支持仅由可信程序/人工触发的 `Candidate -> Verified -> Reusable` 晋升，并写入可回查的 `primitive_promotions` 审计历史。本快照列出的种子文件 hash 未改变。
