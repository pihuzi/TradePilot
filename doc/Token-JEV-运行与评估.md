# Token 与 Studio JEV 运行说明

TradePilot 保留五个业务 Skill 和聊天入口。JEV 只对 ICP 摘要、已核验的企业证据、已导入的邮件回复及已记录的反馈提供结构化影子建议；聊天主控对明确命令使用规则路由，并按保存的会话阶段选择业务 Skill。审核阶段含糊消息可请求意图影子建议，但不能触发审批。`chat_route` 返回本轮意图、Skill 与处理方式；报告导出留存第 5 个 Skill 的执行记录。现有规则、人工资格审核、退订和邮件发送审批继续生效。

## 连接 Ekko Studio

运行 TradePilot CLI 的环境需要设置 `TRADEPILOT_STUDIO_URL` 和 `TRADEPILOT_STUDIO_TOKEN`。前者是运行中的 Studio 根地址，后者是有权调用 Studio `POST /api/studio/jev/evaluate` 的会话或桥接令牌。Studio 中已配置的 JEV 凭据由 Studio 持有，无需在 TradePilot 中另设 TypeSafe API Key。可选 `TRADEPILOT_JEV_MODEL` 固定 Studio 支持的模型版本；每次审计还记录 Studio 响应中的实际模型版本。令牌不得写入 Skill 输入、配置文件或仓库。

本机 HTTP 地址仅允许 localhost；远程 Studio 必须使用 HTTPS。TradePilot 不会自动继承 Studio 登录态。若宿主尚未提供可供 CLI 使用的授权令牌，JEV Skill 会返回 `manual_review_required`，现有业务流程可继续由人工处理。

## 影子判断

- `jev-review-company`：输入已建立的 `company_id` 和可选 `model`。一次请求判断相关性、企业类型、产品匹配、证据支持、采购信号。仅发送企业字段、ICP 摘要和有来源的已核验证据，个人邮箱脱敏。
- `jev-review-batch`：输入 1～20 个 `company_ids`、必填固定 `model`，可选 `batch_size`。逐家独立调用并关联企业 ID；重复执行时复用未变化的成功项，仅失败项重新请求。
- `jev-review-reply`：输入已导入的 `reply_id` 和可选 `model`。一次请求判断回复意图、人工关注需求、跟进处理类别；保留原回复分类。
- `jev-review-icp`：输入已保存的 `icp_id`，通过白名单字段判断行业焦点与应用描述清晰度，不自动修改或批准 ICP。
- `jev-review-feedback`：输入已记录的 `event_id`，仅传事件与脱敏备注作反馈归类，不修改原事件和业务统计。
- `chat_flow.step(..., {"action":"classify-intent", "message":"..."})`：仅返回结构化意图建议，不触发流程或审批。

企业、回复、ICP 与反馈操作都通过 `skill-invoke` 的 JSON 信封调用。成功时返回 `pending_human_review`。固定模型以 Provider、请求模型、实际版本、模板版本、规则版本和输入指纹命中缓存；动态别名仅在 Provider 能重新解析当前版本时复用，无法解析的默认模型重新判断。服务失败时返回人工复核状态；超预算时明确报错并提示人工处理。路由选择记录于 `model_route_decisions`，JEV 仍不能自动推进任何高风险业务状态。问题模板位于 `intelligence/jev_questions/`。

企业判断的历史证据摘要只保留证据声明、ID、URL、时间和状态；模型请求发送新增证据的完整摘录。摘要从已成功判断的上下文快照复用，输入变更时缓存失效。可设置 `TRADEPILOT_MAX_INPUT_TOKENS` 启用严格预算，但所选 Provider 必须提供准确的 `count_input_tokens`；当前 Studio 适配器没有调用前计数能力，设置后会拒绝调用而非使用字符估算冒充 Token 数。

## 用量与人工评估

```bash
python3 tradepilot.py --db <数据库路径> token-usage
python3 tradepilot.py --db <数据库路径> token-usage --company-id 12
python3 tradepilot.py --db <数据库路径> token-baseline 1
python3 tradepilot.py --db <数据库路径> jev-evaluate labels.json
```

`labels.json` 是人工标注数组，例如：

```json
[
  {"evaluation_id": "已保存判断的 UUID", "question": "company_type", "expected": "manufacturer"},
  {"evaluation_id": "已保存判断的 UUID", "question": "evidence_support", "expected": true}
]
```

评估报告输出各 Choice/Score 问题的准确率与混淆矩阵，并对 Noul 问题列出 0.5、0.7、0.9 阈值的精确率、召回率与覆盖率。报告不设置生产阈值，也不启用自动路由。应以固定 ICP 的 20 家真实候选和人工标签记录改造前后质量；样本缺失时指标保持未知。

`token-usage` 按 Provider、Skill 和企业汇总 TradePilot 主动调用的模型，并列出有记录的 JEV Skill 结果缓存命中率。缓存命中率只覆盖已完成的 Skill 调用；直接调用 Python 服务的命中不在分母内。Studio 主控 Agent 的通用 LLM 用量需要从 Studio 单独取得，当前没有经核实的用量导出接口或相同 20 家企业的前后对照数据。本地 `tradepilot.db` 为旧版数据库，不是 V37 生产副本；迁移回归测试使用临时 V37 数据库及历史判断记录。Studio 未提供用量、模型计费未知或人工标签缺失时，相应成本及质量指标保持 `null`，不能据此宣称已节省 Token。

本次针对 V38 的迁移测试从空库构建 V37 表及同名索引，并检查企业和回复历史判断的关联、记录数量及外键；不会修改原始业务数据库。对基线提交 `07a5ccf` 的 GitHub Actions 查询显示 CI 已完成且成功。当前分支的新提交仍需其自己的 CI 运行结果。
