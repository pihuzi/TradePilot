# S1-09 证据关联 ICP 条件

`evidence_icp_criteria` 按证据 ID、ICP ID、条件键和值保存关联，同一证据可关联多个条件。允许的条件键是当前 ICP 结构中的 `product`、`application`、`countries`、`industries`、`roles`；输入值必须存在于该企业所属 ICP 的对应字段。新增证据可携带 `related_icp_criteria: [{"key":"industries","value":"Machinery"}]`，统一证据输出与报告返回相同列表。重复录入同一证据可补充新关联，不重复创建证据行。

版本 5 迁移创建关联表与 ICP 查询索引，旧证据不自动关联任何条件，以免把模型推断当成事实。插入和改写关联时，数据库检查证据所属企业与 ICP 是否一致。旧库首次升级前保存 `.pre-evidence-criteria-v5.bak`；回滚时停写后用该快照恢复至 v4，备份后的写入需先导出。

本项只建立可追溯关联，不改变现有评分；评分引用具体证据属于后续评分任务。测试命令：`python3 -m unittest discover -s tests -p test_evidence_criteria.py -v`。
