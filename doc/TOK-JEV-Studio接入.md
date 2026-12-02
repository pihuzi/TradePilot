# TradePilot 使用 Studio 已配置的 JEV

`providers.jev_provider.JevProvider` 通过 Ekko Studio 的 `POST /api/studio/jev/evaluate` 调用 JEV。TypeSafe API Key 留在 Studio，不复制到 TradePilot。TradePilot 仅需 Studio 基础地址 `TRADEPILOT_STUDIO_URL` 和有权访问该端点的 `TRADEPILOT_STUDIO_TOKEN`。普通 HTTP 只允许本机地址；远程 Studio 必须使用 HTTPS。令牌不得写入仓库、输入信封或普通日志。`ModelGateway` 只保存调用元数据，不保存请求状态、邮件正文或令牌。

Studio 端点的响应 `model` 字段作为实际模型版本写入用量记录；模型别名可由 Studio 配置，TradePilot 也可在单次请求显式指定。由于 Studio 的当前评估响应只暴露输入和输出 Token，费用及缓存 Token 记录为未知，不套用未经核实的价格。429、5xx 和网络故障有限重试；401、402、422 直接失败；所有失败都不能推进业务状态。

仓库测试用本地假 Studio 服务验证多问题一次请求、认证、重试、错误与审计。真实 Studio 冒烟测试需要运行中的 Studio 服务及有效会话令牌；测试不会从 Studio 的凭据文件或本机配置读取密钥。
