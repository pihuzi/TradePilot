# Token 上下文管理

`services.context_manager.company_context` 按 `operation` 构造有预算的企业上下文，仅从企业主数据、当前 ICP 版本和已核验的非发现证据读取字段。每个字段有来源说明，证据保留 ID、来源 URL、时间和状态。个人邮箱在发送前从证据摘录中替换为 `[redacted-email]`；联系人表与整段聊天记录不参与构造。

`context_snapshots` 保存完整资料指纹、ICP/模板/规则版本、证据 ID、来源和压缩后的历史证据摘要，不保存原文摘录。首次判断发送已核验证据全文；成功后才推进快照游标。后续判断仅发送新增或变更证据的全文，并附历史证据的声明、ID、来源 URL、时间和状态。基础资料、模板或规则变化时重新发送必要证据。调用失败不推进游标，超预算直接要求缩小范围或人工复核。

`token_estimate` 仍是字符启发式估计，不是准确 Token 数。若设置 `TRADEPILOT_MAX_INPUT_TOKENS`，执行层要求所选 Provider 提供 `count_input_tokens`，并对完整请求（含问题定义）计数；无法准确计数时拒绝严格预算。Studio 当前 JEV 接口返回调用后的实际 `usage`，但尚未确认有调用前计数接口，所以默认不宣称准确的调用前 Token 预算。
