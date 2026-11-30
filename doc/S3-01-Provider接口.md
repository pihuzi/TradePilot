# S3-01 发现 Provider 接口

## 修改前

S2 的三个发现来源由 `skills/invoke.py` 按类型逐个硬编码创建，新增来源必须修改 Skill 调度分支。Provider 使用 `search(strategy, limit)`，返回字段和异常缺少统一契约。

## 改造

`providers/discovery_contract.py` 定义 `DiscoveryProvider.search(query, filters, limit)`、Provider 注册与创建函数，以及稳定的 `INVALID_PROVIDER`、`UNKNOWN_PROVIDER`、`INVALID_RESULT`、`PROVIDER_FAILURE` 错误码。返回的每条候选必须有名称、来源类型、URL 和发现原因；来源类型须与 Provider 声明一致。`discover-sources` 按注册表创建 Provider，新增来源只需注册工厂，无需改 Skill 分发逻辑。现有 Bing RSS、目录导入和搜索结果来源已迁移到新接口，已有 JSON 调用兼容。

先校验本次所有 Provider 结果，再写候选和来源记录，因此格式错误不会留下本次部分候选。Provider 运行错误会进入现有 `task_runs`、`skill_runs` 失败审计。业务来源仍是待核实候选，不自动进入正式企业库。

## 验收

测试从统一 Skill 入口调用新注册的第三方 Provider，核对候选与来源；还覆盖字段缺失、未知类型、类型错误、来源故障和缺少 Provider 身份。无数据库迁移。下一项 S3-02 将扩展搜索策略与 Search Provider。
