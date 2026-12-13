# 工单 01：十二项逐候选审核材料

12/12 个原始候选与当前 Store、排除表、源码和许可原件的摘要一致；逐行核对原归档 manifest、5,778 次通过的有界检查及 12 个替换检出。审核包已制备，受信审核仍待 Muse 组织。Verified、Reusable 均未新增。

[逐候选决定单及证据](GATE1_REVIEW_PACKET_20261213.json) 的 items 按 symbol 索引。每项保存原契约、实际检测域、许可原件及摘要、复用证据、突变结果与待判事项。inputs 绑定原归档文件；execution_row_digest、provider_digest 按 data_factory.common.schema.digest 的规范 JSON 计算。bounded_objects 的键是同一算法的内容地址，含 result、decision 与污染 payload；result 引用现有有界结论与缺口。scope 限本地研究与研究复用。每项 review_decision 的空值表示尚无审核裁决。

Muse 核对契约、测试独立性、许可用途和研究消费后，使用 primitive_ingest.promote 所需的 test、license 与 reuse artifact 分阶段提交。污染 payload 的受信 BoundedContaminationApproval 由审核端在调用时提供，Reusable 时重新提供。历史契约与适用域不相容时，按 D2 登记父 ID 后创建新版并重核摘要。旧授权不可继承。未经审核的记录不能用作晋升输入。此项未决只限制相应候选。工程依据为 primitive_ingest._authority_record 的 “model input cannot promote” 和 BoundedContaminationApproval 的 “never decoded from evidence”。

本次仅生成证据数据与报告，没有重跑候选实验、调用晋升或更改 BIR/BCS、测试及断言。
