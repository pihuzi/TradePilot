# TradePilot · AI 海外 B2B 客户开发 Agent

TradePilot 原创代码采用 [MIT License](LICENSE)。若以 Ekko Studio 作为商业运行宿主，还须遵守其独立的 BSL 1.1 授权条件；详见 [许可证与来源说明](doc/S1-22-许可证与来源.md)。

依据 [概要方案](doc/概要方案.md) 与 [设计规范](doc/设计规范.md) 实现的标准库 Python + SQLite 试点工作流。五个业务 Skill 位于 `skills/`，由 Ekko Studio/Agent Runtime 主控按需调用根目录 CLI；**没有独立 Web 前端，也没有内置模型或伪造的搜索结果**。CLI 的 JSON 输出可供 Agent 编排和 Markdown 报告生成。

## Studio 聊天式使用（推荐）

Token 用量、Studio JEV 影子判断和人工评估的接入方式见 [Token 与 Studio JEV 运行说明](doc/Token-JEV-运行与评估.md)。

在 Studio 聊天窗口直接说「开始开发客户」。TradePilot 聊天 Skill 将逐项询问产品、目标国家/行业/岗位，提示上传产品资料或直接用文字描述，再依次确认客户画像、展示搜索线索、核实企业及证据、审批资格、输出 Markdown 报告和可下载的 CSV/JSON。用户不需要运行命令、填写 JSON 或知道数据库 ID。说「继续开发客户」可恢复该会话的进度。

外部数据和真实邮箱为可选项。用户可在聊天中说「配置外部服务」，逐项选择 Apollo、Hunter、IMAP、SMTP 或「跳过」；也可在菜单回复「停用Hunter」等并确认停用。Apollo/Hunter 需要 API Key 和用户批准的最大调用次数；IMAP/SMTP 需要服务器、端口、邮箱账户、授权人及应用密码。配置后还须回复「确认启用」；只配置不会自动查询、收件或发信。Apollo/Hunter 的次数上限并非金额预算，供应商实际费用由账户定价决定。聊天中输入的 Key 不进入 TradePilot 的 SQLite 审计表，凭据保存在 `TRADEPILOT_SECRETS_DIR` 指定目录（默认 `.tradepilot-secrets/`）的权限 0600 文件中；**Studio 自身的聊天历史仍可能保存用户输入的 Key**，部署时应按实际密钥管理要求决定是否允许在聊天中提交。

启用后的 Skill 调用仅传 `source.kind` 与本会话 `source.conversation`，密钥由 Provider 本地读取。Apollo/Hunter 查询返回带原始来源 URL 的待核实联系人，不自动入库；IMAP 同步须匹配已确认的邮箱和授权人。已审批草稿使用聊天配置的 SMTP 发信时，`send` 的 `data.conversation` 必须是同一会话；原环境变量 SMTP 配置仍可使用。外部 API 的实际账户权限和响应需在部署环境核验；项目测试使用模拟供应商响应，不代表已用真实账户完成联调。

聊天适配器 `chat_flow.py` 按 Studio 会话标识保存状态，Skill 负责自然语言提问与附件阅读；它不自动发送邮件，也不把未经核实的搜索结果称作客户。本机 Studio 的 Skills 外部目录已注册为 `/root/u01/TradePilot/skills`，可在 Skills 列表看到启用的 `tradepilot-chat`；新聊天输入「开始开发客户」触发。不提供独立图形表单组件，而是聊天窗口内逐轮提问。

收集回答和审批时，同一条用户消息只推进一次聊天状态。若用户一次提供官网、产品、国家等多个明确字段，主控用一次 `profile-update` 更新画像；官网保存在 `supplier_website`，仍需核对公司名称。修改经销商类型或产品能力会产生新的待确认 ICP 草案。用户说「继续」不会批准 ICP；ICP 和客户资格必须收到明确的「确认」或「通过/拒绝」。ICP 确认后，助手可自行核实公开企业网页并记录为 Agent 证据核验，无法核实时跳过；到客户资格待审时停下来请用户决定。普通获客运行中不得通过直接改代码或数据库绕过阶段和审批。当前 Python 聊天接口依赖 Studio 主控如实传递用户消息，本身没有宿主签名机制来证明审批词确实由用户发出；生产环境若需强制防伪审批，须由 Studio 可信交互桥接提供这一证明。

## 旧版终端向导（非面向客户）

在项目目录运行：

```bash
python3 tradepilot.py --db tradepilot.db 开始开发客户
# 也可用英文别名：python3 tradepilot.py --db tradepilot.db start
```

向导按屏幕提示依次完成：①输入供应商、产品、应用、国家、行业和目标岗位；可提供 UTF-8 的 `.txt`/`.md`/`.json` 产品资料路径（不支持直接上传 PDF/Word，资料仅供核对，不自动解析成事实）；②确认 ICP；③可选公开搜索，人工核对后逐家录入企业，或导入 `examples/candidates.json` 格式的 JSON 数组；④逐家抓取官网、补充原文证据与 URL、人工核验、评分和资格审批；⑤可选创建未审批的触达草稿；⑥输出 `outputs/run-<轮次>/report.md`、`prospects.csv`、`result.json`。终端实时显示阶段、判断和待办。

中途按 Ctrl+C 暂停，重新运行同一命令会自动恢复最近一轮未完成流程；用 `--run-id <轮次>` 恢复指定轮次，用 `--new` 强制开启新一轮。资料不足可以在候选录入阶段暂停，不会生成虚构客户；拒绝 ICP 时可修改并创建新版本。向导**不会发送邮件或调用付费供应商**。要在 Agent 对话里使用，可让 Agent 在此项目目录运行上述命令并依据交互提示逐项向你询问；当前没有将这套终端提示自动映射为 Studio 聊天表单。

## 快速开始

```bash
python3 -m unittest discover -s tests -v
python3 tradepilot.py --help
python3 tradepilot.py --db tradepilot.db icp-create examples/icp.json
python3 tradepilot.py --db tradepilot.db icp-approve 1 --reviewer '审批人'
python3 tradepilot.py --db tradepilot.db search 1 --limit 10
# 或使用有来源的候选清单：
python3 tradepilot.py --db tradepilot.db discover 1 examples/candidates.json
python3 tradepilot.py --db tradepilot.db fetch 1
python3 tradepilot.py --db tradepilot.db evidence-add 1 examples/evidence.json
python3 tradepilot.py --db tradepilot.db evidence-verify 2 --reviewer '核验人'
python3 tradepilot.py --db tradepilot.db assess 1
python3 tradepilot.py --db tradepilot.db report 1
python3 tradepilot.py --db tradepilot.db stats
```

以上命令中的 ID 仅作示例，实际使用前读取上一步 JSON 输出。`search` 使用 Bing RSS 公开搜索（联网依赖，可能被封锁或返回零条），结果**仅为待核实搜索命中，写入候选表但不写入企业库**，标题、国家、行业和官网身份需人工核验后才能晋升；`discover` 输入来自用户/Agent 已核实的公开来源，不会自动搜索。`fetch` 仅抓取一个候选网站的有限 HTML 文本并存为未核验摘录，不自动认定采购需求。不能访问的页面报错，不会生成虚构证据。发现阶段不会发邮件。

`icp-create` 的 JSON 输入至少需要 `supplier`、`product`、`application`、非空字符串数组 `countries`、`industries`、`roles`；可增加产品能力和必要、加分、排除条件。每次创建新版本，批准前不能启动发现。`candidate-add` 的候选至少需 `name` 和 `source_url`，官网可待核实；`discover-sources` 按 ICP 与官网域名或名称和国家保守合并，并保留各条来源。证据需要 `claim`、`excerpt`、`source_url`；默认 `observed`、`unverified`，只有核验过的非发现证据才计入资格分。当前评分：国家 25、行业 25、核验业务证据最多 40、已核验官网额外 10。达到 60 分及至少一项已核验业务证据时进入人工审核，不自动通过资格；公开信号不证明采购意向。

S2 已增加五个业务 Skill 的统一 JSON 调用入口。`python3 tradepilot.py --db <数据库副本> skill-invoke <输入JSON文件>` 接收 [输入 Schema](skills/schemas/input.schema.json)，返回 [输出 Schema](skills/schemas/output.schema.json)；各 Skill 的 `templates/` 给出样例。新操作包括 `discover-sources`（Bing RSS、目录导入、已有搜索结果）、`research-site`（同域名多页面研究）、`reply-import`（导入授权邮箱取得的回复）和 `report-acquisition`（漏斗、来源质量及成本报告）。业务操作和参数见各 Skill 的 `SKILL.md`；`python3 -m skills.validate_structure` 可核查五个 Skill 的目录。执行记录保存 Skill 版本；旧记录的 `0.0.0` 表示历史版本未知。生成器 `python3 generate_skills.py` 默认只补缺失文件，显式 `--overwrite` 才替换已有内容。

S1-01 已建立按域名去重的 `company_master` 企业主表。`discover` 返回的 `master_company_id` 是跨 ICP 稳定的企业主 ID；原有 `company_id` 仍是 `companies` 表中按 ICP 保存的业务记录 ID，供现有 CLI、聊天、审批与触达流程使用。旧库首次连接时自动备份并迁移；操作和回滚方式见 [S1-01 迁移说明](doc/S1-01-企业主数据迁移.md)。

S1-02 增加 `company_icp_matches` 关联表，以 `(company_id, icp_id)` 保证同一企业主在同一 ICP 下只有一条关系，并通过 `prospect_id` 保留与现有业务记录的映射。升级与回滚方式见 [S1-02 迁移说明](doc/S1-02-企业ICP关联迁移.md)。

S1-03 对新导入企业统一名称与国家字段的 Unicode 和空白格式；官网域名去掉 `www.` 和末尾点号，并将国际化域名转换为 ASCII 键。同域名合并，单凭名称和国家相同不会自动合并；规则与历史数据边界见 [S1-03 身份规则](doc/S1-03-企业身份标准化.md)。

S1-04 将搜索线索存入独立的 `prospect_candidates` 表，人工核实前不创建企业。可用 `candidate-add <icp_id> examples/candidate.json` 录入线索，`candidate-list <icp_id>` 查看，再用 `candidate-promote <candidate_id> examples/candidate_verified.json --reviewer '核实人'` 晋升；迁移和回滚见 [S1-04 候选记录](doc/S1-04-候选企业记录.md)。

S1-05 提供只读迁移核对命令，比较旧库备份与升级后的企业、证据及其他旧表记录，并检查新关联。运行方式和结果解释见 [S1-05 旧数据核对](doc/S1-05-旧数据迁移核对.md)。

## 触达与反馈

```bash
python3 tradepilot.py --db tradepilot.db qualify 1 qualified --reviewer '审批人'
python3 tradepilot.py --db tradepilot.db contact-add 1 examples/contact.json
python3 tradepilot.py --db tradepilot.db contact-verify 1 --reviewer '核验人'
python3 tradepilot.py --db tradepilot.db draft 1 1 examples/draft.json
python3 tradepilot.py --db tradepilot.db draft-approve 1 --reviewer '审批人'
# 须先人工核验适用法域、联系人的邮箱与正文；显式配置 SMTP_HOST、SMTP_FROM 等
python3 tradepilot.py --db tradepilot.db send 1 --daily-limit 20
python3 tradepilot.py --db tradepilot.db feedback 1 unsubscribe --note '要求停止联系'
python3 tradepilot.py --db tradepilot.db enrich-authorize 1 Vendor contact --cost 1 --budget 5 --reviewer '审批人'
```

`send` 只有在人工资格、联系人邮箱人工核验及草稿审批、配置 SMTP 后才实际发送；支持 `SMTP_HOST`、`SMTP_PORT`（默认 465/TLS）、`SMTP_FROM`、可选 `SMTP_USER` 和 `SMTP_PASSWORD`。环境变量 `TRADEPILOT_STOP=1` 是全局停止开关。退订、拒绝、退信禁止再次触达。SMTP 接受不代表送达；`reply-import` 可导入授权邮箱取得的回复，聊天确认后的 IMAP 可通过 `mailbox-sync` 读取。`enrich-authorize` 仍只检查门槛、预算并记授权日志；Apollo/Hunter 联系人查询使用独立的聊天确认及调用次数限制。不得把 `--reviewer` 参数当成身份认证，生产部署必须由宿主系统实施授权与审计。联系人身份/邮箱即使有来源也默认未核验；邮件正文由人工提供，不由规则引擎臆造。

`stats` 的 `qualified` 为人工通过的企业数、`sent` 为 SMTP 接受次数、`positive_replies` 为登记的正向回复事件数、`opportunities` 为发生机会事件的去重企业数，`reply_rate=positive_replies/sent`（分母为零时为 null）。报告不自动更改 ICP。SQLite 文件包含个人数据，不应提交到版本库。

## 当前边界

这是可运行的本地试点实现：在线搜索仍依赖 Bing RSS；目录和已取得的搜索结果可离线导入，尚无贸易数据发现 Provider。官网研究支持同域名有限多页面，关键文本仍需人工核验。已支持聊天授权后的 IMAP 收件读取；邮箱 API 适配器、PDF 解析、技术邮箱投递验证、调度、身份鉴权与法规评估仍需部署方完善。联网源质量、站点条款和目标市场营销合规须由部署方评估。导出可重定向 CLI JSON 到文件，Markdown 研究结论由主控 Agent 依据结构化证据撰写；请勿将推断写成已证实事实。
