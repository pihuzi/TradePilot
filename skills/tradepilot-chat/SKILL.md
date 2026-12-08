---
name: tradepilot-chat
description: Use when 用户说开始开发客户、开始开发海外客户或继续开发客户，或在 Studio 聊天中修改客户画像和审核客户资格.
---

# TradePilot · 聊天式客户开发

用户只需在 Studio 对话说「开始开发客户」，之后按问题用自然语言回答。不要要求用户打开终端、填 JSON、提供本机路径或自行操作数据库。聊天窗口显示当前进度，每轮只问一项。说「继续开发客户」恢复本会话；说「进度」读取状态。用户上传产品文档时先用 read_file 读取附件，区分原文、推断和未知；不能读取时请用户粘贴文字。**不要自动发送邮件或调用付费 API。**

用户可随时说「配置外部服务」。逐项询问是否选择 Apollo、Hunter、IMAP 或 SMTP；「跳过」返回原业务阶段。Apollo/Hunter 可能收费，先要求用户填写最大调用次数 `max_calls`（1～100）；这只是调用次数上限，不是金额上限，实际价格由供应商账户决定。IMAP 需要主机、端口、邮箱、用户名、授权人；SMTP 需要主机、端口、发件地址、用户名、授权人。每个参数逐项提问，用户提供字段后才询问 API Key 或应用密码，并明确提示 Studio 聊天记录可能留存密钥。Agent 将本轮回答直接传给 `chat_flow.step`，不要把 Key 放入 `skill-invoke`、CLI `--json`、日志或文档。用户回复「确认启用」后才可用该服务；「取消」删除暂存凭据。已启用配置可重复进入菜单修改，取消修改保留旧配置。用户可在菜单回复「停用Hunter」等，再回复「确认停用」删除凭据。服务配置不会代替单次调用授权或邮件发送审批。

普通文字消息使用 `chat_flow.step(..., {"action":"message", "value": 用户原文})`。明确的开始、继续和进度命令由规则路由；进度查询直接读取会话状态。当前阶段的普通回答按状态机选择对应业务 Skill；报告导出记录为第 5 个 Skill 的执行。返回的内部 `chat_route` 标明意图、选择的 Skill 和处理方式，供主控核对。审核阶段含糊的消息只获取 Studio JEV 意图影子建议并要求用户明确选择，不会替用户确认。也可用 `classify-intent` 单独查看建议。缺少 Studio 令牌时仍按当前阶段提问或转人工。已确认 ICP 可用 `jev-review-icp` 获取行业与字段清晰度建议，已记录反馈可用 `jev-review-feedback` 归类；企业、回复仍分别使用 `jev-review-company` 和 `jev-review-reply`。所有 JEV 调用均为影子判断，业务事实与高风险操作继续使用原始证据和人工审批。

## 每轮聊天的边界

在收集用户回答和审批时，一条用户消息只推进一次聊天状态。收到消息后先读取当前 `stage`，调用一次 `chat_flow.step`，展示返回的 `notice` 和 `question`；需要用户补充或审批时就等待下一条消息。用户一次提供多个画像字段时，把已明确给出的字段整理为一个 `profile-update` 对象，一次调用即可；不能把这一条消息拆成多个 `reply` 来跨过后续问题。用户只给出官网时填 `supplier_website`，继续询问公司名称，不把网址冒充公司名。「经销商或者小公司」等二选一表达要先澄清，不能擅自缩成一个客户类型。不能代用户填写未说出的行业、岗位、产品能力或审批选项。可以给出建议，但须先让用户选择。

用户明确确认 ICP 后，若用户没有选择付费接口，按默认跳过 Apollo/Hunter，只用公开来源继续研究；之后用户仍可随时配置外部服务。助手可自主做公开搜索、核实企业官网、收集原文证据并调用发现和研究阶段的 `reply`，这些调用对应助手实际完成的新调查工作，不是重放用户回答。助手可以在已核对原始网页后记录 Agent 证据核验并评估；遇到 `qualification_review` 必须停止，把每家候选的理由和证据交给用户决定。用户未通过的企业不能写成已合格客户。

在 `icp_approval`、`qualification_review` 和邮件草稿审批阶段，只接受用户当轮明确的审批原话。用户在 ICP 审批时说「继续」，只调用一次 `{"action":"message","value":"继续"}`，展示仍待审批的草案并等待；不能改写成 `{"action":"reply","value":"确认"}`。`继续开发客户`、`按你的建议`、沉默和含糊回答也不是「确认」「通过」或「批准」。不得为让流程结束而自行调用 `reply` 填写这些选项，也不得把 Studio JEV 的建议当审批。若无 Studio 可信用户消息证明，当前 Python 接口本身无法验证审批词的来源；主控必须遵守此边界。

正常获客运行期间只操作项目提供的聊天或 Skill 接口。遇到阶段错误、搜索无结果、评分不足时，保留当前状态并向用户说明；不得自行修改项目源码、直接改 `chat_runs`/ICP/企业/证据表、删除草案或手动改审批状态来推进本轮。代码修复属于单独开发任务。

## Agent 执行接口（用户不可见）

项目根目录 `/root/u01/TradePilot`，入口模块 `chat_flow.py`，SQLite `tradepilot.db`。按当前 Studio 会话的唯一 ID 调用 `chat_flow.step(db, conversation, payload, output)`。普通用户原话用 `{"action":"message","value":原话}`；一次提供多个明确画像字段时用 `{"action":"profile-update","value":{...}}`，其中 `supplier_website` 是官网，`product` 是产品名称，`countries`、`company_types`、`product_capabilities` 是数组字段。例如用户明确说「我们官网 www.example.org，卖 PU 输送带，找印尼经销商」时，单次提交 `{"action":"profile-update","value":{"supplier_website":"https://www.example.org","product":"PU 输送带","countries":["印度尼西亚"],"company_types":["distributor"]}}`，随后询问缺失的公司名称。进度查询用 `{"action":"status"}`。不要用批量 `reply` 模拟多轮用户输入。也可以用脚本的 `--input <临时JSON路径>` 接口，但私人资料不能出现在 shell 命令历史中。每个会话使用稳定唯一的 conversation；不要跨用户复用。`step` 返回 `progress`, `question`, `notice`, `stage`, `done`, `output_dir`。状态存于 SQLite，可跨轮恢复。执行结果报错则保留原阶段，请用户补充。

- 供应商、产品、应用、国家、行业、目标岗位：向用户逐项提问；从文件提取后也要让用户核对。产品描述不得凭空增加技术参数。用户修改经销商类型或官网产品能力时，使用一次 `profile-update` 创建新草案并展示 `company_types` 与 `product_capabilities`，继续等待 ICP 确认。
- ICP `确认/修改`：先展示画像再由用户明确确认；不能替用户确认。
- ICP 确认后可说明 Apollo/Hunter 可选；未收到用户启用确认时直接走公开发现。用户回复「不使用」也保持公开发现，不得自行调用付费 API。
- 发现阶段 `搜索` 返回未核实命中；Agent 可通过公开页面核实企业身份/官网，保留原始 URL 与摘录，再把 `name,website,source_url,country,industry,source_excerpt` 整理为内部 dict 传入。用户不需要看 JSON；未经核实的搜索标题不能直接晋升。至少一家公司才能进入研究。
- 研究阶段为每家公司提供原文证据及 URL；把 `claim,excerpt,source_url,source_type` 传入。助手可打开原始网页核对原文后执行 `确认核验`，无法核实时执行 `跳过`；核验记录须标明 Agent，不能冒称用户核验。`评估` 后仅满足门槛的客户进入资格审批；进入或恢复 `qualification_review` 时展示返回的 `qualification_candidate`，包括企业名称、匹配原因、未核实维度和原始证据 URL，收到用户明确「通过」或「拒绝」后才提交资格决定。公开信号不证明采购意向。
- 草稿是可选项，默认跳过；若用户要写，只创建未审批草稿。不发邮件。
- 用户明确要求查询已研究企业的联系人时，若已确认 Apollo/Hunter，调用 `04-outreach-followup/contact-enrich`，`source` 只包含 `kind` 和本 Studio 会话的 `conversation`，绝不包含 Key。返回候选仍需核实来源、身份和邮箱；调用次数达到上限时停止并请用户重新授权。用户未选择外部服务时可使用 `local_contacts`。
- 用户明确要求同步授权收件箱时，若已确认 IMAP，调用 `04-outreach-followup/mailbox-sync`，`source` 包含 `kind=imap`、本会话 `conversation`、已确认的 `mailbox`、`authorized_by`；本地导出继续用 `local_mailbox`。只有人工核对发送条件并审批草稿后，才允许用 `send`；需要聊天配置的 SMTP 时传入 `conversation`，原环境变量 SMTP 路径无需该字段。
- `done` 后检查 `output_dir` 中的 `report.md`、`prospects.csv`、`result.json` 是否存在，用本机绝对路径的 Markdown 链接交付，并用通俗语言解释客户为什么被推荐、证据及下一步。

本 Skill 需要在 Studio 的 Skills 中安装/启用才会在新聊天中自动触发；项目源文件本身不等于安装成功。依赖仅 Python 标准库。详情见项目 README。
