# Token 上下文管理

`services.context_manager.company_context` 按 `operation` 构造有预算的企业上下文，仅从企业主数据、当前 ICP 版本和已核验的非发现证据读取字段。每个字段有来源说明，证据保留 ID、来源 URL、时间和状态。个人邮箱在发送前从证据摘录中替换为 `[redacted-email]`；联系人表与整段聊天记录不参与构造。

`context_snapshots` 迁移 v34 只保存上下文哈希、ICP 版本、证据 ID、粗略 Token 估计和任务标识，不保存模型输入全文。后续同一企业与操作的调用可看到 `new_evidence_refs`。超过操作预算的输入直接拒绝，调用方需要缩小证据范围或安排人工复核。估计按 JSON 字符数计算，仅用于本地预算，不等同于供应商实际 Token 用量。
