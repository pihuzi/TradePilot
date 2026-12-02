# JEV 企业影子判断

`jev-review-company` 通过 `02-prospect-discovery` Skill 调用。服务按 `prospect_screen.v1.json` 一次提出相关性、企业类型和产品匹配三个结构化问题。输入由 Context Manager 从企业、ICP 和已核验证据白名单构造，联系人邮箱不会进入请求。回答和概率保存在 `jev_evaluations`（迁移 v35），包括实际模型版本、模板版本、业务规则版本、上下文哈希、费用元数据和过期时间。

当前没有经人工标注集校准的阈值，所有成功结果均是 `pending_human_review`。失败结果为 `manual_review_required`。同一输入只在显式固定模型版本时缓存；新增已核验证据、ICP 或规则变更会改变缓存键。该操作不更新企业状态、不批准资格，也不发送邮件。
