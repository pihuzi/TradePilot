# S2-01 Skill 目录规范

## 修改前

五个业务 Skill 已包含相同的目录和基础文件，但缺少可执行的结构契约；后续修改可能漏掉必需文件。`tradepilot-chat` 是聊天适配器，不属于五个业务 Skill。

## 改造

`skills/skill_structure.py` 声明五个业务 Skill、四个必需子目录和十个必需文件，并核对 `SKILL.md` 的 frontmatter `name` 与目录名一致。`python3 -m skills.validate_structure` 输出 JSON；结构错误时退出码为 1。该命令只读取文件，不改写 Skill 内容。

## 验收

- 五个业务 Skill 使用一致结构，校验结果为 `{"valid": true, "errors": []}`。
- 缺少目录、文件或错误的 Skill 名称可定位到具体 Skill。
- 专项测试覆盖当前目录和缺失文件、错误退出码。

本项无数据库变更。下一项为 S2-02 统一 JSON 输入输出规范。
