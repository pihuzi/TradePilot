# S2-03 Skill 调用接口

## 修改前

CLI、聊天和向导会记录 Skill 执行，但主控没有统一的 JSON 调用入口，也没有稳定错误码。业务操作只能通过各自的 CLI 参数触发。

## 改造

主控使用 `python3 tradepilot.py --db <路径> skill-invoke <输入JSON文件>`。输入遵守 S2-02 信封，`data.operation` 使用现有 CLI 操作名，其他参数放在 `data` 中。例如创建 ICP：

```json
{
  "schema_version": "1.0",
  "task_id": "task-001",
  "skill_name": "01-market-icp",
  "data": {"operation": "icp-create", "profile": {"supplier": "Factory", "product": "Belt", "application": "Conveying", "countries": ["Germany"], "industries": ["Machinery"], "roles": ["Buyer"]}},
  "references": [],
  "approval_required": true
}
```

`skills/invoke.py` 校验输入及 Skill 与操作的归属，通过现有 Core 函数执行，并写入 `task_runs` 和 `skill_runs`。输出使用标准信封，完成时 `data` 保存业务结果，`references` 保存主要记录 ID；失败时 `error` 含 `code` 和 `message`。前置错误码为 `INVALID_INPUT`、`UNKNOWN_OPERATION`、`SKILL_MISMATCH`、`DUPLICATE_TASK_ID`，业务规则失败为 `BUSINESS_RULE_ERROR`。CLI 失败返回退出码 1。

调用接口不会用 `approval_required` 布尔值跳过 Core 的 ICP、资格、邮件审批与发送限制。执行已使用的 `task_id` 会被拒绝。原有 CLI 参数、聊天入口和向导继续可用。

## 验收

测试覆盖标准调用、任务与 Skill 记录、业务失败、错误归属以及 CLI 调用。无数据库结构变更。下一项为 S2-04 Skill 版本追踪。
