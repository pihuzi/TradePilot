# S2-02 Skill 输入输出规范

## 修改前

五个 Skill 有相同的占位模板，但没有 JSON Schema 或跨 Skill 传递规则；字段如 `input_reference`、`output_reference` 和 `task_status` 没有统一校验。

## 改造

五个模板采用版本为 `1.0` 的统一 JSON 信封。输入包含 `task_id`、`skill_name`、`data`、`references` 和 `approval_required`；输出包含相同的任务和 Skill 标识、`status`、UTC `created_at`、`data`、`references` 及结构化 `error`。字段约束在 `skills/schemas/` 的 JSON Schema 中，Python 校验和传递函数在 `skills/io_contract.py`。

只有 `completed` 的输出可传入下一 Skill；传递时复制 `data` 和 `references`，并要求下一阶段重新履行审批。`data` 承载该 Skill 的具体业务结果；`references` 的每项至少有 `type`、`id`，可附来源地址等元数据。原始 CLI 参数及结果的适配留给 S2-03。

## 验收

五个业务 Skill 的输入、输出样例均通过统一校验；测试验证完成态结果能作为下一个 Skill 的输入，错误状态和缺少字段被拒绝。无数据库变更。下一项为 S2-03 统一调用接口。
