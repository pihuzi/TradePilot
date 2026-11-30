# S1-13 Skill 执行记录

版本 9 新增 `skill_runs`，用 `skill_run_id` 标识单次 Skill 调用，并通过 `task_id` 关联 `task_runs`。记录 Skill 名称、JSON 输入、JSON 输出、运行状态和开始、结束时间。CLI 命令按五个业务 Skill 的职责映射；Studio 聊天按消息进入时的阶段映射；终端引导按执行阶段映射。查询 `skill_runs` 与 `task_runs` 可还原一次入口调用涉及的 Skill 执行。

CLI 输入记录命令参数和输入文件路径，输出记录 CLI 结果；聊天输入记录阶段与消息，输出记录响应；引导输入记录阶段和轮次 ID，输出记录阶段结果。由于目前五个 `process.py` 仍转发根 CLI，这些记录对应实际业务执行入口；后续 S2 的统一 Skill 调用接口将进一步规范调用边界。失败的 CLI 与聊天调用标记 `failed`，引导中的可处理阶段错误也标记 `failed`；主动暂停保留阶段，并记录该次调用已结束。

旧库升级前保存 `.pre-skill-runs-v9.bak`（v8 快照）。回滚时停写、恢复快照；之后的写入需先导出。测试命令：`python3 -m unittest discover -s tests -p test_skill_runs.py -v`。
