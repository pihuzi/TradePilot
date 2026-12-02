---
name: 05-acquisition-intelligence
version: 1.0.0
description: Use when 企业、证据、触达和转化事件. 统计有明确口径的企业、回复及机会；反馈用于提出 ICP 建议，绝不自动改正式版本。
---
# 05-acquisition-intelligence

## 调用条件
企业、证据、触达和转化事件。

## 执行流程
1. 选择全局或指定 ICP 版本，调用 `report-acquisition` 查询候选、发现、研究、合格、触达、回复和商机数据。
2. 核对各阶段分母与转化率；没有真实事件或阶段数据不一致时显示未知，不编造转化率。
3. 比较带来源记录的 Provider 候选数、晋升数和合格数；把未记录来源的历史候选单独说明。
4. 按搜索、数据、模型、邮件和未分类归集已记录费用。分别显示已知美元、其他币种与未知价格调用；只在全局口径计算每个合格客户的已知美元成本。
5. 对同一供应商各 ICP 版本比较至少 5 家真实触达后的正向回复率。基于计数与领先版本提出待人工审核的建议；样本不足时继续收集反馈，不自动修改已批准版本。
6. 周期报告使用 `report-acquisition-period` 指定 `start` 和 `end` 日期，核对该期发现的企业队列与同期记录费用。

## 停止条件
样本不足时仅提出待审建议，不将候选数当有效客户数。

可选 `jev-review-feedback` 输入已经记录的 `event_id`，使用 Studio JEV 对失败原因/反馈类型做影子分类；保留原始事件和漏斗统计，结果只进入人工复核，绝不自动修改 ICP 或销售状态。缺少 Studio 授权时继续规则/人工流程。

## 分析输入与输出
`data.operation=report-acquisition` 可附 `data.icp_id`。输出含 `funnel`、`conversion_rates`、`source_quality`、`provider_effectiveness`、`icp_version_effectiveness`、`cost`、`icp_suggestions`。来源质量只包含有 `candidate_sources` 的候选；费用按 `cost.by_category` 给出，未知价格调用单独计数。单位合格客户成本仅为全局已知美元部分。建议含实际计数、比率、比较版本与建议动作，均标记 `pending_review`。人工核对后通过 `01-market-icp` 的 `icp-create` 建立新草案，再用 `icp-approve` 批准；旧版本保留。

`data.operation=report-acquisition-period` 必须含 `start` 和 `end`（`YYYY-MM-DD`，结束日期不包含），可含 `icp_id`。输出 `cohort_funnel`、`conversion_rates`、`cost` 和周期边界。本期发现企业的后续状态按当前快照统计，费用按记录时间截取；带 ICP 筛选时费用仍为全局，单位成本留空。

## 接口
主控调用 `python3 tradepilot.py --db <数据库路径> skill-invoke <输入JSON文件>`；`data.operation` 必须属于本 Skill。调用失败时检查 `error.code` 和已记录的任务状态。

输入输出使用统一 JSON 信封；字段及约束见 `../schemas/input.schema.json`、`../schemas/output.schema.json`，样例见 templates/。输出的 `data` 与 `references` 可传入下一个 Skill；只有 `completed` 状态可传递。运行时由 Ekko Studio 的主控 Agent 调用 CLI，不另建 Web 界面。
