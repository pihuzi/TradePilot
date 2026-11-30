# S3-02 Search Provider

## 修改前

发现策略只使用 ICP 中第一项国家和行业，固定附加 `manufacturer`。Bing RSS Provider 只执行单条查询，无法覆盖多国、多行业与不同企业类型组合。

## 改造

`providers/search.py` 将产品、国家、行业和 `company_types` 组合为去重的查询词，最多生成 20 条，防止组合爆炸。ICP 可指定企业类型；旧版 ICP 未指定时默认 `manufacturer`。Bing RSS Provider 按顺序查询，达到调用的候选数量上限即停止；每条结果带查询词、来源 URL 和搜索摘要。无效 RSS 报 Provider 故障，搜索命中仍只是待核实候选。现有 `discover-sources` 入口无需改变。

## 验收

离线 RSS 测试覆盖 2×2×2 组合、查询上限、来源追踪和无效 XML；ICP 测试覆盖企业类型的结构化输入及非法值。网络可用性未由离线测试证明。无数据库迁移。下一项 S3-03 为目录 Provider。
