# S2-06 Skill 测试体系

## 修改前

五个 Skill 的 `tests/` 仅有案例名 JSON，没有可执行测试；无法逐 Skill 验收正常、异常和边界行为。

## 改造

五个业务 Skill 各增加 `tests/test_scenarios.py`，共 15 个可执行场景。共享 fixture 使用临时 SQLite 库，通过 S2-03 统一接口调用真实 Core 逻辑；根测试发现器 `tests/test_business_skill_scenarios.py` 加载五组场景。

测试覆盖 ICP 草案及重复审批、未审批 ICP 的发现拦截、候选去重、推断证据的人工核验限制、仅发现证据的资格边界、未审批邮件发送拦截、停止联系状态、反馈事件合法性和零发送时的统计口径。

## 验收

每个业务 Skill 均有正常、异常、边界三项测试；专项测试 15 项通过。测试使用临时数据库，不修改原始 `tradepilot.db`。无数据库迁移。下一步按清单 5.2 逐个扩展五个业务 Skill 的具体能力。
