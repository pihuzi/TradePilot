# S4-19 ICP 效果分析

`report-acquisition` 新增 `icp_version_effectiveness`，按同一供应商的 ICP 版本列出发现、当前合格、已触达、正向回复及商机企业数，以及发现到合格、触达到正向回复和触达到商机的转化率。传入 `icp_id` 时仍列出该 ICP 所属供应商的所有版本，便于直接比较。

正向回复率仅统计已有发送记录的企业。至少 5 家已触达企业的版本参与比较；正向回复率唯一最高且大于零的版本标记 `observed_leader`。样本不足标记 `sample_insufficient`，并列或零回复不判定领先。这是观察到的历史结果，不自动改变 ICP 审批状态。
