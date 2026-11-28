"""Render stored trial measurements and explicit reviewer decisions."""
import json
from pathlib import Path
from data_factory.common.schema import ROOT

OUT=ROOT/'reports/data_factory/trial-20-units'

def main():
    summary=json.loads((OUT/'summary.json').read_text())
    reviews=json.loads((OUT/'reviews.json').read_text())
    rows=[json.loads((OUT/f'T{i}.json').read_text()) for i in range(1,21)]
    definitions=json.loads((OUT/'inputs.json').read_text())
    def gates(values):
        return ' / '.join(f'{values.get(k,0)} {k}' for k in ['PASS','FAIL','UNKNOWN'])
    def decisions(values):
        return f"{values.get('approved',0)} 通过 / {values.get('rejected',0)} 驳回"
    lines=['# 20 单元试产审核 v0.1.1','',
      '基线 `382b981`；分支 `codex/trial-20-units`。教师仅学校 API `deepseek-reasoner`，超时 360 秒，20 次真实 HTTP 调用，每单元一步，无重试或 provider 回退。正式导出关闭，训练数据 0 行。', '',
      '审核者：Codex（依用户授权直接逐条判定；不是新的人类 gold 标注）。判据为现有 schema、M3Workspace 校验器、scorer 机械量及公开动作内容核查。动作通过只表示可保留审核证据，不授予项目、Primitive 或训练准入。','',
      '## 汇总','',
      '| 批次 | 门控 | 审核 |','| --- | --- | --- |',
      f"| 本轮全部 20 单元 | {gates(summary['gates'])} | {decisions(summary['review'])} |",
      f"| 本轮 T1–T10 | {gates(summary['repeat_gates'])} | {decisions(summary['repeat_review'])} |",
      f"| 本轮 T11–T20 | {gates(summary['new_gates'])} | {decisions(summary['new_review'])} |",
      '| 第一轮 T1–T10 | 7 PASS / 0 FAIL / 3 UNKNOWN | 7 通过 / 3 驳回 |','',
      f"CLOSE：本轮 {summary['close_count']} 次，第一轮 3 次。有效输出 schema：{summary['schema_pass']}/{summary['schema_pass']} 通过，另有 {summary['unavailable']}/20 未运行；离线事件回放：{summary['replay_verified']}/{summary['schema_pass']} 个有效输出；不可用 {summary['unavailable']} 个（独立统计，不冒充实际动作 gate）。动作分布：`{json.dumps(summary['actions'],ensure_ascii=False)}`。",
      f"已回传 Token 总计 {summary['tokens']}，有效响应 HTTP 耗时累计 {summary['request_seconds']:.2f} 秒（含首条缓存恢复前的真实耗时，未重复计算；超时调用无返回用量，未估算其 Token 或补填成功耗时）；预算实际预留 20/20，付费金额预留 0。", '',
      '结论：本轮未达到 CLOSE=0 目标，仍有 1 次过早关闭被门控阻断；12 个有效输出 schema 均合法，但 8 次超时使这批只有 12 个可审动作，不能宣称 20 个有效单元全部贯通或原 3 个 CLOSE 单元修复已通过。', '',
      '## 解释与边界','',
      f"- 上一轮 CLOSE 驳回的 T5/T6/T9，本轮仅 {summary['comparison']['prior_close_units_observed']}/3 有效输出：`{json.dumps(summary['comparison']['prior_close_units'])}`；未返回动作的单元不能被视为 CLOSE 修复成功。",
      f"- 单元汇总 UNKNOWN 含 {summary['unavailable']} 条不可用响应；实际执行动作门控：`{json.dumps(summary['measured_gates'])}`。不可用响应没有执行 schema/Workspace，不应解释为模型选择了 UNKNOWN。",
      '- 单步 gate 是动作校验结果；terminal 是 Runner 轨迹状态，两者分别统计。terminal FAIL 也可来自动作身份校验拒绝，不等于已执行代码的独立业务测试失败。scorer 的 root obligation 使用真实 terminal，不把动作 PASS 当根义务已实现；success_probability 始终为 null。',
      f"- terminal 分布：`{json.dumps(summary['terminal'])}`；Runner status：`{json.dumps(summary['runner_status'])}`。预算用尽时保留 BUDGET，不声称完成全任务。",
      '- 本轮 root coverage 按 Runner 根义务终局状态计算；第一轮报告按局部 gate 作代理计算的 coverage 不与本轮根义务 coverage 直接比较。',
      '- 第一轮为 deepseek-chat + MockRunner，本轮为学校 deepseek-reasoner + BM25 + M3Runner；上下文、模型与校验器均改变。因此比较是整链试产结果，不能将变化单独因果归于 CLOSE 或 schema 提示词修复。第一轮本来也全数 schema 有效；本轮可观察是否发生回归。',
      '- 离线回放仅复验已记录观察的一致性，不是独立业务执行。没有教师产出的代码实现，独立业务 oracle 未接入这些新任务；语义未验证保持 UNKNOWN。不得用 BM25 候选排名代替绑定验证，也未执行未经授权的源码。',
      f"- 选中上下文：`{json.dumps(summary['context'])}`。T1–T10 原任务没有 pinned source，保留 full fallback；新增任务中不支持的方法、动态初始化或参数模式也保留原切片器 fallback/L0。跑过切片入口不等于所有任务切片成功。",
      '- T11–T20 从 cosmic/click/requests/voluptuous 此前十任务未使用的函数/方法选择，覆盖库存查询/撤销、显示格式化、文件名/容器/网络工具与字符串规范化。教师只看 task 可见字段与 BM25 候选，没有预期动作、源码实现或隐藏测试。',
      '- M3Admission 对每个有效动作记录实际调用 excluded/quality/evidence；没有新的可信训练审批，evidence 全为空，新增任务均属标杆污染排除来源，所有产生动作记录的新任务均核对命中，原始任务缺 lineage 的单元也未补造来源。正式导出函数没有调用；项目与 Primitive 准入仍留给验收方。', '',
      f"- 已运行原生 lineage_index 与 M3Admission.scope：{summary['lineage_groups']} 个 lineage/clone 分组，{summary['admission_incomplete_groups']} 组来源不完整、{summary['admission_excluded_groups']} 组排除。见 [lineage-index.json](./trial-20-units/lineage-index.json) 与 [admission-scope.json](./trial-20-units/admission-scope.json)。只生成准入证据索引，没有调用 export。", '',
      '## 环境故障与恢复','',
      '首次沙箱 DNS 失败返回 gaierror -3，客户端统一记 request timeout，20 次本地预算预留均在 HTTP 前失败。这批保留在 [sandbox-dns-blocked/](./trial-20-units/sandbox-dns-blocked/)，不计入教师结果。沙箱外 DNS 核实后另建 Store，真实调用 20 次；没有获得 40 份教师结果或扩大真实调用预算。', '',
      '首条有效 HTTP 响应缓存成功后，占位文件名误触既有密钥扫描。只改试产脚本元数据文件名，未改扫描规则；使用完全相同 visible 输入的缓存原响应继续。原 request hash / response sample ID 保留，恢复不增加 HTTP 调用。失败证据在 [metadata-recovery/](./trial-20-units/metadata-recovery/)。', '',
      '## 每单元门控、分数与审核','',
      '| 单元 | 动作 | gate | terminal | schema | unresolved / coverage | 决定 | 理由 |',
      '| --- | --- | --- | --- | --- | --- | --- | --- |']
    for row in rows:
        review=reviews[row['unit']];score=row.get('scorer', {'unresolved_rate':None,'contract_coverage':None})
        if 'run' not in row:
            lines.append(f"| {row['unit']} | NOT_RUN | UNKNOWN（不可用） | NOT_RUN | NOT_RUN | N/A / N/A | 驳回 | {review['reason'].replace('|','/')} |")
            continue
        lines.append(f"| {row['unit']} | {row['action']['action']} | {row['gate']} | {row['run']['terminal']} | {row['schema']} | {score['unresolved_rate']} / {score['contract_coverage']} | {'通过' if review['decision']=='approved' else '驳回'} | {review['reason'].replace('|','/')} |")
    lines+=['','## 逐条证据','']
    for definition,row in zip(definitions,rows):
        unit=row['unit'];review=reviews[unit]
        lines += [f'### {unit}', '', f"任务：{definition['task']['description']}",'',
                  f"原始证据：[{unit}.json](./trial-20-units/{unit}.json)。原始输入和源码范围：[inputs.json](./trial-20-units/inputs.json)。",'',
                  '```json',json.dumps(dict(action=row.get('action'),feedback=row.get('feedback'),scorer=row.get('scorer'),error=row.get('error'),admission=row['admission']),ensure_ascii=False,indent=2),'```','',
                  f"审核：{'通过' if review['decision']=='approved' else '驳回'}。{review['reason']}",'']
    lines += ['## 回归与完整性核验','',
       '- CPython 3.12：`-B -m unittest discover -s tests -v`：132 项，131 通过、1 跳过；跳过为未安装 dataset extras 的 Parquet 验收。',
       '- CPython 3.12：`-B -O -m unittest discover -s tests -v`：132 项，131 通过、1 跳过。',
       '- CPython 3.12：`-B -m unittest discover -s d1-d2 -v`：6/6 通过。',
       '- [tests.txt](./trial-20-units/tests.txt)、[tests-optimized.txt](./trial-20-units/tests-optimized.txt)、[tests-d1-d2.txt](./trial-20-units/tests-d1-d2.txt) 保留实际日志。',
       '- [audit.py](./trial-20-units/audit.py) 检查 20 任务身份/哈希、固定源文件与学校 HTTP 尝试；所有可用输出的 schema、scorer、HTTP 缓存、M3 事件回放与准入拒绝；[summary.json](./trial-20-units/summary.json) 为机器汇总。',
       '- 修改仅在本试产报告目录及本审核文件；D1/D2、DF2、任务 1–3、configs/.env 和 .venv-df 未修改。未修改 main、未 force-push、未合并。','']
    (OUT.parent/'REVIEW_20_UNITS_v0.1.1.md').write_text('\n'.join(lines))

if __name__=='__main__':
    main()
