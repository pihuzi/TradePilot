# S3-26 联系人补全 Provider

`providers/contacts.py` 定义 `ContactProvider.enrich(company,limit)` 统一接口、`AdapterContactProvider` 适配边界以及注册工厂。业务 Skill 固定使用 `contact-enrich`，供应商切换只需更换 `source.kind`；无需修改业务 Skill。Apollo、Hunter 名称已预留，未安装适配器时明确报未配置，不发起网络或付费调用。

可运行的 `local_contacts` 接收本地候选数组，验证岗位、来源 URL 与邮箱格式，返回带来源、采集时间、角色依据和独立邮箱状态的待核实候选。补全候选不会自动写入联系人表或标为已核验；核实后通过 `contact-add` 保存。测试覆盖本地补全、两种可替换适配器、缺来源拒绝与供应商未配置边界。无数据库迁移。
