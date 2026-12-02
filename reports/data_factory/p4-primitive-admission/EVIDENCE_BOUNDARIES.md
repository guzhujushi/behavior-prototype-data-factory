# 证据边界与 MISSING 核对

首卷证据来自本仓库三份 DeepSeek 文件，常规与 -O 独立重跑。O-P08 是 list-of-lists，O-P09 是 tuple/空内层；两者均通过上游 flatten 包装。直接 chain.from_iterable doctest 不存在。

原证据 MISSING 八项逐条：

1. 直接 doctest：仍不存在，不补造。原报告 MISSING 第 1 项尾部残留 `1727`，与报告前文已核对的 `1888–1889` 不一致；本分支采用前文更正值，不改来源证据文件。
2. 外层 __iter__ 用户异常时点/身份：新增测试补齐 RuntimeError 构造期传播的固定观察。
3. 内层 __iter__ 用户异常时点/身份：新增固定测试；__next__ 用户异常及异常后全部行为仍未覆盖，保留缺口。
4. 重入/并发/消费期修改：未证明。
5. 跨 Python 版本/实现：未测；环境只 CPython 3.12.3。
6. 动态协议全称证明：没有，有限证据不能代替。
7. IR 等价：仍 NOT_RUN。无调用 canonical 函数无法表达该状态模型，现有 native 纯契约路径也未提供延迟效果/共享状态证明。不得伪称用 Oracle 补齐。
8. flatten 闭环：未实现。孤立版无绑定证据；有导入版能到 PRIMITIVE.LOWER UNKNOWN，仍有受信域、P1 类型、效果边界和独立验收义务。

其余七卷有分形态 Oracle、机械错误期望及固定状态/纯值差分。来源为 CPython 固定 tag 的逐字片段与锁定 take 函数。partial 是直接 doctest；islice 本节示例为注释；iter/next 对应章节为文字契约。缺少直接 doctest 不能通过改写文字伪造。take 执行的是经过提交号、函数源码摘要、模块路径三重核对的真实目标。

三级证据只能证明列出的示例值、对所选错误期望的区分、固定协议/状态轨迹；不能证明 IR 全等、通用动态协议、并发/重入或准入。所有 admitted=false，formal_library_modified=false，type_notation_is_formal=false。
