# P3 版本迁移执行约束

此为 [v0.8.6 工作草稿](P3_SPEC_V086_DRAFT.md) 的配套方案，不发布新冻结协议版本。

1. 旧消费者：保持原 wire、Profile、Primitive 和 validator 固定版本，不直接投喂 experimental identity。默认教师 schema 不新增实验算子。
2. 重新生成：从保存的原始源重新翻译，显式记录 semantic_kernel 标志；is/is not 只能生成 identity/not_identity，不能改成 eq。membership 仅在逐处证明存在时展开，未证明的旧 UNKNOWN 不自动升格。
3. 重新验证：重跑原门控、独立 Oracle、异常/状态轨迹。旧报告及训练素材保留历史版本，不能把旧 PASS 复制给新 bundle；语义实现指纹变化必须失效缓存。
4. 依赖接入：P2 合入前，缺失实际对象实例/生命周期证据的身份关系保持 UNKNOWN。接入后逐项核验 Heap/ObjectRef/Cell 接口，不 cherry-pick 整个 P2 模型到本分支；P1/P4 的类型/Primitive 审批独立进行。
5. 素材钉版：必须保存 spec 内容 SHA、BIR/BCS/Profile/Primitive 版本和 SHA、validator/translator commit 和代码指纹、环境/依赖版本、开关、source/bundle SHA、输入域审批 SHA、证明 provenance、Oracle 版本及结果。未知版本或缺任一证据不得作为新正式训练样本。
6. Break 风险：旧 schema 可能拒绝 identity；旧验证器不会理解新身份语义；实验展开的 eq/or/not 虽仍是合法旧 wire，但来源证明和旧源码映射不通用。新 source artifact 增加 semantic_kernel，guarded replay 按该值重建；无此字段的历史 artifact 按 False 回放，并受原有 translator revision 检查。

回退为切回原版本和原 bundle/证据，不能通过关闭安全检查继续执行新 wire。本任务未执行正式素材迁移或导出。
