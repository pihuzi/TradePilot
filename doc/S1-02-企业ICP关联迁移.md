# S1-02 企业与 ICP 关联迁移

## 数据关系

`company_icp_matches.company_id` 指向 `company_master.id`，`icp_id` 指向 `icp_profiles.id`；两者组成唯一关系。`prospect_id` 唯一指向原有 `companies.id`。这样每个 ICP 仍保留各自的候选状态、评分及其证据/触达记录，同时能按企业主 ID 查询全部 ICP 关联。新发现企业时，数据库触发器自动建立关联并验证映射一致性。

本轮不迁移 ICP 专属状态、评分或证据归属；旧 CLI、聊天入口和 `company_id` 参数继续指向 `companies.id`。

## 升级与核对

已有 v1 数据库首次连接时，会在同目录创建 `<数据库路径>.pre-company-icp-v2.bak`，然后在事务中回填关联记录，将 SQLite `user_version` 设为 2。从 v0 直接升级时，会分别保存 v0 和 v1 快照。也可显式执行：

```bash
python3 -m migrations.company_icp_v2 --db /path/to/tradepilot.db
```

迁移可以重复执行。核对时，`companies` 和 `company_icp_matches` 的行数应相等，下面查询应返回 0：

```bash
sqlite3 /path/to/tradepilot.db 'SELECT COUNT(*) FROM companies AS c LEFT JOIN company_icp_matches AS m ON m.prospect_id=c.id WHERE m.id IS NULL OR m.company_id<>c.master_company_id OR m.icp_id<>c.icp_id;'
```

`PRAGMA foreign_key_check;` 应无输出。

## 回滚

停止数据库写入，保留现库以便排查，用 `.pre-company-icp-v2.bak` 恢复到 v1。若从 v0 直接升级，也可用 `.pre-company-master-v1.bak` 恢复到 v0。备份之后产生的数据不在快照中，恢复前需先评估并导出。
