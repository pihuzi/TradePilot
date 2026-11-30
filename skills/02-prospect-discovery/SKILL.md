---
name: 02-prospect-discovery
version: 1.0.0
description: Use when 已批准 ICP 与公开候选来源. 记录有来源的候选企业并按 ICP+域名去重；搜索标题不等于事实。
---
# 02-prospect-discovery

## 调用条件
已批准 ICP 与公开候选来源。

## 执行流程
1. 确认 ICP 已审批；从产品、国家、行业和企业类型生成有上限的搜索组合。
2. 通过 `discover-sources` 调用 Bing RSS、目录、已取得的搜索结果或公开业务信号 Provider；每条结果需有名称、来源 URL 和发现原因。
3. 归一化名称、国家和官网域名；同一 ICP 下相同域名的结果合并为一个未核实候选，分别保存每个来源。
4. 向主控返回候选 ID、策略和来源；人工核实身份、官网与来源后才能晋升正式企业。搜索标题不等于企业事实。

## 停止条件
来源缺失或 ICP 未批准时停止；不触达。

## 多来源输入
`data.operation=discover-sources`，`data.icp_id` 为已审批 ICP，`data.sources` 是非空数组。来源类型支持 `bing_rss`、`directory` 和 `search_results`；后两者提供 `items[]`。目录可设置 `directory_kind` 为 `directory`、`association` 或 `exhibition`。每项含 `name`、`source_url`、`discovery_reason`，可含 `website`、`country`、`industry`。目录记录按 ICP 中已知国家和行业筛选，缺失的字段仍保持未知。输出 `strategy` 与去重后的 `candidates[]`；`candidate_sources` 保存每条来源。`bing_rss` 需要可用网络，目录和已取得的搜索结果可离线运行。

`signal` 来源也接收 `items[]`，每条包含 `name`、`source_url`、`signal_type`（`hiring`、`expansion`、`procurement_notice`、`product_change`）、`signal_text` 和带时区的 `observed_at`。信号与候选关联存储；招聘、扩产和采购公告只是研究线索，不等于已验证采购意向。

## 接口
主控调用 `python3 tradepilot.py --db <数据库路径> skill-invoke <输入JSON文件>`；`data.operation` 必须属于本 Skill。调用失败时检查 `error.code` 和已记录的任务状态。

输入输出使用统一 JSON 信封；字段及约束见 `../schemas/input.schema.json`、`../schemas/output.schema.json`，样例见 templates/。输出的 `data` 与 `references` 可传入下一个 Skill；只有 `completed` 状态可传递。运行时由 Ekko Studio 的主控 Agent 调用 CLI，不另建 Web 界面。
