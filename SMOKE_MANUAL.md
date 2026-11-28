# Data Factory v0.1 冒烟测试操作手册

版本：v0.1（准备阶段，不是量产版）
位置：天逸 `~/SSLM/behavior-prototype-data-factory-v0.1/behavior-prototype`
日期：2026-11-28
目标：只验证“一个 endpoint 能通、一次 live 调用能回来、validator 能接住”，不生产训练数据。

> 先说清楚：这份手册跑完，正式导出仍然是 0 行。`TEST_REPORT.md` 明写“不授予正式批量试产或训练资格”，`BLOCKERS.md` 还有 10 条没过。冒烟只是单点 smoke，通过后还要做 10–20 个单元人工审查、冻结污染排除表，才能谈批量。

---

## 一、你要提供的信息（填完再找我冒烟）

只提供下面这 4 项，**不要在聊天里贴 API KEY**。

| 项 | 你要告诉我的 | 例子 / 说明 |
|---|---|---|
| 1. 冒烟走哪条路 | 二选一 | 首选 **reasoning（学校 API）**，备选 bulk（FreeLLMAPI）。precision（DeepSeek，付费）第一次不测 |
| 2. BASE_URL | 完整的 base URL，不带 `/chat/completions`，不带 key，不带 query | 学校 API 你平时用的那个，例如 `https://models.sjtu.edu.cn/api/v1`，请你确认是不是这个 |
| 3. MODEL | 模型名 | 例如 `qwen3.8-27b` 或 `deepseek-chat`，请你确认具体名字 |
| 4. KEY 已导出 | 只回一句“已在天逸上 export 好了”，不要贴 key 本身 | KEY 由你在天逸终端上直接 export，key 不经过聊天、不进配置文件 |

为什么不贴 KEY：`client.py` 只把 KEY 放进内存里的 `Authorization: Bearer` header，不落盘；`data_factory.json` 里也不该出现 KEY。KEY 一旦贴进聊天，就多了一份拷贝。

如果你想让我帮你 export：不行，KEY 不能经我手。你在天逸上自己跑下面第二步的 export 命令就行。

---

## 二、在天逸上做（你自己跑，我不碰 KEY）

### 第 0 步：进目录

```bash
cd ~/SSLM/behavior-prototype-data-factory-v0.1/behavior-prototype
pwd
ls configs/data_factory.json
```

### 第 1 步：先跑离线验收（不用 KEY）

```bash
python3.12 -B -m unittest discover -s tests -v
```

预期：57 项全部通过，0 失败、0 跳过。如果这里不过，先别冒烟，把报错贴给我。

### 第 2 步：export 环境变量（在天逸终端上直接跑）

只 export 你选的那条路。首选 reasoning：

```bash
export UNIVERSITY_BASE_URL="你确认的 base_url"
export UNIVERSITY_MODEL="你确认的模型名"
export UNIVERSITY_API_KEY="你的 key，只在这里出现一次，关掉终端就没了"
```

备选 bulk（只有走 discover 才需要）：

```bash
export FREE_LLM_BASE_URL="..."
export FREE_LLM_MODEL="..."
export FREE_LLM_API_KEY="..."
```

验证只看有没有值，不打印 key：

```bash
echo "BASE_URL=$UNIVERSITY_BASE_URL"
echo "MODEL=$UNIVERSITY_MODEL"
[ -n "$UNIVERSITY_API_KEY" ] && echo "KEY: 已设置" || echo "KEY: 未设置"
```

注意：`.env.example` 只是样子，代码不加载它。只改那个文件是没用的，必须 `export`。

### 第 3 步：dry-run（不联网、不写盘）

```bash
python3.12 -m data_factory.reasoning_teacher --config configs/data_factory.json --input tests/df_fixtures/teacher.json --root /tmp/df-smoke --resume smoke-1 --dry-run --limit 1
```

预期：输出 `{"mode": "DRY_RUN", "network_calls": 0, "writes": 0}`。这步是确认配置和输入能读。

---

## 三、冒烟命令（我帮你跑，或者你按下面跑完把结果发我）

### Smoke 1（必做）：teacher live，1 次调用，走 reasoning / 学校 API

```bash
python3.12 -m data_factory.reasoning_teacher --config configs/data_factory.json --input tests/df_fixtures/teacher.json --root /tmp/df-smoke --resume smoke-1 --live --limit 1
```

* 路由：`high_level_decomposition` → `reasoning` → `UNIVERSITY_*`
* 消耗：1 次调用，`max_total_calls` 上限是 20，失败的尝试也扣预算、不退
* 成功标志：输出 `{"mode": "live-proposal-only", "proposal": {...}}`，且没有 `ERROR`；`proposal` 里是待审核的 proposal，不是训练数据
* 注意：`--live` 会自动把 `network_enabled` 置成 true，不用改 `data_factory.json`

### Smoke 2（选做）：discover live，1 次调用，走 bulk / FreeLLMAPI

只有你提供了 `FREE_LLM_*` 才做：

```bash
python3.12 -m data_factory.discover_projects --config configs/data_factory.json --input tests/df_fixtures/project.json --root /tmp/df-smoke --resume smoke-discover-1 --live --limit 1
```

* 路由：`project_discovery` → `bulk` → `FREE_LLM_*`
* 成功标志同上，输出是 proposal + `review_status: pending`，不是“已发现可用项目”

### Smoke 3（必做，离线）：reverse 静态提取，不联网

```bash
python3.12 -m data_factory.reverse_translate --config configs/data_factory.json --input examples/roundtrip.py --root /tmp/df-smoke --resume smoke-reverse-1 --context slice
```

* 这步不加 `--live`，不消耗 API 预算，验证本地 AST 提取 + validator 能跑通
* 成功标志：输出里有 `bundle_ref`、`validation`、`coverage`，`context_note` 会提示 slice 回退 full，这是正常的

### 不要跑的命令

```bash
# 别跑：--live 时 --input 必须是 JSON，传 .py 会报 JSON 解析错
python3.12 -m data_factory.reverse_translate --input examples/roundtrip.py --live
```

`--live` 的输入是 `parse(text)`，也就是 `json.loads`，只有 `teacher.json / project.json / primitive.json` 这种 JSON fixture 能走 live。`reverse` 的 live 需要一个 `reverse_patch` JSON，现在没有现成的 fixture，所以 live 只测 teacher 和 discover 就够了。

---

## 四、冒烟通过的标准

同时满足下面 4 条，才算通过：

1. 离线 57 项测试全绿
2. dry-run 返回 `network_calls: 0`
3. Smoke 1 返回 `live-proposal-only`，没有 `ERROR`，proposal 能通过本地 Schema 校验
4. Smoke 3 返回 `validation` 结果，`bundle_ref` 能读回

下面这些**不算**通过，也不算失败，是设计如此：

* proposal 的 `terminal` 是 `UNKNOWN`，不是 PASS
* `training_eligible` 是 `false`，正式导出是 0 行
* discover 返回的 commit / has_tests 是 UNKNOWN，要人工补 commit 固定和测试复现证据

---

## 五、跑完把什么发给我

把下面 3 样发我，我来判断，不用贴 KEY：

1. 你选的路 + BASE_URL + MODEL（文字就行）
2. 每条冒烟命令的完整输出（JSON），或者 `/tmp/df-smoke` 下的 `records.jsonl` / `report.json` 关键行
3. 如果报错，把 `ERROR` 那行的 `category` 和你跑的命令贴给我就行，不用贴完整堆栈里的 key

我收到后会核对：调用次数有没有超、proposal 有没有过 Schema、有没有触发付费、validator 的 gate 是什么。

---

## 六、常见报错对照表

| 报错 | 原因 | 怎么办 |
|---|---|---|
| `network disabled` | 没加 `--live`，默认 `network_enabled: false` | 加 `--live` 再跑 |
| `credential missing` | 对应路的 `*_API_KEY` 没 export，或 export 在另一个终端 | 在同一个终端重新 export，再用 `[ -n "$UNIVERSITY_API_KEY" ]` 检查 |
| `paid routing requires explicit opt-in` | 走了 precision（DeepSeek）但没开付费 | 第一次别走 precision，改走 reasoning |
| `paid budget exhausted` / `call budget exhausted` | `max_paid_budget: 0` 或 `max_total_calls: 20` 用完了 | 停下来，先发我看，别自己改大预算 |
| `endpoint must not contain credentials` / `HTTPS endpoint required` | BASE_URL 里带了 key、query 或不是 https | BASE_URL 只留 `https://host/path`，key 只放环境变量 |
| `request timeout` / `retry budget exhausted` | 对端超时或 429/5xx | 等一会儿再试 1 次，别连续重试，失败也扣预算 |
| `Expecting value: line 1 column 1` | `--live` 时传了 `.py` 文件 | 换成对应的 `.json` fixture，见第三节“不要跑的命令” |
| `GitHub network access disabled` | discover 想调 GitHub API 但没开网络 | discover 的 live 只测 teacher proposal，不直接调 GitHub 搜索；真要搜项目要另走 `github_search`，先别做 |

---

## 七、冒烟之后，下一步是什么（先知道，不用现在做）

1. 10–20 个单元独立审查试验：每个候选项目人工固定 commit、验证 license、跑通测试
2. 冻结污染排除表：CoderEval / BaxBench / BackendForge 排除 + lineage / clone 分组
3. M2 snapshot / 晋升证据、M3 Runner / 证据 / 安全边界（BLOCKERS.md 第 1–3 条）
4. 只有上面都过了，才开批量。批量前要把 `max_total_calls` 和 `max_paid_budget` 有意改大，并做好成本预留

---

## 附：配置文件现状（不用改，知道就行）

`configs/data_factory.json` 现在是：

```json
{
  "network_enabled": false,
  "paid_provider_enabled": false,
  "max_paid_budget": 0,
  "max_total_calls": 20,
  "max_retries": 2,
  "timeout_seconds": 30,
  "providers": {
    "bulk": {"base_url_env": "FREE_LLM_BASE_URL", "api_key_env": "FREE_LLM_API_KEY", "model_env": "FREE_LLM_MODEL", "paid": false},
    "reasoning": {"base_url_env": "UNIVERSITY_BASE_URL", "api_key_env": "UNIVERSITY_API_KEY", "model_env": "UNIVERSITY_MODEL", "paid": false},
    "precision": {"base_url_env": "DEEPSEEK_BASE_URL", "api_key_env": "DEEPSEEK_API_KEY", "model_env": "DEEPSEEK_MODEL", "paid": true}
  },
  "routing": {
    "project_discovery": "bulk",
    "simple_reverse": "bulk",
    "primitive_normalization": "bulk",
    "high_level_decomposition": "reasoning"
  },
  "discovery": {"goal": "Python small backend utilities"}
}
```

冒烟不用改这个文件。`--live` 会临时开网络，付费路要改配置才能开，第一次别开。

---

## 补记（2026-11-28 冒烟实测）：先建 venv，否则 `httpx` 缺失

实测发现：系统 `python3.12` 里没有 `httpx`（只有 `jsonschema 4.10.3`），直接跑 `python3.12 -m data_factory...` 会在 import 时报 `ModuleNotFoundError: No module named 'httpx'`，连 `/tmp/df-smoke` 都不会创建。`unittest` 也会因此只跑 34 项、1 个 ERROR，不是报告里的 57 项。

原因：Ubuntu 24.04 是 PEP 668 外部管理环境，`pip install --user` 会被拦；README 里那句 `python3.12 -m pip install -r configs/requirements-data-factory.txt` 照抄也会撞墙。按你“每项目独立 venv、禁全局 pip”的规矩，正确做法是建 venv：

```bash
cd ~/SSLM/behavior-prototype-data-factory-v0.1/behavior-prototype
python3.12 -m venv .venv-df
.venv-df/bin/pip install httpx==0.28.1 "jsonschema==4.26.0"
```

（已装好，实测 `httpx 0.28.1`、`jsonschema 4.26.0`；`datasets` / `pyarrow` 只是导出用的重依赖，冒烟不需要，先不装。）

装好后手册里所有的 `python3.12 -m ...` 都改成 `.venv-df/bin/python -m ...`。实测：`.venv-df/bin/python -B -m unittest discover -s tests` 是 57 项 OK（skipped=1），dry-run 返回 `DRY_RUN`、`network_calls: 0`，exit 0。

另：模型名已纠正，`deepseek-reasoning` 是错的，正确是 `deepseek-reasoner`（11-14 实测 `/models` 返回的 5 个：qwen、claw、deepseek-chat、deepseek-reasoner、qwen3.8-27b）。

---

## 补记 2（2026-11-28）：长期用 .env，别每次 export（之前是我没想周全）

之前让每次 export 是错的，这是长期用的东西，就该一次填好。已经改好：

* `configs/.env` 已建好，权限 600，只有你能读，BASE_URL 和 MODEL 已填好，`UNIVERSITY_API_KEY=` 还是空的，等你填一次。
* `run-df.sh` 已建好，会先 `source configs/.env` 再用 venv 跑，实测 dry-run 已通。
* `.gitignore` 已加 `configs/.env` 和 `.venv-df/`，不会提交。

你下次开终端（不用特意为这个开机，什么时候方便什么时候弄，考试优先），只做一件事：

```bash
nano configs/.env
```

把 `UNIVERSITY_API_KEY=` 后面填上 key，保存退出。就这一次。

以后每次跑都不用 export，直接：

```bash
./run-df.sh -m data_factory.reasoning_teacher --config configs/data_factory.json --input tests/df_fixtures/teacher.json --root /tmp/df-smoke --resume smoke-1 --live --limit 1
```

KEY 不要贴进聊天、不要写进 `data_factory.json`，只留在 `configs/.env` 这一个文件里。

---

## 补记 3（2026-11-28 冒烟结果）：live 已通，但 deepseek-reasoner 会超时

* `.env` 已填好：BASE_URL `https://models.sjtu.edu.cn/api/v1`，MODEL `deepseek-reasoner`，KEY 已设置，权限 600；57 项测试 OK。
* `/models` 实测：HTTP 200，0.07s，KEY 有效；模型列表 `qwen、claw、deepseek-chat、deepseek-reasoner、qwen3.8-27b`，`deepseek-reasoner` 确实在列。
* Smoke 1（reasoner）失败：3 次尝试全是 `TIMEOUT`，每次 30s，共约 98s，`max_total_calls` 扣了 3 次。不是 401、不是模型不存在，是推理模型在严格 `json_schema` 下 30s 内回不来，`timeout_seconds: 30` 太短。
* Smoke 1（改用 deepseek-chat，只改本次运行，不改 `.env`）成功：`live-proposal-only`，`json_schema` 200，6.76s，360 tokens（274 prompt + 86 completion），action `REQUIRE`，exit 0。链路本身是通的。

结论：先拿 `deepseek-chat` 跑通流程；要上 `deepseek-reasoner` 得把 `timeout_seconds` 放大（例如 180s），或者接受它慢。预算 20 次已用 4 次（3 次超时 + 1 次成功）。

---

## 补记 4（2026-11-28 冒烟结果 2）：timeout 放到 180s 后 reasoner 通了，但很慢

* `timeout_seconds` 已从 30 改到 180（`configs/data_factory.json` 第 7 行）。
* 用 `deepseek-reasoner` 重跑：`live-proposal-only`，exit 0，通了。但全程 8 分 17 秒：前 2 次尝试各 180s 超时，第 3 次 132.4s 才返回 200。
* 这次 proposal 质量比 deepseek-chat 的好：action `REQUIRE`，问的是“取消订单的业务规则是什么？”，理由是任务描述只说了 cancel order，取消政策是缺失的独立事实。Token 2653（353 prompt + 2300 completion），chat 那次只有 360。
* 预算：20 次已用 7 次（30s 时 3 次超时 + chat 成功 1 次 + 180s 时 2 次超时 + 1 次成功）。
* 结论：reasoner 能用，但一次调用最坏要 9 分钟（180s×3 次重试），批量时要算好时间和预算；平时冒烟/调试先用 deepseek-chat（7 秒），reasoner 只留给真正需要推理的步骤。

---

## 补记 5（2026-11-28 试产开工状态）：已到试产开工，不是正式批量

* M2 快照 v0.1、污染排除表 v0.1、开工清单 v0.1 已写进 `reports/data_factory/`。
* 57 测试 + D1 Oracle 6 项复验全绿。预算 20 次已用 7 次。
* Qwen3.5-4B 部署不在开工路径上，拯救者关机，之后做基线时再部署。

---

## 补记 6（2026-11-28 3 单元试验）：真实试验 3/3 FAIL，是协议错配

* 第一轮作废：输入带了期望 actions，模型原样抄回，不能当证据。
* 第二轮真实：只给任务 + base_revision，chat 3 次都提 DECOMPOSE 空 params，
  rationale 是对的（单函数不用拆），MockRunner 全判 FAIL invalid decomposition。
* 修法：先改提示词（DECOMPOSE 必须 ≥1 个 child），不放宽门；详见
  `reports/data_factory/TRIAL_3_UNITS_v0.1.md` 与 `TICKETS_M3_EXPORT_v0.1.md`。
* 附带：live 路径不切可见片，冒烟 fixture 的 reference/hidden_tests 占位字段
  被原样发出去了（无真秘密），工单 A 修。
