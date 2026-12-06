# docs/ 索引

> 本目录是 Data Factory 的决议与结构文档。报告（审计/验收/提案）仍在
> `reports/data_factory/`，只追加、不重写；旧提示词文件原样保留在
> `docs/codex-prompts-*.md` 与根目录 `prompts/`，当证据，不再新增。

## 文档地图

| 文档 | 内容 | 什么时候读 |
|---|---|---|
| `overview.md` | 数据工厂整体结构：三路线、Store/Schema、双路规则、四脚本、冻结口径、当前状态 | 第一次接手，或要确认“这东西整体是什么” |
| `protocol-bir-bcs.md` | BIR/BCS 协议：冻结版本、默认机制、DECOMPOSE 优先、P4.2 七项决策、B1 D1–D6、协议能力审查结论、教师提示词规则 | 改协议、改 Validator/认证、改教师提示词之前 |
| `primitive-decisions.md` | Primitive 相关决议：晋升阶梯、准入/安装/撤销、chain 与 M7、G1–G4、Llama 3 硬阻断、B2/B3 | 碰 Primitive 准入、安装、晋升、chain 之前 |
| `scripts-decisions.md` | 四脚本相关决议：发现/逆向/入库/教师各脚本的口径、双路调整、教师 harness 机制 | 改四个脚本、改 ingest/export、改教师路径之前 |
| `decisions.md` | 决议总表（按日期，每条带出处） | 要确认“这条是谁定的、什么时候定的” |

## 分工

- `TODO.md`：唯一的工作队列，只留未闭环待办 + 红线；已完成只打勾 +
  日期 + 提交号，不展开叙述。TODO.md 是用完即弃的，不长期持有；决议以本目录为准。
- `AGENTS.md`：Codex 启动自动读的执行规则。改规则先改 AGENTS.md，
  再在 TODO 里留痕；不要让 Codex 自己改自己的指挥文件。
- `reports/data_factory/`：审计/验收/提案报告。已提交的只追加更正记录，
  不改写历史结论。

## 写新决议的规矩

- 每条决议写清：日期、谁定的（用户原话 / 审计结论 / 提案）、原文或出处、
  限制与未决项。
- 没有用户原话的确认，一律不写“用户已确认”——先披露，再等用户一句话。
- 不确定的写“未证实”，不要猜；数字只写已核实的，带证据文件。
