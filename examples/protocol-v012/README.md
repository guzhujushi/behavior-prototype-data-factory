# 协议方向配置（prepared-not-run）

[开发报告](../../reports/data_factory/DEVELOP_PROTOCOL_DIRECTION_v0.1.2.md) 包含任务分类、
四臂设计、证据存储及未执行的测试/运行命令。

[任务与可信声明](../../configs/protocol_tasks_v012.json) 只在评估器侧加载；
teacher view 从白名单投影，不得把整个配置序列化给教师。
[运行配置](../../configs/protocol_direction_v012.json) 默认禁 API、执行、重放与生成。

人工 body 与 Python 文件是 replay 控制组，只能由工具读取；teacher_with_example
仅看到 [独立语法示例](./body-example.json)，不能看到本题 body 或 Oracle。

新协议 `protocol-body-0.1.2` 是外层教师提案格式；进入核心的 bundle/action
格式、Validator 和独立验收门槛保持。只有安装 AssemblyPolicy 的调用方可使用
body-only 提案；旧 Workspace-only 入口不能直接接受该 envelope。

本目录没有生成的教师轨迹或训练数据。Primitive DAG 和错误修复文件同样是
人工夹具，后续生成的候选也保持 training_eligible=false，须另行审核与验收。
