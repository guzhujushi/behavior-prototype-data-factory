# Data Factory 架构解阻与生产路线重规划

2026-12-12，研究基线 `f471db3d641d2a67454b382bdd0f3690bbc76ae0`。本地 HEAD 与本轮 `git ls-remote origin refs/heads/main` 一致。本文是决策稿。执行队列仍以根目录 TODO 为准。

## 结论与能力账

**先处理两个能改变排期的事实。** 第一，核心目录里已有 10 个在本机通过种子链接和认证的纯操作，足以着手审核组合能力清单；每个真实任务仍缺自己的授权契约、独立验证与运行收据。第二，B3.4 把安装状态带到了 Validator 的部分调用点，lowering、检索、执行 worker 和最终独立证据消费仍有断点。只签 G4 或再跑一次已有候选测试都不能产生第一条可重放生产轨迹。

建议保持“三门后一次验收十题”，将门内范围收敛至经批准的首批能力集合（路线 B，待决定）。若维持原决议（A），仍可立即整理门 1 受信材料、在种子上实现通用 W5、准备 C2a 离线入口。chain 的正式正例继续作为独立研究里程碑。本文中的“0”限于指定 Store、当前验收或本次运行；未执行的实验没有通过率。

|对象|已经达到的层级|距下一层差什么|可核证据|
|---|---|---|---|
|发现与入库|A1 按有界政策真实验收，A2 真实暂存 12 个|候选逐个审核；A1 扩量另决|TODO A1 “按此标准计为已满足”；primitive_mining.stage → ingest。主 Store 本轮只读分组 primitives 12、projects 11、review 94，其余频道无行|
|门 1|72 次固定检查、5,778 次新增有界检查全过，4 个研究消费流程，12 个替换均检出|当前 Verified、Reusable 各 0；受信审核并逐级写入才产生事件|[原始证据复核](GATE1_PROMOTION_EVIDENCE_20261208.md)、[消费实验](GATE1_QUALIFICATION_SUPPLEMENT_20261208.md)、[逐项证据索引](GATE1_CANDIDATE_PROMOTION_AUDIT_20261211.md)|
|污染门禁|已实现且工程验收通过|逐候选装配材料和授权，保留已披露缺口|[实现与首轮失败、恢复记录](GATE1_BOUNDED_CONTAMINATION_IMPLEMENTATION_20261211.md)，`_bounded_contamination_ok` 要求显式空 matches|
|门 3|B2 的事务安装与撤销；B3.1 账本、B3.2 精确内置域、B3.3 控制流、B3.4 已安装调用/效果接口，均有工程验收；有 CPython 独立事件对照|B3.4 隔离正例 formal=False；新正式安装、正式 E3 与真实 worker 闭环未证实|[B2](GATE3_B2_IMPLEMENTATION_20261208.md)、[状态账本](GATE3_B31_STATE_LEDGER_20261208.md)、[迭代 Profile](GATE3_B32_ITERATION_PROFILE_20261208.md)、[跨调用](GATE3_B33_CONTROL_FLOW_20261208.md)、[正式消费者的隔离验收](GATE3_B34_INSTALLED_PROTOCOL_20261208.md)|
|种子、扩展与新装|核心 12 项中 10 项通过两种探针。DF 有 14 项 EXTRA 扩展。A2 新增正式绑定未证实|三者应分列；每题还须在真实域完成 Runtime 与 Oracle 验收|下节的实际调用与复现方法|
|G4/M7、W5、语义晋升|G4 准备、W3 的 9/3/0 已记录；历史卷宗 admitted=false；晋升标准定稿|M7 仍 BLOCKED，EFFECT/FUNCTION 尚需闭合，独立证据汇入未实现；没有实际晋升提交|[G4 准备末节](G4_CHAIN_ADMISSION_PREP_20261205.md)、[晋升标准 §3](../../docs/semantic-kernel-promotion-criteria.md)|
|C1、C2a、C3|有多步引擎、隔离执行与历史试验；正式 Store 可证实新增任务 0，首轮十题的真实教师轨迹 0|版本化 manifest、统一批次入口、真实免费调用和逐题证据|[C1 复核](C1_TEST_ACCEPTANCE_20261207.md) “49 项全部通过”仍无十题清单；[C2 入口](C2_TEACHER_ENTRY_AUDIT_20261206.md)|
|验收基线|最近完整双模各 564 项，563 过、既有 DF_T21 跳过，D1 10/10、D2 6/6、冻结 0 违规|以后每个代码工单重新跑；本研究只新增报告|[恢复后的验收日志](gate1-bounded-contamination-20261211/)|

据此纠正执行口径：TODO 头部 460 与标准文件 C3 的 558 各有历史日期；C1 中“A1 保持 HOLD”已被 12-08 决定覆盖；12-11 逐项审计建议的污染接口已实施。B7 仍开放。门 1 的真实剩余工作不含等候 semantic_kernel 标准。B3 原提案中的未来时以 B2/B3 验收为准。原始计划与决定保留。[决议总表](../../docs/decisions.md) · [脚本分工](../../docs/scripts-decisions.md) · [四脚本入口](../../DATA_FACTORY_README.md)

## R1　从候选到执行的实际调用链

|交接点|源码符号与原文|判断与最小接线|
|---|---|---|
|取源 → 暂存 → 晋升|data_factory/primitive_mining.py 的 checked_source、stage；primitive_ingest.py 的 promote：“Apply one audited promotion using only explicit trusted authority and evidence”|对 blob、候选和证据寻址，逐级重验。Reusable 后另开准入卷宗。|
|准入 → 安装 → 绑定|behavior_proto/installation.py 的 put、install、resolve、bind_call、check_call；失败原因 “admission not authorized by external trust root”；resolve 返回 “formal: not self.isolated” 的状态|安装事务核 scope/current/撤销；descriptor 绑定源、bundle 与节点。必须把外部批准交给受信应用。resolve 成功只说明当前记录合法。|
|检索 → 链接|data_factory/retriever.py 的 BM25Retriever 用 `deepcopy(dict(catalog))`；behavior_proto/primitive.py 的 link_primitives 仅在 `registry is not None` 时检查登记项，旧路径成功信息为 “catalog compatibility with fixture-tested provider”|索引可用受信解析结果建只读视图，带 state_digest；命中只透露公共契约，BIND 时取当前事实并重查，不以检索授权。|
|认证 → 规范化|behavior_proto/primitive_semantics.py 的 certify 核对 `deps['contract'] != catalog.get(ref)` 后递归走种子；`if pin is None or ref not in SOURCES` 则 UNKNOWN。native 还核 NATIVE_TARGETS。protocol_installation.py 的 certify_protocol 要求 `source-context:` 入口和独立证明；“profile/ledger proof; source and provider not executed”|三种策略足以做首轮分类。扩展或 native 实现、pin、证明和执行地址仍需有信任来源；不加第四个“测过即 PASS”策略。复杂算法无匹配证明就留在候选。|
|验证 → lowering|ValidatorAdapter.check 可传 installation_registry/calls/protocol_context。reverse_translate.reverse 构造 adapter 时仅有 stateful_dossiers 等；behavior_proto/lowering.py 的 lower 重调 validate，参数不含 registry/calls/source_context；目标为 NATIVE_TARGETS 或 expansion(ref)，缺失报 “semantic lowering unavailable”|将调用点上下文从受信调用方一直传到重验和生成；lower 成功条件允许 final UNKNOWN，产物须再经独立业务验收。|
|执行 → 终局|data_factory/adapters/execution_v012.py 的 PureExecution.bind 核 `identifier not in stdlib_v012.IMPLEMENTATIONS`、allowed_primitives、效果与两个固定 entry；stdlib_v012.registry 拷贝核心表后加入 `evidence_status='UNTESTED'`。workspace_v012.Workspace 在 CLOSE 检查 current evidence|当前没有接受任意新受信包并动态执行的完整路径。应用提供版本固定的本地实现清单，worker 用同一 installation digest 解析，禁止从候选字符串任意导入。过期、撤销或无法解析即停止。|

另有两个容易漏掉的消费者。behavior_proto/installation.py 的 release_guard 对非种子策略或与全局 CATALOG/PROVIDERS 不一致的记录返回 “protocol/seed certification not established”；它缺少状态调用点，不能把一个节点的状态认证汇报成全局 PASS。发布时应报告“当前安装有效”和“已认证调用范围”两栏。data_factory/adapters/execution_worker_v012.py 的 main 对组合计划执行 `IMPLEMENTATIONS[step['primitive']]`，而 kind=bir 分支另行运行已校验的编译产物。替换绑定器却不改 worker 会在真正运行时失败；BIR 入口的可用性也不能证明已动态加载 Provider。

本轮在 .venv-df 对每个 `behavior_proto.primitive.CATALOG` 项，以目录声明输入调用 `link_primitives(ref,row['inputs'])` 与 `certify(ref)`。两者均 PASS 的是 int.absolute、int.increment、int.clamp_nonnegative、int.checked_divide、int.to_text、str.strip、str.upper、str.length、list.int_count、list.int_sum。db.lookup 与 file.read_text 两者均 UNKNOWN。声明输入探针没有执行 Provider，也没有为某题签发正式安装。建议首批能力审核使用 **str.strip → str.length → int.increment** 等可类型组合的种子；任务语义是否真的要求每一步，须由独立契约与删除一步的反例证明。新 12 项和 provisional 扩展暂不列入首批依赖。

**第一条纯函数路径。** 选 Streamlink 的 is_insecure_scheme，源码只比较两个形参和三个常量，受限为精确 str，无解析器依赖。先绑定版本与长度/资源界，核实原声明后封装独立真值表：按每个参数与 file/http/https 的相等类及其补集划分，证明比较运算在每个类上恒定，再对所有类对核结论。53 个旧检查可作重放样本。独立 reviewer 核对该划分、输出 bool、效果/异常和实现对应关系，再逐级晋升。单卷批准后 install 固定 expansion、Provider、契约与证明；检索→绑定→同一 Validator→lower→隔离 worker→独立业务 Oracle→CLOSE；替换常量、互换参数、版本漂移和撤销均应拒绝或由负例检出。资源上界必须被调用点和执行器共同执行。

**第一条有状态路径。** [P4.2 能力审查](P42_CAPABILITY_AUDIT_20261205.md) 中旧宽域有 “possible_call / possible_exception / unknown_shared_effect”。新建精确嵌套内置整数序列的版本化范围，证明不可达转移，核构造、推进、共享引用、耗尽、异常与终局义务；先在隔离证据区做源/IR/参考机三方对照，独立生成 E1/E2/E3，后由用户逐卷裁决。B2 正式 install 后 B3.4 源码重绑定，W5 聚合与真实 worker 使用相同版本和调用点，运行 M7 正反例，再核 flatten 7/7 及独立 Oracle。有状态对象不能放进纯 JSON 当成已执行；要在单一 worker 会话内保留身份与消费顺序，并传回可审计事件。首个正式状态用例受 finite_bounds/literal_bounds 限制，不能由字面量正例推出带参数的 flatten 域已获证明。[B1 约束](B1_STATEFUL_PROTOCOL_CHANGE_PROPOSAL_20261206.md) · [B3 分期](B3_WORK_ORDER_PLAN_20261206.md)

## R2　按证明问题选择方法

现行 E1 只支持已观察的轨迹；E2 覆盖声明域内相关转移；E3 要在写明的假设下证明 IR 等价。[P4.2 §7](P42_FORMAL_STATEFUL_INSTALLATION_PROPOSAL_20261205.md) 明确 “E1 / E2 永远不是 IR 等价”。业务 Oracle 检查产物是否满足任务意图；即使成功证明源与 IR 等价，两者仍可能共同违反业务契约。

**优先做可独立复核的有界证明。** 为状态输入固定值域、内外序列种类、长度、别名拓扑、调用/观察操作与合法终局。对只含整数列表、无共享的子域，取整数域大小 k、内长上界 i、外长上界 o，内序列数 S=Σ(k^j, j=0..i)，输入数为 Σ(S^j, j=0..o)。若允许元组、别名、可重复推进或异常，须另外计入类型标签、引用图及事件；仅比较输入数就声称全转移覆盖会漏证。生产器分别解释原固定 CPython 源与实际 canonical IR/lowered 产物，记录值、可见状态、异常种类与发生时点。建立起始态关联，对每个可达状态与合法事件检查观测一致且后继仍关联；结束、异常、永久耗尽均检查。若只展开 N 步，必须证明 N 后闭合或将 N 写进受执行器强制的契约；无限状态需归纳不变式或可证的有限商。

检查器从受信域重建期望 case 集及转移，验证唯一键、完整性、实际输出和证书摘要，不能调用生成器的转移函数作为参考。独立规范作者、Oracle 来源与变异负例均留证。protocol_installation.certify_protocol 现核 `coverage['observed'] != coverage['expected']`、case_digest 的唯一性及 Oracle 源摘要；这些检查不能验证提交者自报 expected 就是数学上的全部，也不能证明两份不同摘要的实现独立。先补独立核验器，输出交原 Validator。输入数或转移数超过预先配置资源上限则 UNKNOWN，记录未覆盖集合。复杂算法优先循环不变式、终止度量与输入域证明；只能找到反例或能作差分时保留 E1/E2。

|方法与维护依据|本仓落点、最小实验|证据边界、接入成本及退路|
|---|---|---|
|SMT/SAT：Z3 的整数/布尔逻辑，官方维护库及 Python wheel，MIT，本地 CPU/原生库|接在 certify 外侧的证据生产器；把精确整数 clip 的规范和 expansion 独立编码，断言输出或异常不同，比较真实现与错一边界实现|SAT 给可重放反例；UNSAT 仅对编码和假设有效。一般 Python 回调、资源耗尽须单建模型。中等成本，固定 solver/选项/超时；重放同一 solver 仍信任其内核。优先独立枚举或小型可复核推导；需扩大现有 E3 方法集合时单独裁决。[Z3](https://github.com/Z3Prover/z3) · [发行](https://pypi.org/project/z3-solver/)|
|属性/状态机测试：Hypothesis，Python，MPL-2.0，持续发行；开发依赖与其传递包隔离|在 B3 的 CPython 对照与 PureExecution 外围生成状态操作，保存缩减后的最小事件串，注入“耗尽后复活”错误要求检出|低接入成本，受每例时限、例数、状态步数限制。适合差分与找遗漏；随机/定向样例不能核发 E3。退路为 unittest 固定反例与已有 1,296 条有限序列。[状态机文档](https://hypothesis.readthedocs.io/en/latest/stateful.html) · [发布与许可](https://pypi.org/project/hypothesis/)|
|符号执行/契约：CrossHair，有 Python 发行与基于 Z3 的后端，主要 MIT，含 Apache/PSF 等例外|在域受限且无外部效果的候选切片上给前后条件；试找 bound 的 m>M 反例，真实 CPython 重放。隔离进程和资源预算|中成本，动态调用、Python/C 扩展及路径爆炸限制搜索；无反例不能转 PASS。失败时退回有限枚举或手审谓词。暂只研究运行。[项目](https://github.com/pschanely/CrossHair) · [许可明细](https://raw.githubusercontent.com/pschanely/CrossHair/master/LICENSE)|
|抽象解释/契约推导：复用已有区间与引用域|primitive_semantics.prove_nonnegative 与 protocol_analysis 的路径合流；测入域、越界、未知别名。分支 join 保守取并，不能用一次执行缩域|低依赖，本地成本随分支/抽象状态增长；上界能排除不可达转移，通常不能给双向等价。精度不足保留 UNKNOWN 或分域。[Cousot & Cousot 原文](https://www.di.ens.fr/~cousot/COUSOTpapers/POPL77.shtml)|
|有界模型检查、逐程序 Translation Validation|采用每次翻译检查的思路，对 before/after 使用独立语义与具体域；归档反例、unroll 界及未决循环|Alive2 面向 LLVM，CBMC 面向 C/C++，引入中间前端反而新增 Python 语义假设。此轮仅借方法，无部署依赖。可证明有限展开内的性质；完整性须证明展开足够。退路为原域有限状态检查。[Alive2 原论文](https://web.ist.utl.pt/nuno.lopes/pubs.php?id=alive2-pldi21) · [CBMC](https://github.com/diffblue/cbmc)|
|切片/组合：标准库 ast、作用域与已有依赖图；LibCST 的 scope metadata 可作名称来源交叉核对|reverse_translate.analyze_slices 保留定义、导入、装饰器、自由变量；先对同名遮蔽及未知默认值比对，证据绑定模块环境；组合时逐边传递契约与效果|ast 随 CPython，PSF 许可，无新增包，线性遍历后做依赖闭包。CST 的位置/作用域信息不能证明运行时值与效果；目前不引入新 CST/CFG 框架。有歧义则整函数回退。[ast](https://docs.python.org/3.12/library/ast.html) · [LibCST 作用域](https://libcst.readthedocs.io/en/latest/scope_tutorial.html)|

上述实验全部可在证据侧执行，均无需改冻结 wire。库的近期维护以链接的发行/上游历史为据；本轮未安装求解器或测其性能。工单锁实际 wheel、传递许可、解释器与资源实测后才允许把结果纳入证据。对大型无限域程序，无可复核证明时不承诺通用全自动认证。

## R3　W5 与独立 Oracle 的最小交接

1. **效果。** behavior_proto/validator.py 的 FunctionCheck.run 遇到 `unknown_shared_effect` 发 EFFECT.BOUNDARY UNKNOWN；外部资源另发 EFFECT.POLICY FAIL。B3.4 的 certify_protocol 返回 `obligations: context.result['terminals']`、effects 与 context_digest。把每一条调用事实绑定到同一个 fid/node，按分支并集聚合读写、异常、生命周期与逃逸；只在所有相关来源有上界且义务已闭合时解除该来源的未知。任一未建模调用仍阻断，不全局清除 shared effect。
2. **局部。** validate 先报 P4.CONTEXT，再以 `c["function"] in (fid, None) and c["stage"] != "final"` 计算 FUNCTION.LOCAL。让底层规则消费事实，保留 gate_status 对 FAIL、UNKNOWN 的传播。同一 PASS 不能既当假设又当该假设的证明。
3. **终审。** 现为 `emit("EVIDENCE.INDEPENDENT", "UNKNOWN", ... stage="final")`。接收受信执行端只读回执，验证其覆盖契约的义务、版本、隔离、独立作者和实际终局；缺失或失效为 UNKNOWN，确证业务反例为 FAIL。封闭式回执存在不等于证明所有输入。保持函数级 coverage 与终审的不同用途。
4. **素材与权限。** 原源差分查翻译偏差；上游单测/doctest 按固定版本提取输入与已写定预期，在无秘密、无网络、只读环境执行，禁用任意 setup/外部服务，标来源与可能重合。属性样本须保留 seed/缩减反例。来自训练素材的预期或原函数运行输出只能作回归参考。独立业务 reviewer 按任务契约另写 Oracle、预先冻结案例/性质，用正确实现和定向错误实现检验；资格标注后才能用作终审。批量复用的是隔离执行器、收据格式和负对照规则，每题的期望单独审核。
5. **绑定与失效。** 回执键含源及依赖、bundle、节点、候选/合同/输入域/效果、Provider 与安装版本、Oracle/案例版本、环境含优化标志、工具及证明器摘要。收据只给 verifier，教师只能读公共契约/可操作反馈；私有源码与案例另存于访问隔离的执行端，禁止由 public Store ref 任意取回。先校验再运行，写回前再核当前版本，竞态产生 STALE；追加失效事件沿依赖边传到运行、缓存、任务和派生数据。旧收据保留以供历史回放。
6. **顺序。** 用已有纯种子先做一个正确返回和一个错返回、一个漏报共享写、一个撤销/替换 Oracle 负例；此通用入口与独立 E3 生产器均可在 G4 前准备。单卷签发后才能取正式安装收据；最终机制测试不能替代 M7 的真实正例。B3.4 数据结构的独立核验与 W5 的业务 Oracle 可共享来源绑定，分别记录判定目标。

## R4　十二个候选的处理矩阵

逐项读取主 Store 的 proposal.semantic_record、[契约/错误/效果](gate1-qualification-20261208/contract-errors-effects.json)、[Provider 实现与依赖](gate1-qualification-20261208/provider.json)、[许可原件绑定](gate1-qualification-20261208/license-use.json) 和[复用记录](gate1-qualification-20261208/independent-reuse.json)。下表数字是新增有界检查数；行对应同名源码符号，完整 candidate_id、源码引用和原文签名见[逐候选索引](GATE1_CANDIDATE_PROMOTION_AUDIT_20261211.md)。各行现状均为 Candidate。

|候选|已有域及证据|可立即制备/尚须处理；优先级|
|---|---|---|
|is_insecure_scheme|53，两个精确 str，大小写敏感|首选制备 test/reuse；用 R1 等价类审契约。“安全”用途仅限两个条件。|
|normalize_from_import_string|14，词法处理，空串返回单空格|可制备已有文本预期；少量补重复空白、点号，与原字符串语义核对。|
|strip_syntax|15，首次关键词、占位符冲突|制备现有证据，少量补重复词/占位符反例；若“保留标识符”声明被击破则拒原版。|
|bound|1,356，仅显式上下界|少量补 m>M 与 m=M 的契约判定、整数资源界。Store 只写“仅使用显式上下界分支”；m≤M 如是新增条件须开新版。|
|wrap|2,244，m<M，至多十周期|原 Candidate 已写入十周期，先制备有界证据；补机器可检查的入域和终止度量，避免把无效边界送入循环。|
|get_q_date|39，季度 1..4，整数转字串|可制备季度映射；少量补巨大整数转换限制与 KeyError 域外归属，无有效公历年保证。|
|diff_day|1,605，有效日期及非法日期异常|少量补闰年/边界与解析条件，按 CPython datetime 钉版；宽 str 解析主张暂缓。|
|absolute_url|12，urlparse/urljoin 与畸形 IPv6|证据可转制；若保持宽域需实质补齐解析、异常与版本；受限域另立契约。|
|prepend_www|8，6 种 scheme/host 组合及异常|暂缓宽域；核相对地址、userinfo 和无 netloc 的真实行为。|
|update_scheme|26，force、目标形态及异常|实质补齐带端口、绝对路径、fragment 与默认参数交叉，固定解析器后重作受限契约核对。|
|url_equal|386，六分量×64 开关|可制备已覆盖开关证据；实质缺同一解析域与异常的一致绑定。若需求为通用 URL 等价则拒该用途。|
|url_concat|20，base 与一个 part，无 kwargs|原候选已有限制；可制备受限调用证据。补尾斜杠、空 part 和 urljoin 域审核；通用可变参数 Provider 暂缓。|

**共同交付。** 逐行已有可形成证据的材料；无一行可立即写入晋升。审核人员核对原文与真实执行摘要，将 evidence 指向当时源码、候选和契约版本，单独制成 test/PASS/independent、license/allowed、contamination 的有界分支和 reuse/PASS/independent。后者可使用 import_inventory、instrument_panel、period_report、media_links 四个自编消费者；其独立预期与替换检出已构成研究消费，仍需核作者/来源、调用实际依赖及“预期先于输出”，无需第三方部署。production adapter、E3、用户 Admission 与正式安装是后面的关口。版本不符时保留父 ID，产生新提案、差异与新摘要，重新过 scope/排除表与审核；相同证据只按可验证的域包含关系复用。

**用途许可。** 4 份[固定版本原许可](a2-candidate-production-20261206/licenses/)覆盖四个来源。isort 与 Gymnasium 为 MIT，本地研究和修改可按授权进行，包含代码或实质部分的副本保留版权和许可。Streamlink BSD-2 对源分发要求保留条款，对二进制要求随文档/材料带声明；Tushare BSD-3 另禁未经许可用权利人名义背书。研究切片依赖依上表与 provider.json，urllib.parse/datetime/内置函数来自运行时；分发打包解释器还须核其许可及所含第三方声明。原模块 import pandas、Gymnasium 或同库配置不自动成为切片依赖，整包发布须另查完整依赖。当前目的仅本地验证与研究复用；复制源码进训练集、分发含源码的样本、发布权重、发布可执行 Provider 应分别登记材料形态、通知与来源义务，权重是否包含受保护表达未证实。应用批准、污染准入和训练授权各自独立。可立即审核本地范围；扩大用途时换 scope 并重审。[MIT](https://opensource.org/license/mit) · [BSD-2](https://opensource.org/license/bsd-2-clause) · [BSD-3](https://opensource.org/license/bsd-3-clause) · [Python 许可](https://docs.python.org/3/license.html)

## R5　固定分母复测与 Script 2 投入顺序

**实测从 2/361 升至 3/361 的是结构落入率。** 新增 boltons.funcutils.noop；其余是 iterutils.default_visit、timeutils._cardinalize_time_unit。三者在本次 Script 2 输出的 coverage 分别为 0/4、0/4、0/10。整批目前无法启动可信任务批量生产。

|复测量|当前值|分母/条件|
|---|---:|---|
|输入|361|more-itertools 184、boltons 177；与历史清单逐行比对 library/file/name/line 全等|
|语法映射|6,946/18,410（37.73%）；完整 3/361|选中单元 E+P+A；空检查的 syntax_coverage|
|成功切片、完整结构|360/361；3/361（0.83%）|切片且 BIR 递归无 unsupported；两库分别 0/184、3/177，异常 0|
|Script 2 语义 coverage|0/18,410；完整 0/361|reverse 内部显式 semantic_kernel=True，无受信 fixture 域|
|默认 Validator 语义 coverage|0/18,410；完整 0/361|同一 canonical bundle 和源，默认开关、无外部授权域；三试点仍 0/7、0/56、0/16（限定 more-itertools 文件身份）|
|独立 Oracle 通过率|未测（执行数 0）|无已达正式前置条件的产物；不将 0/0 填成失败率|
|可交付可信任务|0/361|本次无源到独立业务验收的完整凭据|

**复现。** 用 .venv-df CPython 3.12.3 读取两个固定上游 checkout（more-itertools aa9977698a5e6ae15d3fdfac08a5fc5621c4e179；boltons d31d821d56c8f7756af9c30a864077f2e5855321）。导入 [yield_scan_safe.py](p4-primitive-admission/yield_scan_safe.py)，覆盖 LIBS、YIELD_STORE_DIR、RESULTS_PATH 指向临时输入/输出；先对比 [历史 records](p4-primitive-admission/yield_results_p4.json)，再执行 main。只解析上游源码。逐项对 reverse 返回的 bundle 额外运行 `validate(bundle, source_context=source)`，沿用 reverse 选取的 units，用 inventory.coverage 计算默认口径；Script 2 本身用的实验开关要单列。冻结分母含所有原顶层函数，含装饰器与失败项，没有因无法闭合缩小样本。复核产物保存在临时区；复现实验依赖固定输入而非该目录的寿命。

固定分类器的 358 个结构拒绝为 unmodelable call 97、other 261；defaults/decorators/nested function 主类别均为 0。若按每个函数出现的不同原因计（可重叠），未解析 import/module/builtin 181、已有返回类别但缺外部契约 177、词法槽对应运行时 callable 未知 97、普通外部契约缺失 93、Yield 64、Assign 57。只剩同一种结构原因的函数分别有 31 个未解析名称、20 个已有返回类别的外部契约、10 个普通外部契约。默认 Validator 的非 PASS 规则按函数去重：FUNCTION.LOCAL 361、EFFECT.BOUNDARY 359、PY.DYNAMIC 359、TYPE.INPUT 355、TYPE.RETURN 249、PY.BIND 236。FUNCTION.LOCAL 是汇总，不能按 361 个独立修复点估工。

**按预期单位成本排序，尚无因果收益实测。** ① 先用结构完整三项验证来源、真实任务价值、受信输入域及 W5；若 noop 没有独立业务目标，不将其转题。② 给只缺名称绑定的 31 项引入固定模块的声明与依赖切片，避免单函数抽取丢掉合法 import；动态遮蔽保持未知。③ 对 20+10 项按实际调用对象聚类，优先多个函数共享、可证纯契约的 API；逐边接正式 Primitive 或规范化组合。④ 再做对完整函数有边际收益的通用赋值/表达式和控制流，避免只提高 AST 局部计数。⑤ 生成器、复杂回调、一般 descriptor 和完整程序等价按独立研究排期。每批记录工程时数、从未达标转成 Oracle 通过且有任务价值的独立 ID 数，按增量任务/人日重排；若只有 mapping 增量，则停止扩展该族，回查其他共同阻塞。现有 AST/作用域组件足以开始，CST 改写或全套跨过程数据流框架须先展示额外可成题函数。

## R6　三门依赖与研究决策

|前件 → 后件|边的性质|能否提前及产出|
|---|---|---|
|12 个候选的受信材料 → 逐级晋升|证据；晋升事件另需授权|按单个候选审核；待决项不妨碍他项制备。C1 工单明确排除未准入 A2 候选，不能推导出 12 项都是四个组合题的技术依赖。|
|独立 E3、效果策略及协议可表达 → G4 → 正式 install|证据、用户逐卷审批、硬性技术|受审材料可在隔离环境预制。签章前出具 scope 与证明，签章后才铸正式调用凭据。|
|安装、调用点域证明、受信 Provider 执行 → M7 → flatten 7/7 + 业务 Oracle|硬性技术与证据|W5 基础、worker、E3 生产均可先做。M7 与完整 flatten 是不同验收。|
|三门完成 → 一次建设 10 题|用户排期|A 现行。所有首批题都需要 chain 或 flatten 的技术边未证实，具体组合操作须在每题定义后签核。|
|种子/Provider 资格、输入输出契约 → 4 组合；可查询且有权限的数据源 → 2 query；可恢复的真实失败 → 2 recovery；受支持表达 → 2 纯 BIR|硬性技术；独立 Oracle、来源无污染、运行收据是各类共同证据|可先列能力清单/机制 fixture，当前决议下不提前建六题。十个具体题目的 Primitive 集尚无正式 manifest。|
|C1 manifest → C2a 真实验收；免费调用授权与可用额度 → C3|技术与外部条件|C2a 的离线入口和预算恢复不等 manifest；C2a 与 C3 可共享同批真实证据。|
|完整 flatten → 361 基线；全部 semantic_kernel 晋升 → 门 1|历史计划遗留/无技术依赖|此次 361 已完成；晋升阶梯另有明确依据。|
|先正式安装才能取 E3，先 E3 才能安装；先终审才可生成可执行物，先执行才能终审|若把不同阶段混用会成环|用隔离的固定实现与候选 IR 生成预安装证明；正式上下文重核其绑定。允许验证通过的隔离产物执行以取得 Oracle，只有正式消费者的最终回执才能计产出。|

|路线|正确性与研究价值|工程/维护成本|首批实际产出|
|---|---|---|---|
|A 现行严格三门|完整检验 chain/M7，决议清晰；无关候选和状态证据拖长等待|门内工程全做，维护单线路|最慢，依赖最难的状态证明和人工 G4；按 TODO 继续即采用此路|
|B 三门按能力集，仍一次做十题（推荐）|门 1 对十二项给受审结论与未决项，门 2 逐项批准所用能力或核已有种子资格，门 3 实测其生产消费者和撤销。chain/M7 另列完整研究验收|新增一份版本化能力范围表，复用同一验证栈；防止范围事后移动|可在四种题型的能力闭合后开工；没有先验十题均可做的保证|
|C 达标能力先分批生产|可较早收集真实运行问题；改变“十题一次建”的样本计划，容易早期偏向简单任务|多批 manifest 与冻结分布、更多审查和运营成本|首条最快；完成有代表性的十题未必更快，仅在用户重定排期后可选|

**需要裁决的事项。** 默认仍 A；常规实现、隔离 fixture、报告恢复不需逐件提请研究审批。

|问题与阻塞证据|选项、取舍与建议|不决定、可逆性及批准范围|
|---|---|---|
|是否让无关候选/chain 继续卡住 C1？TODO C1 明列三门与 4+2+2+2；R1 实测有可链接种子|A 维持历史完整性；B 固定能力集及缺口清单并保留独立 M7；C 改为分批。建议 B|不决定即 A。排期可逆，已产生的数据须保留版本。选 B 只授权范围重排，不批准任何候选、模型调用或导出。|
|针对哪个版本及用途审核/签发？12 行均有 REVIEW_REQUIRED，部分域不一致|先限本地研究、按原域审核或登记窄域新版本；一次覆盖训练/发布缺依赖材料。推荐前者；实际晋升由受信 authority 执行|未审保留 Candidate。晋升可追加撤销/失效，历史不可改。每份决定列候选摘要、用途、域及是否仅批准晋升；G4 单独决定。|
|是否准入纯或状态卷宗？当前缺受信执行、状态 E3|先审 R1 的纯卷；状态仅在其 E3、域、环境闭合后审，或继续 HOLD；宽域收益高但证据不足|未决不安装。可撤销未来使用，已派生结果须隔离重验；签章只授权该版本/域/Provider。|
|新 E3 证据种类或能力晋升？certify_protocol 固定 method；C0–C5 有成文条件|保持有限闭合检查优先；SMT 等只作辅助材料。若要正式接受新证书方法，另审假设/独立检查器/反例；对独立类型子集可先提审|未决保持实验态。逐子集独立提交可回退；授权不外溢到一般 Python、wire 或整个 P1–P4。|
|何时投真实教师额度？正式 manifest 与学校可用速率未证实|先做离线与可恢复批次，按明确免费路由和上限一次/题；延期可避免浪费但延后发现真实配置问题|实际调用不可退费/退额度。只在已有或另给的明确免费操作授权内运行指定批次，正式导出独立决定。|

## R7　逐能力晋升审查

依据[定稿 §3、§5](../../docs/semantic-kernel-promotion-criteria.md)，C0 要求 canonical bundle、可追溯 verdict 差异、独立性与失效；C1 须有该子集冻结规格；C2 要适用集成验收；C3 为无回归和不漂移；C4 为唯一路径/一套测试；C5 为书面决定和可撤回提交。下表按 C0/C1/C2/C3/C4/C5 顺序。△ 表示部分材料，? 表示未获证实，× 表示本次晋升必要步骤仍未完成。历史全套通过仅给 C3 基线。

|能力、规格/批准范围|已实现、独立依据与消费点|六项状态、剩余步骤|
|---|---|---|
|受信精确输入域；input_domain.authorize、enforce_arguments；决定 8 允许单独提审|源/环境绑定、运行时守卫可供 validate/lower 消费；R5 未供域时 TYPE.INPUT 大量未决。须区分精确内置与子类、伪造 approvals|△/?/?/△/×/×；优先在非迭代纯函数上核实真实签发、默认/实验 verdict 差异、域外拒绝、失效，冻结对应规格后提审|
|P1.0 类型及返回推断；P1_SPEC_V086_DRAFT；Iterator/Iterable/Generator 子集|reverse_profile.ReturnInference 与 P1 的 CPython 事件对照；受限类型可独审，惰性状态与回调尚缺真实反例。类型标签不能代替共享推进证据|△/△/×/△/×/×；非状态类型逐条划界；Iterator 相关必须 7/7、M7、域及 Oracle|
|P2.0–P2.3 签名、默认、闭包；P2_SPEC_V086_DRAFT|binding_state.bind、Heap、Activation；有省略与 None、不同实例/共享 cell 的对照；lower 遇 “P2 lowering requires semantic kernel”|△/△/?/△/×/×；先审精确签名，默认和捕获各自验证定义环境、调用域和逃逸；撤销环境会使调用证明过期|
|P3 身份及受限 membership；P3_SPEC_V086_DRAFT|identity_membership.identity_relation、membership_expansion；有自定义 equality、同值异对象和共享 iterator 的负例；消费依赖可证引用/域|△/△/?/△/×/×；可先审不调用用户代码的身份子集；一般 membership 留隔离态|
|P4 无状态语义 expansion/native；Primitive v0.2 与 seed pins|certify 的 7 个 expansion 与 3 个 native 策略探针通过；源码 “same-kernel semantic expansion verification”，仍需独立业务检查及正式调用方|△/△/?/△/×/×；给每个待晋升子集独立证据与默认差异；pin 更新即重验|
|P4.2 状态消费；B1 架构及 B2/B3 范围、nested-exact-int-v1|ProtocolContext、InstalledProtocolContext、B3.4 formal=False；Validator 的 protocol_active 需 semantic_kernel 与安装上下文|△/△/×/△/×/×；完成正式 E3、G4、live Runtime、W5、flatten 7/7，不能把工程批准充作准入|

共同回滚：每次只把获批子集的调用方移进唯一正式 Validator，迁移有效正反例，既有不相关实验继续隔离；按 fixture/真实域分别保存逐项差异，核对 [P1](P1_TYPE_SYSTEM_20261202.md)、[P2](P2_BINDING_STATE_20261202.md)、[P3](P3_IDENTITY_MEMBERSHIP_20261202.md) 与[早期规格提案](semantic-kernel-v03/SPEC_APPROVALS_V0.3.md)的时序。kernel_projection 的恒等性只解决 C0 的一部分。C5 单独提交、可 revert；回滚后 proof、派生任务和安装引用过期，重新晋升须再走 C0–C4。若不能满足条件，按定稿选择缩域、明确延长实验条件或移除开关。

## R8　生产入口、真实动作与扩量

以 teacher_experiment_v013.run_experiment 的 `manifest, jobs = build_representative_jobs()` 为改造点，让新入口消费已验收 manifest；保留历史 representative 调用者。在 manifest 形成前可以完成公共/私有视图、参数校验、批次账本、恢复与失败分类的离线验收。由 ExplorationClient → TeacherHarness → AssemblyPolicy → SearchRunner → Workspace/PureExecution 共用 Store；模型仅生成提案，AssemblyPolicy 保存原响应与规范化动作，Workspace 执行 BIND/IMPLEMENT/VERIFY/CLOSE 并留证。

- **query** 由独立 QueryRegistry 提供契约允许查询的事实。真实教师须根据缺口发起查询并在随后动作使用返回事实；工具查询结果、harness 补前置各自标来源。**recovery** 记录实际可恢复的错误、可见诊断、教师后续提案和重新验证；若首轮没发生有效恢复，记录“未观察到”，不插入脚本假装模型出错。
- **预算与中断** 以 run/task/sample/attempt 身份先预留全批模型、HTTP、token、时间上限，再发请求；未知响应标待对账，回放已有 response_ref，禁止盲重发。SearchRunner._load 对输入/策略/执行器/代码改变拒旧 checkpoint；单题失败隔离。TeacherHarness 已区分 generated_by=teacher、harness-prerequisite、harness，保留 transport、raw ref、replay、工具 ledger 与没有 usage 的情况。默认全 Store 模型调用 12 是本地预算，不是学校每分钟允许 12 次。可用 RPM/TPM 与当前剩余额度未证实；操作方提供批次可用配额或服务返回限流信号，先单并发，遇 429 按服务退避/暂停，预算不足记 DEFER，不切付费。[预算现状](../../docs/teacher-preparation-v013.md)
- **样本价值** 真实模型提案在完备接口与可用工具下被可复核反例否决，并能重放，才是可审核的负样本；后续成功可保留修复配对。协议不支持、Oracle 缺失、环境/额度失败、未探索分支分别标注。scorer.features、rank_progress 的机械量用于排序；最终仍由 Validator、独立证据和业务终局把关。
- **10→20→50** 建议 Go 标准为前批每题独立 ID/来源、契约、负例、真实 smoke 和 Oracle 全可重放，分布缺口单列，原始请求与预算可对账；真实教师成功率另报，失败有归因，基础设施阻塞先修。首轮复用同一 10 个 run 的 C2a（接线、权限、预算、幂等恢复）及 C3（实际多步、动作来源、Oracle、终局）证据交集；仅补缺项。到 20 核新增类型覆盖与抽查每类 1–2 题，到 50 核来源多样性、重复/保留集隔离、跨版本可重放和未覆盖研究类型。任一任务缺关键证据就不计数；样本规模与正式导出分别审批。[任务计划](PLAN_50_TASKS_20261129.md)

## 实施工单与最短里程碑

以下每行可单独派工。共用验收条款是工单的一部分：每次只做一项；配置显式供给，缺少可选能力时沿用旧路径，但已指定安装却失效时不得回落绕过撤销。禁止改冻结 wire、coverage、标准、历史记录与保留集；付费、训练及正式导出关闭。每个代码提交需定向正反例、完整双模、独立 D1/D2 与冻结审计，并列明所有改动/跳过/放宽的测试。文档或离线证据加工不记作生产授权。变更导致签名或上下文不兼容时，新建版本并隔离旧派生物。

|工单与前置|阻塞、落点与实施方法|正反例、验收产物|停止/归因、回滚与后继|
|---|---|---|---|
|01 门 1 审核包；立即|primitive_ingest._verified_evidence_problem、_reuse_evidence_problem、_bounded_contamination_ok；把四份原许可、域、行为、对应消费者与负对照按 12 个 ID 索引。原测试不能表达的域差异单列。仅准备草案，不调用 promote|正例引用可解、摘要相等、决议范围匹配；错 ID、旧表、篡改缺口/消费方、伪造 authority 均拒绝。输出 12 份可批/需补/暂缓决定单及影响范围|缺用途/域判据归研究审核，不重跑已充分部分。回滚索引，旧候选和原证据保留；转 03、05 的审核|
|02 核心能力端到端盘点；立即|PureExecution.bind/prepare/verify、execution_worker_v012.main、Workspace._perform；将 R1 的 10 个种子逐一核对实际可执行、授权域、允许用途；用非保留研究输入跑多步组合机制|合法组合可执行且返回逐步绑定与独立结果；类型同而语义错、删一步、过期域均不能关闭。提交资格矩阵和可产生的四类能力，不将机制样例登记 C1|证据不足记种子资格/业务域问题；隔离临时 Store，撤回范围草案。转 04、08|
|03 新纯 Primitive 受信接线；工程可准备，正式动作等单卷批准|installation.resolve/state_digest/release_guard、retriever、primitive.link_primitives、primitive_semantics.certify、lower、PureExecution 和 worker；解析固定本地包及 expansion 摘要，复用 registry 当前记录；把源/节点上下文传到底；发布守卫按实际认证策略检查|隔离阶段用两个不同名字同策略的实现验通用性；篡改包、未安装、孤立 fixture、改版本、检索后撤销、执行后撤销均不能出正式收据。正式验收须 01 的受审候选、单卷批准、非隔离安装、真实执行及 04 的独立回执|无可检查的 expansion/可信 Provider 则归认证或执行缺口；保留原种子路径，撤销新安装、失效索引/缓存。产出首个新正式可执行纯 Primitive|
|04 W5 最小聚合；02 的纯研究样例即可|FunctionCheck.run、validate、ValidatorAdapter.check、InstalledProtocolContext、Workspace.visible/CLOSE；实现 R3 的逐源效果与终局义务汇总及只读 Oracle 回执入口，分别验两项|同一实际源、域、bundle 正例过三规则；无回执仅终审 UNKNOWN，单条未决共享写保留 UNKNOWN，业务反例 FAIL，错误环境/旧安装 STALE。提交每条 PASS 的原始证据与教师公共视图泄露测试|若需放宽任何底层检查则停，列具体规则；回滚消费者，所有新回执重新校验。转 03 正式 smoke、06、08|
|05 E3 生产与独立检查；无需 G4|protocol_analysis、iteration_profile、protocol_installation.certify_protocol；按 R2 有限域状态关系做独立枚举及复算，固定 CPU/内存/步数，锁 CPython、优化模式、源至 IR 调用点|小域完整覆盖且独立期待数相等；删一转移、重复 case、伪造 expected、alias/异常时点错误、提前耗尽、Oracle 同源均被检出。输出独立检查收据、可达性闭包、资源实测和不可达证明|爆炸或域外为未证实，提出可执行窄域新卷或保留原 BLOCKED；不能靠缩小原声明通过。证明器升级后重证，转 06；新 E3 方法另审|
|06 有状态正式闭环；04、05、单卷 G4 与生产 worker|安装/规范化路径及 worker 的单次会话维持状态与身份。绑定正式域、环境、策略与调用凭据；M7 单独验，随后以固定原函数验证 flatten|构造/推进/耗尽、共享输入及跨调用都匹配独立规范；回调、逃逸、过界、撤销必须拒绝或未决。交正式 Provider 执行、M7、flatten 7/7 和 Oracle 分项收据|若仅字面量能证而参数域不能证，报告实际已通层级；撤销版本、沿依赖重验。转 Iterator 子集晋升/逆向扩量|
|07 C2a 离线入口；立即|run_experiment/build_representative_jobs、AssemblyPolicy、TeacherHarness、SearchRunner、PureExecution、Store；抽取 manifest 注入点，新增批次预算/恢复、公共与私有契约分离，不改历史 representative 接口|两题离线：一题在工具调用后中断，恢复不重复计费，另一题独立完成；manifest 变更拒旧 checkpoint；模拟 429、零预算、缺 Oracle 各自归类。批次 raw/summary 可对账|fixture 只结算工程验收；回滚入口，新批次 ID 隔离。转 09；离线入口不等待 C1|
|08 一次建十题；三门按生效范围全过|按 TODO C1 复用 Workspace/Store 及 04，逐题固定独立 ID、可执行接口、source lineage、公私引用与能力集合。查重和污染隔离后生成 manifest|4 组合+2 query+2 recovery+2 纯 BIR；每题至少正反例和真实 Runtime smoke；每类抽审 1–2，独立 Oracle 正确拒绝错误实现。交十个独立验收单与一个 manifest|某类不可建则短缺如实记，不用其他类型补数；撤销题版本，失效关联轨迹。转 09|
|09 C2a 实验与 C3 首轮；07、08、免费路由及额度|按 R8 实际跑每题一次，预算预留、失败隔离、checkpoint 对账；复用同一 run，按两个目的分别汇总|每个真实 HTTP attempt 可溯源；query/recovery 实际动作序列可核，缺失如实编码；fixture/replay 不增加真实次数；无配置、能力不足与业务 FAIL 分栏。交真实轨迹、覆盖清单及待补项|限流、预算或身份阻塞时暂停相应调用，保留可恢复状态；对旧轨迹加失效标记。达 R8 Go 标准转 20/50|
|10 增量语义及 Script 2；以 R5 基线开工|reverse_translate.analyze_slices/reverse、reverse_ast.translate_reverse、reverse_profile、inventory.coverage；先从单一阻塞簇选通用规则，保留模块环境，做逐翻译对照；每次复测原 361 项|同名重绑定与有副作用的默认值须保守；用真实新 Oracle 通过的任务数和工时报边际收益，列六层漏斗和首个完整生产件；达标批次再扩大|结构增而正式任务无增则停该族，改验输入域/业务证据；单规则提交可撤，作废旧 revision。联动 04、08 后续扩量|
|11 单能力语义晋升；满足 R7 条件且有书面批准|input_domain 或其他明确子集先做双路径影子对照，列每条差异与规格项；获批后将该子集并入唯一默认路径|一套主测试包含原开关正反例；除获批差异外 verdict 一致，冻结与独立证据俱全。状态相关部分另验 7/7|任一无名差异即停，归规格/实现/证据；独立提交可 revert 并失效依赖，回到 C0 重审|

**减少回归成本。** 从改动符号的消费者反查单测与失效键：门 1 先跑 bounded_contamination 与 chain_promotion_export；安装/认证先跑 B2/B3 定向；教师预算/恢复先跑 live_teacher_path 与 teacher_exploration_v012。缓存只在代码、解释器/优化、输入、依赖锁、环境和证据摘要完全相等时复用。先检查外部 fixture 的固定 commit、工作树和可读性；按 [12-11 验收记录](GATE1_BOUNDED_CONTAMINATION_IMPLEMENTATION_20261211.md) 恢复 more-itertools 到 aa997769… 再测，不用跳过用例消除错误。最终在仓库根目录完整运行下列命令；另按该记录独立核对 D1/D2 模块计数（目录发现仅 6 项）。逐项列首次失败与恢复后的完整结果，验收永不拼接两次中断运行。

```bash
.venv-df/bin/python -m unittest discover -s tests
.venv-df/bin/python -O -m unittest discover -s tests
.venv-df/bin/python -B -m unittest discover -s d1-d2 -v
.venv-df/bin/python -B -m unittest tests.test_d1_and_teacher_trials tests.test_d2_pilot -v
```

## 推荐 TODO 调整稿（供审阅）

|队列状态|建议顺序与真实产物|
|---|---|
|立即实施的工程顺序|01 候选逐项受审包 → 02 核心种子运行资格矩阵 → 04 纯函数 W5 → 07 离线批次入口。等待审核时可切换至 05 的有限域原型或 10 的映射实验；按项目约定实际一次一件。|
|用户批准后|03 新纯函数正式安装与真实执行；05 完整证明 + 04 + 独立 G4 → 06 状态闭环。路线 A 等门 2/M7；B 若获批，以书面界定的三门完成表触发 08，一次验收十题。07+08+免费运行条件 → 09 第一批真实教师轨迹。20 题、50 题分别按 R8 复核后扩量。|
|需要补充研究|有限可达域是否能覆盖参数化状态调用；源/IR 语义独立及复杂算法一般证明；每项 C0–C5 差异；六层收率与单位工时。均有停止条件，见 05、10、11。|
|等待外部条件|学校服务可用额度、明确的免费操作范围与真实 transport；训练截止日对应的最终时间窗；v0.8.6 本地草案供 B7 整合。|
|暂缓|一般 Python 描述符/回调、未证明的宽域状态安装、voluptuous 重翻、正式导出与训练；宽域许可和 Provider 分发按实际用途再审。|
|已完成，保留历史提交|A1 有界验收、A2 暂存、B2/B3 工程、门 1 污染接口、语义晋升标准定稿。此次补上固定 main 的 361 只读基线，后续 B6 仍要随能力变化复测。|

**本轮验收范围。** 只读正式 Store、真实种子链接/认证探针、双上游固定源的静态全量扫描、默认 Validator 交叉测量、原件与上游公开资料核对。没有执行第三方候选、状态 E3 或真实教师调用；数字仅归入各自层级。本轮对 BIR/BCS、生产源码、正式 Store、历史记录、测试、跳过项和断言均无改动，全量双模与冻结审计引用最近工程验收。普通工程按上述工单推进的前提是获得实施任务，本报告本身不触发写入、准入或生产。
