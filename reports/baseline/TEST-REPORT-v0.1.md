# 实际测试报告

2026-11-27 · Linux x86_64 · CPython 3.12.14 · 标准库环境

| 命令 | 通过 | 失败 | 跳过 |
| --- | ---: | ---: | ---: |
| `python -B -m unittest discover -s tests -v` | 21 | 0 | 0 |
| `python -B -O -m unittest discover -s tests -v` | 21 | 0 | 0 |

完整原始输出见 [unittest.txt](unittest.txt) 和 [unittest-optimize.txt](unittest-optimize.txt)。每次套件运行均通过两个受限子进程实际执行差分测试，子进程优化模式分别为 0 和 1。每种模式执行 9 个独立 fixture，比较返回值、返回值的精确类型、异常类型及参数、调用后的列表状态。子进程使用临时工作目录、隔离启动、5 秒超时、资源限制与 I/O 审计拦截，输入仅为仓库自带源码及对应 IR 生成的代码。测试报告中的通过状态限于所测行为。

| 工单编号 | 实测结果 |
| --- | --- |
| T01 | 同名绑定具有不同 ID，跨函数引用 FAIL |
| T02 | 分支和循环共用函数词法作用域，可能未初始化为 UNKNOWN |
| T03 | 闭包、global/nonlocal 组合得到明确的 unsupported 或未知全局诊断 |
| T04 | 局部覆盖生效，class 冲突与固有规则覆盖 FAIL，输入未被改写 |
| T05 | purity、thread safety 缺证据时保持 UNKNOWN |
| T06 | 别名共享分配点，突变命中原位置，重绑定分离；额外测试验证分支合流不误判 MUST |
| T07 | 参数 MAY_ALIAS，参数写入带未知共享效果 |
| T08 | `choose(0, 0)` 返回精确 `int` 0，跳过除零分支；检查 `or` 返回整数 fallback |
| T09 | 未知 truth、富比较、属性访问均报告可能调用、异常和共享效果 |
| T10 | 区分 async、generator、async generator；两个优化模式都报告 assert 范围 |
| T11 | 字符串条件、未知算子、错误元数、悬空引用、重复定义及重复 JSON 键被拒绝 |
| T12 | UserId 与 OrderId 不兼容，unknown 与 Int 返回 UNKNOWN，bool 与精确 int 不兼容 |
| T13 | 文本 UNKNOWN，闭合条件 PASS，假不变量 FAIL |
| T14 | L0 检索与 L1 独立；L1 复用签名并生成源码；普通调用完成静态链接后保留 lowering 义务 |
| T15 | CPython 版本不符 FAIL；依赖缺失和无 provider 的数据库接口 UNKNOWN |
| T16 | 有待验证后置条件的候选可提交及进入实现，最终验收 UNKNOWN |
| T17 | Profile 版本变化使旧 PASS 变 STALE，旧证据阻止放行 |
| T18 | `choose` 五例、`tally` 四例，两个优化模式均通过差分检查 |
| T19 | Inventory 固定分母并含源跨度，未支持函数位置归 U0 |
| T20 | 文件声明触发效果策略 FAIL，源码中的外部调用阻止 lowering，临时目标文件未创建 |
| Primitive | 10 个 provider 的 20 个正常用例和 1 个除零用例通过 |

## 样例和失败记录

- `roundtrip` 的局部检查通过，最终业务验收保持 UNKNOWN。冻结 AST 分母 27，E=27、P/A/H/U0=0。原始稀疏 JSON 6,090 字节，包含诊断、检查版本及依赖的验证 JSON 22,783 字节，按文件 UTF-8 大小统计。
- `alias` 的局部阶段保留 UNKNOWN。分析定位到分配点写入。空列表的元素类型及 mutation lowering 保留为缺口。稀疏 JSON 2,747 字节，验证 JSON 15,872 字节。
- `invalid-string-condition` 返回退出码 1，诊断要求结构化表达式。
- 首次测试运行中 T01 失败。预扫描和流分析对同一越界 ID 各发一次 FAIL。现由预扫描统一发出引用诊断，流分析传播未知值，两种优化模式均已重跑。
- 当前证据覆盖 Linux 上的 CPython 3.12.14。其他 CPython 3.12 补丁版本和平台未纳入实测。
