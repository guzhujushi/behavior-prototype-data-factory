# D2 订单取消试运行

该入口运行 C、D 工单限定的 D2。动作来自本地脚本，状态转移、来源读取、局部重验和业务 Oracle 均实际执行。首条样本记录请求规则前的可见片与 `REQUIRE`。其后 `VERIFY` 和 `CLOSE` 的证据留在 Store，每条记录均以内容摘要寻址。

```bash
work=$(mktemp -d)
python -B -m data_factory.reasoning_teacher d2 --root "$work/store" > "$work/staged.jsonl"
python -B - "$work" <<'PY'
from pathlib import Path
import sys
from data_factory.common.schema import canonical, digest, parse

work = Path(sys.argv[1])
row = parse((work / "staged.jsonl").read_text())
(work / "versions.json").write_text(canonical(row["versions"]) + "\n")
print("record_id", row["record_id"])
print("row hash", digest(row))
print("lineages", row["lineage"])
print("clone hashes", row["clone_hashes"])
print("task family", row["task_family"])
PY
python -B -m data_factory.reasoning_teacher d2 --root "$work/store" --verify RECORD_ID
```

`REQUIRE` 只接受已登记的事实 ID `order.cancellation_policy`。来源是本目录的 `cancellation-policy.json`，存储包含原始 SHA-256、行范围和规则内容。`VERIFY` 用独立维护的六组预期值检验取消及拒绝后的状态变化。来源、检查代码或运行时依赖改变时，旧业务检查失效。稳定的绑定检查仍可保留。可见片只含当前任务需要的信息。

## 审核后导出

受信操作员在 Store 和候选 JSONL 之外维护 [准入文件](admission.example.json)。`exclusions` 使用 v0.1，`reviewed` 列出已纳入核查的 lineage、clone hash 和 task family，`excluded` 列出评测保留项。任何一项未核查都会阻止该组。已排除项通过连通分组影响整组。需将已核查的实际值填入相应数组。

`reviews` 用上一步给出的候选摘要作为键，值包含 `reviewer`、`decision`、`license` 和 `license_evidence`。审核员仅在已有实际授权依据时设为 `license: allowed` 并注明依据。示例文件为空，适合先验证阻塞路径。业务通过时原始 staging 记录仍为 pending，导出 metadata 根据受信审核生成最终状态并记录审核、排除表和运行证据摘要。

```bash
python -B -m data_factory.dataset_export "$work/staged.jsonl" "$work/training" \
  --versions "$work/versions.json" --store "$work/store" --admission "$work/admission.json"
```

六个独立用例通过、轨迹可重放、证据版本匹配并有人审及许可的 D2 样本可写入一个 split。其他输入的逐项过滤计数见 manifest。该流程使用本地可信文件和单机 Store，审核身份由操作员确认。此试运行的成功仅适用于样例业务与首条请求事实动作。

## 用捕获的教师动作执行 D2

有已授权的教师端点时，可以把首条脚本动作换成同一 Store 中捕获的教师 `REQUIRE`。先生成当前初始可见片，再用已配置的路由请求教师。从 JSON 输出的 `output.proposal.request_hash` 取摘要，交给 D2 执行。

```bash
python -B -m data_factory.reasoning_teacher d2 --root "$work/store" --visible-slice > "$work/visible.json"
python -B -m data_factory.reasoning_teacher --live --root "$work/store" --input "$work/visible.json" --resume d2-teacher
python -B -m data_factory.reasoning_teacher d2 --root "$work/store" --request-hash REQUEST_HASH
```

运行器核对当前可见片、原提示词摘要和捕获动作，并保留响应摘要供重放和审核。后续 `VERIFY` 与 `CLOSE` 仍由本地脚本驱动，业务判断由独立 Oracle 执行。HTTP fixture 的候选标为 `synthetic-fixture` 并继续拦截正式导出。
