---
name: 01-market-icp
version: 1.0.0
description: Use when 产品和目标市场资料. 生成待审批 ICP，明确产品、应用、国家、行业、采购角色。
---
# 01-market-icp

## 调用条件
产品和目标市场资料。

## 执行流程
1. 核对供应商、产品、应用、产品能力、目标国家、行业及采购链角色；缺少已确认的产品事实时停止。
2. 把 ICP 判断拆为 `required` 必要条件、`bonus` 加分条件、`excluded` 排除条件。没有证据支持的条件标为待核实，不写成企业事实。
3. 调用 `icp-create` 生成有版本号的草案，核对 JSON 结构及原始资料；人工确认后调用 `icp-approve` 发布该版本。
4. 仅将 `approved` 的 ICP ID 交给客户发现 Skill。记录审批人和时间；CLI 的 `--reviewer` 只是审计标签，生产环境须由宿主系统授权。
5. 可选 `jev-review-icp` 基于已经保存的 ICP 对行业焦点、应用描述清晰度和待澄清性进行一次 Studio JEV 影子判断；仅作为待人工复核建议，不自动修改 ICP、代替产品理解或执行审批。缺少授权时继续人工流程。

## 停止条件
未有人类确认产品事实和目标范围时停止；未经审批不得发现客户。

## 输入与输出
`data.operation=icp-create` 时，`data.profile` 必须含 `supplier`、`product`、`application`、`countries[]`、`industries[]`、`roles[]`；可含 `company_types[]`、`product_capabilities[]` 及 `icp_criteria`（`required[]`、`bonus[]`、`excluded[]`）。`company_types[]` 用于发现搜索词，省略时使用 `manufacturer`。输出返回 `icp_id`、版本、草案状态及结构化产品、市场、角色和条件。`icp-approve` 使用 `data.id` 和 `data.reviewer`，输出 `approved` 状态；重复审批失败。参考 `templates/profile.json`。

## 接口
主控调用 `python3 tradepilot.py --db <数据库路径> skill-invoke <输入JSON文件>`；`data.operation` 必须属于本 Skill。调用失败时检查 `error.code` 和已记录的任务状态。

输入输出使用统一 JSON 信封；字段及约束见 `../schemas/input.schema.json`、`../schemas/output.schema.json`，样例见 templates/。输出的 `data` 与 `references` 可传入下一个 Skill；只有 `completed` 状态可传递。运行时由 Ekko Studio 的主控 Agent 调用 CLI，不另建 Web 界面。
