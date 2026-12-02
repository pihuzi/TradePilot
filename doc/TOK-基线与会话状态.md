# Token 基线与会话状态

`chat_flow.step` 的结果现在包含 `confirmed_parameters`、`missing_fields`、`pending_approval` 和短 `summary`。它们从已有 `chat_runs` 持久状态确定性生成，跨轮恢复不需要重发完整聊天历史。摘要只列阶段和字段名称，不重复私人内容或完整企业资料。

`services.token_baseline.baseline_report(db, icp_id)` 读取固定 ICP 的候选队列、已发现和合格企业数，以及 TradePilot 内可观测的模型调用次数、Token、费用和延迟。测试以 20 家合成候选验证基线格式。Studio 主控自身的通用 LLM 用量尚未导入，因此 `studio_agent_usage`、完整 `total_model_cost` 和人工质量指标明确为 `null`。在真实 Studio 环境采集同一组样本与人工标签后才能计算 Token 节省率和质量变化。
