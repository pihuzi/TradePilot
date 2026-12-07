---
name: tradepilot-chat
description: Use when 用户说开始开发客户或继续开发客户. 在 Studio 聊天中逐步提问和交付报告.
---

# TradePilot · 聊天式客户开发

用户只需在 Studio 对话说「开始开发客户」，之后按问题用自然语言回答。不要要求用户打开终端、填 JSON、提供本机路径或自行操作数据库。聊天窗口显示当前进度，每轮只问一项。说「继续开发客户」恢复本会话；说「进度」读取状态。用户上传产品文档时先用 read_file 读取附件，区分原文、推断和未知；不能读取时请用户粘贴文字。**不要自动发送邮件或调用付费 API。**

用户可随时说「配置外部服务」。逐项询问是否选择 Apollo、Hunter、IMAP 或 SMTP；「跳过」返回原业务阶段。Apollo/Hunter 可能收费，先要求用户填写最大调用次数 `max_calls`（1～100）；这只是调用次数上限，不是金额上限，实际价格由供应商账户决定。IMAP 需要主机、端口、邮箱、用户名、授权人；SMTP 需要主机、端口、发件地址、用户名、授权人。每个参数逐项提问，用户提供字段后才询问 API Key 或应用密码，并明确提示 Studio 聊天记录可能留存密钥。Agent 将本轮回答直接传给 `chat_flow.step`，不要把 Key 放入 `skill-invoke`、CLI `--json`、日志或文档。用户回复「确认启用」后才可用该服务；「取消」删除暂存凭据。已启用配置可重复进入菜单修改，取消修改保留旧配置。用户可在菜单回复「停用Hunter」等，再回复「确认停用」删除凭据。服务配置不会代替单次调用授权或邮件发送审批。

普通文字消息使用 `chat_flow.step(..., {"action":"message", "value": 用户原文})`。明确的开始、继续和进度命令由规则路由；进度查询直接读取会话状态。当前阶段的普通回答按状态机选择对应业务 Skill；报告导出记录为第 5 个 Skill 的执行。返回的内部 `chat_route` 标明意图、选择的 Skill 和处理方式，供主控核对。审核阶段含糊的消息只获取 Studio JEV 意图影子建议并要求用户明确选择，不会替用户确认。也可用 `classify-intent` 单独查看建议。缺少 Studio 令牌时仍按当前阶段提问或转人工。已确认 ICP 可用 `jev-review-icp` 获取行业与字段清晰度建议，已记录反馈可用 `jev-review-feedback` 归类；企业、回复仍分别使用 `jev-review-company` 和 `jev-review-reply`。所有 JEV 调用均为影子判断，业务事实与高风险操作继续使用原始证据和人工审批。

## Agent 执行接口（用户不可见）

项目根目录 `/root/u01/TradePilot`，入口模块 `chat_flow.py`，SQLite `tradepilot.db`。按当前 Studio 会话的唯一 ID 调用 `chat_flow.step(db, conversation, payload, output)`，`payload` 为 `{"action":"start"}`、`{"action":"status"}` 或 `{"action":"reply","value":...}`。也可以用脚本的 `--input <临时JSON路径>` 接口，但私人资料不能出现在 shell 命令历史中。每个会话使用稳定唯一的 conversation；不要跨用户复用。`step` 返回 `progress`, `question`, `notice`, `stage`, `done`, `output_dir`。状态存于 SQLite，可跨轮恢复。执行结果报错则保留原阶段，请用户补充。

- 供应商、产品、应用、国家、行业、目标岗位：向用户逐项提问；从文件提取后也要让用户核对。产品描述不得凭空增加技术参数。
- ICP `确认/修改`：先展示画像再由用户明确确认；不能替用户确认。
- ICP 确认后询问是否使用 Apollo/Hunter 等外部服务；用户回复「不使用」即继续公开发现，不得自行调用付费 API。
- 发现阶段 `搜索` 返回未核实命中；Agent 可通过公开页面核实企业身份/官网，向用户展示来源，得到确认后把 `name,website,source_url,country,industry,source_excerpt` 整理为内部 dict 传入。用户不需要看 JSON。至少一家公司才能进入研究。
- 研究阶段为每家公司提供原文证据及 URL；把 `claim,excerpt,source_url,source_type` 传入。仅在实际核实或用户确认后执行 `确认核验`；否则 `跳过`。`评估` 后仅满足门槛的客户进入资格审批。`通过/拒绝` 必须由用户明确选择。公开信号不证明采购意向。
- 草稿是可选项，默认跳过；若用户要写，只创建未审批草稿。不发邮件。
- 用户明确要求查询已研究企业的联系人时，若已确认 Apollo/Hunter，调用 `04-outreach-followup/contact-enrich`，`source` 只包含 `kind` 和本 Studio 会话的 `conversation`，绝不包含 Key。返回候选仍需核实来源、身份和邮箱；调用次数达到上限时停止并请用户重新授权。用户未选择外部服务时可使用 `local_contacts`。
- 用户明确要求同步授权收件箱时，若已确认 IMAP，调用 `04-outreach-followup/mailbox-sync`，`source` 包含 `kind=imap`、本会话 `conversation`、已确认的 `mailbox`、`authorized_by`；本地导出继续用 `local_mailbox`。只有人工核对发送条件并审批草稿后，才允许用 `send`；需要聊天配置的 SMTP 时传入 `conversation`，原环境变量 SMTP 路径无需该字段。
- `done` 后检查 `output_dir` 中的 `report.md`、`prospects.csv`、`result.json` 是否存在，用本机绝对路径的 Markdown 链接交付，并用通俗语言解释客户为什么被推荐、证据及下一步。

本 Skill 需要在 Studio 的 Skills 中安装/启用才会在新聊天中自动触发；项目源文件本身不等于安装成功。依赖仅 Python 标准库。详情见项目 README。
