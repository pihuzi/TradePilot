# S3-04 Signal Provider

## 修改前

发现来源包括搜索与目录，没有统一的公开业务信号输入，也无法将招聘、扩产、采购公告和产品线变化与候选企业关联。

## 改造

新增 `signal` Provider，要求企业名称、来源 URL、信号类型、原文摘要和带时区的观察时间。支持 `hiring`、`expansion`、`procurement_notice`、`product_change` 四类。发现原因明确标为研究线索和采购意向未核实；候选仍不自动进入正式企业库。v17 迁移新建 `candidate_signals`，通过候选 ID 关联信号原文、类型、URL 和时间，并保留通用 `candidate_sources` 来源记录。

已有数据库升级前自动生成 `.pre-candidate-signals-v17.bak`；回滚需停写并恢复该快照，先导出升级后新增信号。原始 `tradepilot.db` 不在实施时打开修改。

## 验收

测试验证四类信号可关联同一候选、来源 URL 可追溯，缺少企业身份或来源被拒绝，招聘信号不被写成已核实购买意向。下一项 S3-05 为付费数据 Provider 边界。
