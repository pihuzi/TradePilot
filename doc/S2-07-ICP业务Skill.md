# S2-07 ICP 业务 Skill

## 修改前

`01-market-icp` 支持基础产品、国家、行业和角色字段，有草案版本与人工审批；产品能力和 ICP 必要、加分、排除条件没有结构化字段。

## 改造

`icp-create` 可接收 `product_capabilities[]` 和 `icp_criteria` 中的 `required[]`、`bonus[]`、`excluded[]`，检查字段类型及非空条目；草案输出显式返回这些条件。原有调用省略新字段仍可创建草案。Skill 文档给出判断规则、输入和输出，`templates/profile.json` 提供样例。审批继续发布已有版本；未审批 ICP 仍无法启动发现。

## 验收

测试验证结构化条件创建及审批、非法条件拒绝、重复审批和未审批发现限制。无数据库结构变更，已有 ICP JSON 数据兼容。下一项为 `02-prospect-discovery` 的搜索策略、多源发现与来源追踪。
