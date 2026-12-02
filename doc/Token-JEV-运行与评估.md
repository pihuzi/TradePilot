# Token 与 Studio JEV 运行说明

TradePilot 保留五个业务 Skill 和聊天入口。JEV 只对 ICP 摘要、已核验的企业证据、已导入的邮件回复及已记录的反馈提供结构化影子建议；可选聊天意图分类不改变工作流阶段。现有规则、人工资格审核、退订和邮件发送审批继续生效。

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

企业、回复、ICP 与反馈操作都通过 `skill-invoke` 的 JSON 信封调用。成功时返回 `pending_human_review`，同一输入、Provider、模板版本、规则版本及固定模型版本命中有效缓存时返回 `cached=true`。服务失败时返回人工复核状态；超预算时明确报错并提示人工处理。不自动推进任何高风险业务状态。问题模板位于 `intelligence/jev_questions/`。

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

`token-usage` 按 Provider、Skill 和企业汇总 TradePilot 主动调用的模型，并列出有记录的 JEV Skill 结果缓存命中率。缓存命中率只覆盖已完成的 Skill 调用；直接调用 Python 服务的命中不在分母内。Studio 主控 Agent 的通用 LLM 用量需要从 Studio 单独取得。Studio 未提供用量、模型计费未知或人工标签缺失时，相应成本及质量指标保持 `null`，不能据此宣称已节省 Token。
