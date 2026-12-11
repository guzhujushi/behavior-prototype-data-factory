# 门1：12候选晋级资格逐项核对（2026-12-11）

## 结论总表

**按现有材料，12项目前均不能完成 Verified 晋升，因而均不能完成 Reusable 晋升。不是12项行为测试失败，也不是污染项重新不合格。** 污染按用户已批“有界证据 + 缺口明确披露”已满足；生产接口表达不一致必须最小修正后才能如实接入，不能把有界结果填成 clean。修改仅提案，本次不实施。

本报告区分：实质证据已有、尚需受信审核/制成合规 artifact、生产门禁表达阻塞。旧报告以缺失 semantic-kernel 晋升定稿为阻塞的理由不再成立：[TODO 门1](../../TODO.md)现文为“门 1 与 semantic_kernel 晋升是两条独立轨道，互不阻塞”。不改写历史报告。

## 判定依据与共同缺口

- [primitive-decisions.md 晋升阶梯](../../docs/primitive-decisions.md)原文：“Verified 需要：独立 PASS 测试、允许的许可、绑定 candidate 的当前排除表证据。”“Reusable 需要：独立 PASS 复用证据。”不要求外部部署，不把正式安装/认证前置到 Reusable。
- [primitive_ingest.py `_verified_evidence_problem`](../../data_factory/primitive_ingest.py)原文 `payload.get("status") == "PASS"`、`payload.get("independent") is True`、`payload.get("status") == "allowed"`；三类 artifact 均须绑定 candidate。补证文件顶层 kind 是汇总审核类别，不是该函数消费的逐候选 test/license/contamination artifact。
- 同函数原文 `payload.get("status") == "clean"`、`payload.get("exclusion_table_sha256") == table_sha256`、`payload.get("matches", []) == []`。注意缺失 matches 目前也会按空列表处理；这不是无界清洁的数学证明，但接口没有表达批准范围和已知缺口的分支。
- 同文件 `_reuse_evidence_problem` 原文 `payload.get("independent") is True`；`promote` 原文 `expected = {"Verified": "Candidate", "Reusable": "Verified"}`，且重查当前排除表、snapshot、历史摘要和受信 authority。只补 JSON 字段不等于受信审核通过。

共同缺口 V：逐候选确认独立测试及其受限契约对应关系、形成受信 candidate-bound test/PASS/independent artifact；许可目前全为 REVIEW_REQUIRED，需按明确晋升用途核对原许可及保留义务并形成 license/allowed artifact；污染需真实有界 artifact 接口。现有5778项通过是实质行为证据，不要求无理由重跑或证明无限输入。

共同缺口 R：先完成 V；复用现有4个消费流程、独立写定预期及12个负对照，审核独立性、域和候选绑定后形成 reuse/PASS/independent artifact。现有 `research-consumer-PASS` 不是接口的 PASS；不能仅改名或凭测试数批准。没有依据额外要求第三方或外部业务部署。

契约/Provider：TODO要求逐项核对，但上述机械晋升函数没有单独的 Provider PASS/完整全域证明条件。研究Provider尚非生产适配器应披露，不以正式安装要求代替晋升条件；需确认受限域与原candidate契约一致，不能以缩域测试掩盖较宽声明。

## 12项逐项核对

下表“不能”均指以当前证据和现行接口不能晋升；不是永久否定。各行同时适用 V/R，污染均已按有界政策满足。检查数字来自历史 execution，非本轮重跑。

|候选 / 完整ID|Verified|Reusable|许可现状|已有行为证据及逐项仍需核清|复用|
|---|---|---|---|---|---|
|strip_syntax<br>dcf34f65a4e57036af5726fb9690fd2b2bd3cd918da88e8a438c4d8a5b6a183e|不能（V）|不能（V+R）|MIT / REVIEW_REQUIRED|15项、失败0；域：精确 str；按原函数词法操作，不等价 Python 解析器；行为/异常：返回精确 str；只移除各关键词首次出现；存在占位串碰撞；需核清：12 模块/成员组合及占位串与重复关键词边界；非全 Unicode 域；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|normalize_from_import_string<br>4d20c80014b9926aa9fac6199f69cb693c04280d07bc1b91bd18795218397f2b|不能（V）|不能（V+R）|MIT / REVIEW_REQUIRED|14项、失败0；域：精确 str；按源码文本变换，不等价 Python 解析器；行为/异常：返回精确 str；空串结果为单空格；需核清：12 模块/成员组合、空串；非全空白/语法域；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|bound<br>b42e1bb6d0a447856a081645ff911e76c7fa27216d658576c6fea3a2f528d44f|不能（V）|不能（V+R）|MIT / REVIEW_REQUIRED|1356项、失败0；域：三个精确 int，显式 m<=M；M 不得为 None；行为/异常：返回三值排序中位值；无域内异常；需核清：1350 个有限网格；不覆盖任意大整数资源上界；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|wrap<br>a096380951765d459e51aa7c732c273c0d63f07653ab8feee25669e50f825d56|不能（V）|不能（V+R）|MIT / REVIEW_REQUIRED|2244项、失败0；域：三个精确 int，m<M；x 距边界至多十个周期；行为/异常：保留闭区间两端；域内最多十次修正；需核清：2240 个网格；m>=M 不调用，原始函数对该域没有机械门禁；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|absolute_url<br>0a033b465f36d9a7079c20b1e54d5d68dc8d7de791fa282e9b633aca40ed9e37|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|12项、失败0；域：两个精确 str；urlparse 可解析的受限 URL；行为/异常：有 scheme 保持输入，否则按 urljoin；畸形 IPv6 ValueError；需核清：9 路径组合及绝对URL/异常；并非独立 RFC 全域验证；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|prepend_www<br>a5e1ee5513b8adfb6a746311693dc2f35f3e3d8c7d8b4bc4c0ae0417c33554e8|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|8项、失败0；域：精确 str；受限可解析 URL；行为/异常：向 netloc 加 www.；非安全验证；畸形 IPv6 ValueError；需核清：6 scheme/host组合及异常；userinfo/相对地址其他语义未验证；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|is_insecure_scheme<br>f6226d1be1f73e2cd1aff690705c57227e1a7e1c9f1eda72bb4a9ae8d5335a1a|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|53项、失败0；域：两个精确 str；任意文本按原式精确大小写比较；行为/异常：仅检测跨到 file 与 https→http；不等于通用安全策略；需核清：7x7 有限 scheme 表；未声称安全认证；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|update_scheme<br>ee6f6306c3764c1f40847a570e3700714ca7c085a201cfc8133254ac4859b1d9|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|26项、失败0；域：精确 str,str,bool；受限可解析 URL；行为/异常：按 force 和目标形态取当前 scheme；畸形 IPv6 ValueError；需核清：24 组合；未覆盖全部 scheme/path/query/fragment 交互；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|url_equal<br>05c0f7cc336d158f7534da35032e87dc73622d68c1d0fb655d83e7c27d6ab296|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|386项、失败0；域：两个精确 str，六个精确 bool；受限可解析 URL；行为/异常：六个分量相等或对应ignore；畸形 IPv6 ValueError；需核清：6差异分量x64开关；非 URL 语义等价/默认端口归一化；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|url_concat<br>ee875899bdae2e6546275dd72f96486d6e9076cdeb598b63eab8f9c65bce7e4f|不能（V）|不能（V+R）|BSD-2-Clause / REVIEW_REQUIRED|20项、失败0；域：两个精确 str，恰好 base 与一个 part；无 kwargs；行为/异常：默认 allow_fragments=True；part 去首尾/后拼接；畸形 IPv6 ValueError；需核清：18组合；原始 *parts/**kwargs 的其他调用不计受限 Provider；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|diff_day<br>4d786bcbad900b63a306fddddf6beb92fc4b5267c789d8be9ffe9b4db4913e37|不能（V）|不能（V+R）|BSD-3-Clause / REVIEW_REQUIRED|1605项、失败0；域：两个精确 str，有效 %Y-%m-%d 日期；本轮测试固定有限日期集；行为/异常：end.ordinal-start.ordinal；非法日期 ValueError；需核清：日期网格1600；未证明所有 str 解析/资源边界；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|
|get_q_date<br>d9b227b8f9fb6801c1e144adbc4735bfed66a0361df225591a091d3b9a326f66|不能（V）|不能（V+R）|BSD-3-Clause / REVIEW_REQUIRED|39项、失败0；域：两个精确 int，quarter 1..4；year 原函数不验证有效日历域；行为/异常：str(year)+季末后缀；域外 quarter KeyError；需核清：32 组合含负/超界年份，输出不保证有效 ISO 年份；完整异常/效果与资源边界仍须核对受限契约；不改历史不完整契约|已有研究消费及替换检出；待R审核|

## 逐项原文证据索引

- [strip_syntax](a2-candidate-production-20261206/sources/09-_parse_utils.py)，符号 `strip_syntax`，源码路标 27；原文 `def strip_syntax(import_string: str) -> str:`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=strip_syntax]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [normalize_from_import_string](a2-candidate-production-20261206/sources/09-_parse_utils.py)，符号 `normalize_from_import_string`，源码路标 153；原文 `def normalize_from_import_string(import_string: str) -> str:`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=normalize_from_import_string]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [bound](a2-candidate-production-20261206/sources/04-acrobot.py)，符号 `bound`，源码路标 410；原文 `def bound(x, m, M=None):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=bound]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [wrap](a2-candidate-production-20261206/sources/04-acrobot.py)，符号 `wrap`，源码路标 389；原文 `def wrap(x, m, M):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=wrap]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [absolute_url](a2-candidate-production-20261206/sources/05-url.py)，符号 `absolute_url`，源码路标 4；原文 `def absolute_url(baseurl, url):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=absolute_url]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [prepend_www](a2-candidate-production-20261206/sources/05-url.py)，符号 `prepend_www`，源码路标 12；原文 `def prepend_www(url):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=prepend_www]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [is_insecure_scheme](a2-candidate-production-20261206/sources/05-url.py)，符号 `is_insecure_scheme`，源码路标 21；原文 `def is_insecure_scheme(current_scheme: str, target_scheme: str) -> bool:`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=is_insecure_scheme]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [update_scheme](a2-candidate-production-20261206/sources/05-url.py)，符号 `update_scheme`，源码路标 28；原文 `def update_scheme(current: str, target: str, force: bool = True) -> str:`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=update_scheme]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [url_equal](a2-candidate-production-20261206/sources/05-url.py)，符号 `url_equal`，源码路标 67；原文 `def url_equal(`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=url_equal]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [url_concat](a2-candidate-production-20261206/sources/05-url.py)，符号 `url_concat`，源码路标 104；原文 `def url_concat(base, *parts, **kwargs):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=url_concat]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [diff_day](a2-candidate-production-20261206/sources/03-dateu.py)，符号 `diff_day`，源码路标 65；原文 `def diff_day(start=None, end=None):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=diff_day]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。
- [get_q_date](a2-candidate-production-20261206/sources/03-dateu.py)，符号 `get_q_date`，源码路标 124；原文 `def get_q_date(year=None, quarter=None):`。对应 [契约证据](gate1-qualification-20261208/contract-errors-effects.json) `rows[symbol=get_q_date]` 的 `restricted_domain`、`observed_errors`、`missing`；以上表逐项引用其原文。

## 污染门禁：需要修改，最小提案（未实施）

证据：[contamination.json](gate1-qualification-20261208/contamination.json)每项 `status: SATISFIED_BOUNDED_STANDARD`、`matches: []`、`gaps`；披露 BackendForge 56、CoderEval 53 原始 revision 未证实，以及训练截止日/最终时间窗待定。不是 clean；不能要求先补齐这些已批准披露的缺口才计污染通过。

必要性：只保留现有 clean 分支会阻断真实表达；把旧字段改填 clean 会失真。最小改动为 `_verified_evidence_problem` 增加独立的有界状态分支，保留原 clean 分支与所有其他门槛。不改 candidate、历史证据或历史晋升，不自动写晋升、不自动准入。

建议有界 artifact：`kind=contamination`、独立状态 `SATISFIED_BOUNDED_STANDARD`、candidate_id及candidate摘要、当前 exclusion_table_sha256、显式 matches=[]、检查范围及方法/结果引用与摘要、非空缺口清单、批准决定引用与摘要、批准适用范围。批准绑定候选/范围和允许披露缺口，由既有受信审核 authority核验，不能仅凭模型提供 decision_ref 或布尔 accepted 自授权。不针对12个符号硬编码，不把一次决定推广到其他候选。

保持实际命中排除表直接拒绝；当前表摘要不符、缺字段、未获对应范围批准、缺口未披露、证据摘要变化均拒绝。有界分支显式要求 matches 字段且为空，不复用缺失默认空值。Reusable仍经既有 Verified 证据复核，不能绕过污染检查。

Schema是否需要改：本次未证明现有Schema限制该artifact状态；门禁变更必需，Schema变更不是已证实必需。实施前追踪Store artifact及其实际schema：若通用payload已可携带这些字段，仅增加局部结构校验，不改冻结BIR/BCS或primitive wire；若确有枚举/封闭结构限制，仅扩展对应污染证据结构，先另行审定，不泛改schema。

拟验收：有界且批准范围/摘要匹配正例；缺批准、伪造批准、非空matches、缺matches、旧排除表、篡改缺口、错误candidate负例；原clean路径回归；Reusable重检和不可跳级回归。工程实施后按项目要求跑全量双模及D1/D2；本次不实施这些测试。

## 下一步与本次边界

1. 审定上述最小污染表达方案，再单独实施验收，不把本报告当实施授权。
2. 逐项完成V的用途许可审核、受限契约/测试与Provider对应关系审核；复核已有研究消费者的独立性，形成R证据。不额外等待semantic-kernel定稿，不强制外部部署。
3. 未来仅对达标项逐级晋升；Reusable不等于Admission、Installation或正式训练资格。

本次只新增本报告；未调用promote、未写Store、未改代码/schema/配置/测试/历史报告/TODO。不核发晋升或安装。未重跑第三方代码、全量双模、D1/D2或冻结审计；历史72、5778及558双模数据仅引用既有报告，不冒充本轮验收。测试改动、跳过、放宽均无。BIR/BCS机制改动：无。
