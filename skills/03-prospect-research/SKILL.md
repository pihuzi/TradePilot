---
name: 03-prospect-research
version: 1.0.0
description: Use when 候选企业与可核验公开证据. 分别标记事实、推断和未知；人工核验证据、评分、资格审批。
---
# 03-prospect-research

## 调用条件
候选企业与可核验公开证据。

## 执行流程
1. 确认输入字段和数据来源；调用项目根目录 `python3 tradepilot.py --help` 检查接口。
2. 使用 `python3 tradepilot.py --db tradepilot.db evidence-add --help` 开始；按任务需要执行 `assess` 和其他命令。
3. 保存 JSON 结果和企业/ICP ID，提供原始证据 URL 与下一步；未核验事实不得写成采购意向。
4. 人工确认审批节点；禁止把 CLI 参数 `--reviewer` 当作真实身份认证，生产环境应由宿主系统授权并审计。

## 停止条件
未核验业务证据时不通过资格；岗位不等于决策权。

## 接口
主控调用 `python3 tradepilot.py --db <数据库路径> skill-invoke <输入JSON文件>`；`data.operation` 必须属于本 Skill。调用失败时检查 `error.code` 和已记录的任务状态。

输入输出使用统一 JSON 信封；字段及约束见 `../schemas/input.schema.json`、`../schemas/output.schema.json`，样例见 templates/。输出的 `data` 与 `references` 可传入下一个 Skill；只有 `completed` 状态可传递。运行时由 Ekko Studio 的主控 Agent 调用 CLI，不另建 Web 界面。
