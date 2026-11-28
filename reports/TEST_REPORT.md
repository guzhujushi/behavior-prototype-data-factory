# M0 / M1 实际测试报告

2026-11-28 · Linux x86_64 · CPython 3.12.14 · 标准库环境

| 阶段与命令 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| 修改前 `python -B -m unittest discover -s tests -v` | 21 | 0 | 0 |
| 修改前 `python -B -O -m unittest discover -s tests -v` | 21 | 0 | 0 |
| 增量后 `python -B -m unittest discover -s tests -v` | 33 | 0 | 0 |
| 增量后 `python -B -O -m unittest discover -s tests -v` | 33 | 0 | 0 |

[普通模式原始日志](unittest.txt) · [优化模式原始日志](unittest-optimize.txt) · [基线和对照](AUDIT.md)

两套增量跑法各自包含完整往返。固定 `choose` 五例、`tally` 四例，在两个受限子进程优化档分别比较返回值、精确类型、异常类型与参数、调用后列表。新增 81 组整数算例以及 81 组默认优先级组合，由 `unittest.subTest` 枚举，组合数单列。CLI `translate → normalize → validate → lower` 实测通过。v0.1 bundle 也用新检查逻辑复测通过局部门槛。

## T01–T20 逐项复核

所有行均在修改前和增量后实际执行，保守支持项的 PASS 表示测试证实已知边界。

| 编号 | 基线 | 增量复测与观测 |
| --- | --- | --- |
| T01 | PASS | PASS，同名不同 ID、跨函数引用失败 |
| T02 | PASS | PASS，分支和循环同一作用域，未初始化和原生异常对应 |
| T03 | PASS，保守 | PASS，global/nonlocal/闭包词法身份与真实写回有对照，跨作用域 lowering 仍待定 |
| T04 | PASS | PASS，补齐模块/trait 继承、等价及幂等、冲突顺序稳定 |
| T05 | PASS | PASS，安全性质 UNKNOWN，显式未知未被默认覆盖 |
| T06 | PASS | PASS，突变和重绑定分离，确认异分配点 NO_ALIAS，分支反例保持 MAY |
| T07 | PASS | PASS，两参数可别名，已知越权和潜在别名写分别报告 |
| T08 | PASS | PASS，短路返回 int，右侧异常可被跳过，补充真实 truth fallback |
| T09 | PASS，保守 | PASS，真实反向富比较、descriptor、迭代和 callable 观测，静态未知保持阻塞 |
| T10 | PASS，保守 | PASS，native inspect 函数类型及 assert 三档执行对照 |
| T11 | PASS | PASS，字符串表达式、重复 ID、错算子或悬空引用拒绝 |
| T12 | PASS | PASS，名义冲突、嵌套 unknown、精确内置域及 optional |
| T13 | PASS | PASS，原子契约可追踪证据，文本 UNKNOWN，闭合假谓词 FAIL |
| T14 | PASS | PASS，L0 和 L1 分开，保留共享接口以及静态 Primitive 链接 |
| T15 | PASS | PASS，环境错误、依赖缺失及无 provider 路径阻止绑定 |
| T16 | PASS | PASS，延迟后置条件允许进入局部实现，最终接受仍待独立证据 |
| T17 | PASS | PASS，Profile 和检查器版本变化后证据 STALE |
| T18 | PASS | PASS，两个原始函数 ↔ 重建代码往返，含异常和状态观测 |
| T19 | PASS | PASS，source map 含起止位置，阻塞函数不计显式覆盖 |
| T20 | PASS | PASS，禁止外部资源，参数资源写分离声明和授权，未执行越界操作 |

## 错误注入和独立执行

命令为 `python -B -m tests.measure_validator`。候选构建、校验和独立差分 subprocess 均实际运行。明细见 [validator-measurement.json](validator-measurement.json)。

| 指标 | 实测 | 分母 |
| --- | --- | --- |
| 承诺范围内错误检出率 | 10/10，100% | 句法、悬空/重复 ID、算子、类型、契约、边界、固有规则等预置非等价错误 |
| 正确候选误拒绝率 | 0/4，0% | 原表示和三个合法等价改写，四个也全部通过独立测试 |
| 通过校验后独立测试失败比例 | 1/5，20% | 局部门槛 PASS 且实际完成独立测试的候选 |
| 明确拒绝 | 10/16 | 所有候选 |
| UNKNOWN 阻塞 | 1/16 | 不透明外部调用 |
| 独立测试未执行 | 11/16 | 10 个拒绝和 1 个 UNKNOWN |
| 独立测试超时或基础设施错误 | 0 | 5 个已运行候选 |

逃逸候选将 `choose(1, 30)` 的 fallback 从 `-3` 改为 `-4`。类型、效果和形状仍合法，固定独立 Oracle 实测失败。这是局部检查与业务验收的可复现差距。小样本用于回归，比例不外推到真实项目。

开发中第一次启用确证无别名诊断时，旧 T06 只允许一条别名记录，因此失败。现测试明确要求先报告 MUST、重绑定后报告 NO_ALIAS，并继续要求写仍指向原分配点。报告附的是修改前和最终的真实日志。

## 覆盖率和阶段判定

- `roundtrip` 的冻结分母 27、E=27，P/A/H/U0=0。稀疏 JSON 6,090 字节、规范化视图与来源文件 9,186 字节、验证结果 55,087 字节，按所交付 UTF-8 文件字节数统计。
- `alias` 的冻结分母 14、U0=14。可保守分析写入，突变 lowering 仍待定，因此当前覆盖口径将该函数整体排为 U0。
- **M0 通过。** 旧实现、工单、正式规格和日志已审查，差距及增量决策可核查。
- **M1 通过企划书 v0.8.6 §16.1 的受限原型门槛。** 规范化性质、原生一致性、两函数往返、别名反例、已知边界拒绝和 UNKNOWN 阻塞均有实测。动态调用、跨作用域 lowering、资源 Frame 和独立业务证据导入仍有明确缺口。此结论对应当前支持集；更广的真实项目逆向需要先明确样本的作用域、效果和独立 Oracle。
