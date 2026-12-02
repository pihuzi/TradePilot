# TradePilot Token 优化改造任务清单 V1.0

> 版本：V1.0\
> 日期：2026-12-01\
> 项目：TradePilot\
> 改造主题：基于 Context Engineering + JEV（TypeSafe System One）+
> 规则引擎的低 Token Agent 执行架构\
> 适用范围：TradePilot S0--S4 后续迭代\
> 文档状态：开发规划稿，实施前需结合仓库当前代码复核文件路径与接口

------------------------------------------------------------------------

## 1. 项目背景

TradePilot 当前采用聊天入口、主控 Agent、五个业务 Skills、Python
执行模块和 SQLite
数据层的架构。随着业务流程扩展，若每个步骤都由通用大模型读取完整历史、重新加载
Skill、重复分析企业资料并生成解释，会产生较高的输入
Token、模型调用次数和执行成本。

本次改造的目标不是单纯更换模型，而是重新划分工作职责：

-   **Python / SQL / 规则引擎**：负责确定性、可验证、可重复的操作。
-   **JEV（TypeSafe System
    One）**：负责有明确候选范围或评分标准的结构化判断。
-   **通用 LLM**：负责开放式推理、复杂矛盾分析、自然语言生成和用户交互。
-   **SQLite /
    文件存储**：负责持久化业务状态、企业档案、证据和模型结果。
-   **Context Manager**：负责每次调用只组装当前任务真正需要的上下文。

核心原则：

> 不让 LLM
> 重复处理已经结构化、已经判断过、或可以由代码直接计算的信息。将可枚举的问题交给
> JEV，将开放式理解与生成保留给通用 LLM。

## 2. JEV 的定位与使用边界

### 2.1 JEV 是什么

JEV 是 TypeSafe AI 的 System One 决策模型。调用方提供：

-   `state`：需要判断的上下文，可以是字符串、对象或数组。
-   `questions`：一个或多个预先定义的问题。
-   每个问题指定类型、指令和可选判定标准。

JEV 返回与问题名称对应的结构化答案。主要问题类型包括：

  ----------------------------------------------------------------------------------------------
  类型                    用途                    TradePilot 示例
  ----------------------- ----------------------- ----------------------------------------------
  `noul`                  是/否概率判断           企业是否属于目标行业？是否出现明确采购信号？

  `choice`                从有限选项中选择        企业类型、回复意图、客户阶段、拒绝原因

  `score`                 按有序等级评分          产品匹配程度、证据强度、采购信号强度
  ----------------------------------------------------------------------------------------------

一次请求可以包含多个问题，由 JEV 对同一份 `state`
并行回答。应优先把针对同一企业或同一封邮件的独立判断合并到一次请求中，避免拆成多次调用。

官方 API： - `POST https://api.typesafe.ai/v1/systemone` -
`GET https://api.typesafe.ai/v1/models` - API
文档：<https://api.typesafe.ai/docs> -
官方产品说明：<https://typesafe.ai/>

### 2.2 JEV 不应该承担的工作

JEV 不是通用聊天模型，也不负责生成任意文本。因此不应将以下任务交给 JEV：

-   编写开发邮件、客户报告或自然语言解释。
-   制定复杂的市场进入策略。
-   对大量互相矛盾的证据进行长篇推理并给出论证。
-   代替 Python 执行去重、排序、聚合、统计、金额计算和状态流转。
-   在缺少证据时推断企业真实采购意图。
-   直接执行邮件发送、数据删除、审批等有副作用的操作。

这些任务分别交给通用 LLM、规则引擎或人工审批。

### 2.3 置信度使用原则

JEV
的结构化输出不等于事实绝对正确。类型约束只能保证输出符合预定义结构，不能保证判断本身正确。

TradePilot 必须：

1.  保存 JEV
    的原始答案、概率分布、confidence（若该题型返回）和模型版本。
2.  按业务问题分别设置阈值，不使用一个全局阈值。
3.  对低置信度、证据冲突、高风险操作转人工或通用 LLM 复核。
4.  通过人工标注样本持续评估准确率、召回率、误判率和阈值效果。
5.  不把 JEV 输出的概率直接解释为经过 TradePilot
    数据集验证的真实概率；先做本项目校准测试。

### 2.4 版本与价格管理

开发时通过 `GET /v1/models`
获取账户可用模型，并将实际模型版本记录到每次调用日志。生产环境应支持固定模型版本，避免模型别名更新造成行为变化。

TypeSafe 官方帮助中心在 2026-11-03 标示的价格为每百万输入 Token 0.042
美元，输出 Token
免费；价格、限额、可用模型和计费政策可能变化，实施时必须以账户控制台和官方文档为准。

JEV 仍需传入 `state` 和问题定义，因此它并不消除输入
Token。其价值在于以低成本结构化判断替代一部分更昂贵的通用 LLM
调用，并让代码根据结果执行确定性分支。

------------------------------------------------------------------------

## 3. 改造目标

### 3.1 业务目标

1.  保留 TradePilot 五阶段业务流程和现有 Skills，不因 Token
    优化重写业务架构。
2.  用户仍然通过聊天窗口与 Agent 交互。
3.  业务流程由状态机和 Python 工作流驱动，不依赖模型每一步自由规划。
4.  对同一份企业资料尽量只做一次抽取和一次综合判断，后续阶段复用结果。
5.  将分类、路由、评分、筛选等结构化判断迁移到 JEV 或规则引擎。
6.  通用 LLM 只处理开放式推理、复杂分析和文本生成。
7.  所有模型调用均可追踪 Token、成本、延迟、缓存命中和业务质量。

### 3.2 技术目标

  --------------------------------------------------------------------------------------------
  指标                    目标方向                说明
  ----------------------- ----------------------- --------------------------------------------
  通用 LLM 调用次数       明显下降                将分类、简单评分和路由从通用 LLM 中拆出

  重复上下文 Token        明显下降                通过结构化状态、摘要、缓存和增量上下文实现

  每家企业研究成本        可度量、逐步下降        以企业为单位核算模型与数据源成本

  企业研究结果复用率      提高                    报告、评分、邮件共用同一研究档案

  流程稳定性              提高                    Python 状态机负责阶段推进

  业务准确性              不低于基线              Token 降低不能以牺牲客户质量为代价
  --------------------------------------------------------------------------------------------

不在没有基线数据前承诺固定节省百分比。先建立当前版本的 Token
与质量基线，再做 A/B 对照。

------------------------------------------------------------------------

## 4. 目标架构

``` text
用户聊天入口
    |
    v
轻量主控 Agent
    |-- 识别用户意图（必要时调用 JEV）
    |-- 收集缺失参数
    |-- 将自然语言请求映射为业务命令
    |
    v
Workflow Orchestrator（Python 状态机）
    |-- 读取当前任务状态
    |-- 决定下一业务步骤
    |-- 加载所需 Skill / Tool
    |-- 检查审批与权限
    |
    +--------------------+
    |                    |
    v                    v
确定性执行层          智能判断层
Python / SQL          JEV / 通用 LLM
    |                    |
    |                    |-- JEV：分类、路由、评分、证据支持判断
    |                    |-- LLM：复杂推理、开放式分析、邮件与报告生成
    |                    |
    +----------+---------+
               |
               v
Context Manager + Result Cache
               |
               v
SQLite / 文件存储
任务、会话摘要、企业档案、证据、分析结果、审批、模型调用记录
               |
               v
结果摘要返回聊天窗口
```

### 4.1 设计约束

-   聊天历史不作为唯一工作记忆。
-   每个业务任务必须有稳定 `task_id` 和 `conversation_id`。
-   Agent 不应在每轮对话中重新规划整个业务流程。
-   Skill 文档按需加载；Skill 的稳定规则不应重复塞入每次模型请求。
-   JEV 与通用 LLM 统一通过 Model Gateway 调用。
-   任何缓存都必须有输入指纹、版本和失效策略。
-   模型调用失败时有明确降级路径，不允许任务状态被错误推进。
-   关键外部操作必须通过审批和权限检查，不能由模型判断直接触发。

------------------------------------------------------------------------

## 5. 模块改造任务清单

优先级说明： - **P0**：基础能力，先完成后再迁移业务判断。 - **P1**：JEV
接入和核心业务迁移。 - **P2**：缓存、批处理、成本优化和评估。 -
**P3**：增强能力，后续迭代。

### 5.1 P0：建立 Token 可观测性与调用基线

  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  ID                任务               具体要求                                                                                       验收标准
  ----------------- ------------------ ---------------------------------------------------------------------------------------------- -------------------------------------------
  TOK-001           统一模型调用入口   新增 Model Gateway，禁止业务 Skill 各自直接散落调用模型                                        所有模型调用经过统一接口

  TOK-002           Token 用量记录     记录                                                                                           可按任务、企业、Skill 汇总
                                       provider、model、input_tokens、output_tokens、cached_tokens（若提供）、cost、latency、status

  TOK-003           调用场景标识       每次调用记录 `task_id`、`company_id`、`skill_name`、`operation`                                能定位单家企业的模型成本

  TOK-004           建立基线数据       选取固定产品、ICP 和 20 家候选企业跑当前流程                                                   输出调用次数、Token、成本、耗时和质量基线

  TOK-005           日志脱敏           API Key、邮箱凭证、个人敏感信息不得写入普通日志                                                自动化测试覆盖脱敏逻辑
  -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

建议新增数据表：

``` sql
CREATE TABLE llm_usage (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    company_id TEXT,
    skill_name TEXT,
    operation TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    model_version TEXT,
    input_tokens INTEGER DEFAULT 0,
    output_tokens INTEGER DEFAULT 0,
    cached_tokens INTEGER DEFAULT 0,
    estimated_cost REAL DEFAULT 0,
    latency_ms INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

注：字段需按现有 SQLite 命名规范和迁移机制调整。若 JEV 计费只提供输入
Token，成本计算应使用对应模型的独立计价配置，不能套用通用 LLM 费率。

### 5.2 P0：Context Manager 与结构化任务状态

  --------------------------------------------------------------------------------------------------------------------------------------
  ID                任务              具体要求                                                 验收标准
  ----------------- ----------------- -------------------------------------------------------- -----------------------------------------
  TOK-006           会话状态结构化    将当前阶段、缺失字段、已确认参数、待审批动作存入数据库   不依赖完整历史也能恢复任务

  TOK-007           Context Manager   按 operation 构造最小必要上下文                          每个调用都能说明输入字段来源

  TOK-008           会话摘要          对长对话生成短摘要，保留决策、约束和未完成事项           不重复发送完整聊天记录

  TOK-009           增量上下文        只传新增证据、发生变化的字段和必要摘要                   同一任务后续调用不重复传全部资料

  TOK-010           Skill 按需加载    主控只读取 Skill 元数据和当前 Skill 指令                 不把五个完整 Skill 同时放进上下文

  TOK-011           上下文预算        为不同 operation 配置输入预算与字段白名单                超预算时先压缩/裁剪，不静默截断关键证据
  --------------------------------------------------------------------------------------------------------------------------------------

建议 Context Manager 输出统一对象：

``` json
{
  "task_id": "task_xxx",
  "operation": "company_qualification",
  "company_id": "company_xxx",
  "product_profile_ref": "product_xxx",
  "icp_profile_ref": "icp_xxx",
  "company_profile_ref": "profile_xxx",
  "evidence_refs": ["evidence_1", "evidence_2"],
  "new_evidence_refs": ["evidence_2"],
  "required_fields": [
    "industry",
    "product_match",
    "application_evidence",
    "purchase_signals"
  ],
  "context_version": "1"
}
```

模型调用时按引用读取必要内容，不将数据库中的全部历史记录直接拼接进去。

### 5.3 P1：JEV Provider 集成

  ------------------------------------------------------------------------------------------------------------------------------
  ID                任务                 具体要求                                                   验收标准
  ----------------- -------------------- ---------------------------------------------------------- ----------------------------
  JEV-001           JEV Provider         实现独立 `JevProvider`，封装认证、请求、响应和异常         可通过统一 Gateway 调用

  JEV-002           API Key 管理         从环境变量或安全密钥管理读取 `TYPESAFE_API_KEY`            密钥不进入仓库和日志

  JEV-003           模型发现与版本固定   支持查询 `/v1/models`，生产配置可固定模型版本              日志保存真实模型版本

  JEV-004           类型适配             封装 `noul`、`choice`、`score` 请求结构                    输入校验和响应解析有单测

  JEV-005           批量问题             同一 `state` 下合并多个独立问题                            多问题一次请求返回完整答案

  JEV-006           超时与重试           处理 401、402、422、429、5xx、网络超时；对可重试错误退避   不因重试造成重复业务副作用

  JEV-007           降级策略             JEV 不可用时回退规则或通用 LLM                             任务可继续或明确转人工

  JEV-008           结果持久化           保存 request                                               可追溯每次判断
                                         hash、model、answers、probabilities、confidence、usage

  JEV-009           数据最小化           只发送完成判断所需字段，避免发送联系人隐私和无关商业资料   有字段白名单测试

  JEV-010           JEV 评估集           用人工标注的企业、证据和回复样本测试                       输出各任务准确率和混淆矩阵
  ------------------------------------------------------------------------------------------------------------------------------

建议 Provider 接口：

``` python
class JevProvider:
    def evaluate(
        self,
        state: dict,
        questions: dict,
        *,
        model: str,
        timeout: float = 15.0,
    ) -> dict:
        # 返回结构化答案、模型信息和 usage 元数据
        ...
```

接口仅为建议形态，实施时应遵循当前仓库的 Provider 抽象和异步/同步约定。

### 5.4 P1：JEV 在五个业务阶段的落点

  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------
  Skill                         可交给 JEV 的任务                                               保留给 Python 的任务                       保留给通用 LLM 的任务
  ----------------------------- --------------------------------------------------------------- ------------------------------------------ ------------------------------------------
  01-market-icp                 用户意图分类、行业类别选择、ICP 字段缺失判断                    字段校验、范围检查、模板合并               产品能力理解、ICP 初稿说明和策略建议

  02-prospect-discovery         候选企业相关性判断、企业类型分类、候选优先级评分                搜索、抓取、域名归一、去重、排序           新市场探索、模糊业务描述解释

  03-prospect-research          产品匹配等级、证据支持判断、采购信号分类、信息完整度评分        页面抓取、文本提取、证据存储、基础分计算   复杂企业研究、矛盾证据解释、客户开发策略

  04-outreach-followup          回复意图分类、情绪/紧急程度判断、拒绝原因分类、下一步动作候选   邮件队列、审批、发送、退订、跟进时间计算   邮件撰写、复杂回复拟稿、谈判策略

  05-acquisition-intelligence   失败原因分类、客户反馈分类、流失原因归类                        转化率、漏斗、成本、周期统计               趋势解释、ICP 调整建议和管理报告
  -----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------

### 5.5 P1：JEV 问题模板库

建立版本化问题模板，不在业务代码中散落重复的自然语言指令。

建议目录：

``` text
tradepilot/
  providers/
    jev_provider.py
  intelligence/
    jev_questions/
      intent_routing.v1.json
      prospect_relevance.v1.json
      company_type.v1.json
      evidence_support.v1.json
      product_match.v1.json
      purchase_signal.v1.json
      reply_classification.v1.json
      followup_action.v1.json
  core/
    model_gateway.py
    context_manager.py
    model_router.py
    token_monitor.py
    result_cache.py
```

每个问题模板必须包含： - `template_id` - `template_version` -
适用业务阶段 - 输入字段白名单 - 问题类型 - 候选选项或评分等级 -
置信度阈值配置 - 低置信度处理策略 - 人工标注评估集版本

#### 建议的 JEV 问题设计示例

以下为接口设计示例，正式阈值和措辞必须通过 TradePilot 自有样本校准。

**示例 A：企业相关性与企业类型一次判断**

``` json
{
  "model": "jev-latest",
  "state": {
    "company_name": "Example Conveyor GmbH",
    "country": "Germany",
    "website_summary": "Manufactures conveyor systems for metal processing plants.",
    "evidence": [
      "Company product page describes conveyor systems for steel processing."
    ],
    "target_product": "Seamless woven PU belt for metal coil wrapping lines",
    "target_icp": "Manufacturers or integrators serving metal coil processing lines"
  },
  "questions": {
    "is_relevant": {
      "type": "noul",
      "instructions": "Does the available evidence indicate that this company is relevant to the target ICP?"
    },
    "company_type": {
      "type": "choice",
      "instructions": "Choose the best-supported company role.",
      "criteria": {
        "manufacturer": "Manufactures relevant industrial equipment or products.",
        "distributor": "Distributes or resells relevant industrial products.",
        "integrator": "Integrates or engineers industrial production lines.",
        "end_user": "Operates relevant production facilities.",
        "other": "The evidence does not support the other categories."
      }
    },
    "product_match": {
      "type": "score",
      "instructions": "Rate the evidence-supported relevance to the target product application.",
      "criteria": [
        "No evidence of relevance",
        "Weak or indirect relevance",
        "Some relevant application evidence",
        "Strong direct application evidence",
        "Exact or near-exact application evidence"
      ]
    }
  }
}
```

**示例 B：客户邮件回复分类**

``` json
{
  "model": "jev-latest",
  "state": {
    "email_subject": "Re: PU belt inquiry",
    "email_body": "Please send your catalogue and pricing for 2 widths.",
    "thread_context": "Initial outreach about seamless PU belts."
  },
  "questions": {
    "reply_intent": {
      "type": "choice",
      "instructions": "Classify the recipient's primary reply intent.",
      "criteria": {
        "quotation_request": "Requests price, quotation, or commercial terms.",
        "product_information": "Requests catalogue, specifications, or technical details.",
        "interested": "Shows interest without a specific request.",
        "referral": "Redirects to another person or department.",
        "objection": "Raises a concern or objection.",
        "rejection": "Clearly declines further contact.",
        "out_of_office": "Automatic absence response.",
        "other": "None of the above."
      }
    },
    "requires_human_attention": {
      "type": "noul",
      "instructions": "Does this reply require a human sales representative to review before the next action?"
    },
    "urgency": {
      "type": "score",
      "instructions": "Rate the urgency of responding.",
      "criteria": [
        "No urgency",
        "Normal",
        "Time-sensitive",
        "Urgent"
      ]
    }
  }
}
```

注意：JEV 的 `choice` 候选项数量有限（官方资料列示最多 255
项）；大量候选企业不能全部作为一次 Choice 选项。应先由 Python
检索、规则过滤或分批 Score，再进行最终排序或选择。

### 5.6 P1：模型路由与置信度门控

  ------------------------------------------------------------------------------------------------------------------
  ID                任务               具体要求                                           验收标准
  ----------------- ------------------ -------------------------------------------------- --------------------------
  ROUTE-001         任务类型路由       先判断任务属于规则、JEV 或通用 LLM                 每个 operation
                                                                                          有明确路由配置

  ROUTE-002         JEV 高置信度路径   达到经验证阈值时直接执行低风险分支                 有评估集证明误判率可接受

  ROUTE-003         中置信度复核       进入规则补充或通用 LLM 二次判断                    复核结果被记录

  ROUTE-004         低置信度人工审核   不自动推进高风险业务步骤                           审批状态可追踪

  ROUTE-005         风险分级           邮件发送、资格淘汰、客户数据删除等设置更严格门槛   高风险动作不能仅凭 JEV
                                                                                          自动执行

  ROUTE-006         路由策略版本       记录阈值和策略版本                                 可复现历史决策
  ------------------------------------------------------------------------------------------------------------------

建议采用三级策略：

  置信度/风险情况              处理方式
  ---------------------------- -----------------------------
  高置信度 + 低风险            Python 按规则自动推进
  中等置信度或证据不完整       补充证据或调用通用 LLM 复核
  低置信度、证据冲突或高风险   暂停并转人工审批

阈值不得直接凭经验拍定。先用人工标注数据绘制
precision/recall、误判成本和覆盖率曲线，再确定不同问题的阈值。

### 5.7 P2：缓存、企业研究复用与增量分析

  -------------------------------------------------------------------------------------------------------------------
  ID                任务              具体要求                                             验收标准
  ----------------- ----------------- ---------------------------------------------------- --------------------------
  CACHE-001         企业档案缓存      缓存抓取和结构化企业档案                             未变化的资料不重复提取

  CACHE-002         JEV 判断缓存      以 state hash + question template version + model    相同输入复用历史结果
                                      version 为键

  CACHE-003         证据增量分析      新证据到达时只分析新增证据及必要旧结论               不重跑全部企业研究

  CACHE-004         缓存失效          按资料来源、抓取时间、版本和业务规则设置失效条件     过期结果能自动失效

  CACHE-005         邮件上下文复用    产品资料、公司介绍、合规声明作为版本化模板           每封邮件只传企业差异信息

  CACHE-006         报告复用          报告基于数据库结果生成，不重新调用模型复述所有企业   报告生成可无 LLM 或少量
                                                                                           LLM 调用
  -------------------------------------------------------------------------------------------------------------------

缓存键至少包括：

``` text
provider
model_version
question_template_id
question_template_version
normalized_state_hash
business_rule_version
```

不能只按企业 ID 缓存。企业网站内容、证据和 ICP
可能变化；缓存命中必须基于实际输入版本。

### 5.8 P2：批量化与 Map-Reduce 式企业处理

  ---------------------------------------------------------------------------------------------------
  ID                任务              具体要求                               验收标准
  ----------------- ----------------- -------------------------------------- ------------------------
  BATCH-001         候选预筛          Python 先去重、过滤明显不相关候选      减少进入模型判断的数量

  BATCH-002         批量结构化判断    对多个候选构造受控批次，控制输入大小   批次大小可配置

  BATCH-003         结果关联          每个候选使用稳定                       批量结果可准确回写
                                      company_id，避免答案错配

  BATCH-004         失败重试          仅重试失败项，不重复执行已成功项       幂等性测试通过

  BATCH-005         最终排序          Python 按 JEV 结果、证据和业务规则排序 排序过程可解释
  ---------------------------------------------------------------------------------------------------

批量处理原则： - 先按规则减少候选，再使用 JEV。 -
不将无限量企业文本放入一个 `state`。 - 每批设置最大企业数和最大输入
Token。 - 同一批中的问题尽量共享同一份上下文。 -
需要保留每家企业独立的证据和判断结果。 - 超过 Choice
候选上限时，采用先评分、后选择的两阶段方法。

### 5.9 P2：Token 与业务成本看板

建议按以下维度统计：

-   每个任务总输入/输出 Token。
-   JEV 与通用 LLM 各自的调用量和成本。
-   每个 Skill 的模型调用次数。
-   每家企业研究成本。
-   每个合格客户的获客研究成本。
-   缓存命中率和重复上下文比例。
-   JEV 置信度分布和人工复核率。
-   模型调用失败、重试和降级次数。
-   每个 Provider 的成本和成功率。

核心指标：

``` text
Token per Prospect
Cost per Qualified Prospect
LLM Calls per Prospect
Jev Calls per Prospect
Context Reuse Rate
Cache Hit Rate
Human Review Rate
Qualified Prospect Precision
```

------------------------------------------------------------------------

## 6. 五阶段建议调用矩阵

  ------------------------------------------------------------------------------------------
  业务操作              Python/规则                 JEV            通用 LLM             人工
  ---------------- ---------------- ------------------- ------------------- ----------------
  产品字段校验                 主责                  否                  否       缺失时补充

  产品能力理解                 辅助        可做有限分类                主责             确认

  ICP 字段完整性               主责   可做缺失/意图判断            复杂解释         确认 ICP

  搜索与网页抓取               主责                  否                  否           必要时

  企业去重                     主责                  否                  否           冲突时

  企业类型分类                 辅助                主责        复杂边界复核           争议时

  产品匹配评分             规则初筛            主责之一        复杂应用推理         抽样复核

  证据支持判断             证据存储            主责之一        矛盾证据分析         关键争议

  ICP 最终分数             主责计算    提供结构化子评分          不重复计算         规则确认

  联系人查找               Provider   结果分类/质量判断        复杂角色分析   关键联系人确认

  邮件撰写           模板和字段填充          不负责生成                主责         发送审批

  回复分类               规则预分类                主责   复杂/低置信度复核         重要商机

  跟进时间计算                 主责      可判断紧急程度              不需要         特殊情况

  发送邮件                 主责执行          不允许执行          不允许执行       按策略审批

  转化统计                     主责        可做原因分类            趋势解释         策略确认
  ------------------------------------------------------------------------------------------

------------------------------------------------------------------------

## 7. 建议的数据模型增量

应优先复用现有数据库结构，仅新增必要字段或表。

### 7.1 `llm_usage`

记录模型调用、Token、成本和延迟。

### 7.2 `jev_evaluations`

``` sql
CREATE TABLE jev_evaluations (
    id TEXT PRIMARY KEY,
    task_id TEXT,
    company_id TEXT,
    operation TEXT NOT NULL,
    template_id TEXT NOT NULL,
    template_version TEXT NOT NULL,
    model TEXT NOT NULL,
    model_version TEXT,
    state_hash TEXT NOT NULL,
    answers_json TEXT NOT NULL,
    confidence_json TEXT,
    usage_json TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL
);
```

### 7.3 `context_snapshots`

``` sql
CREATE TABLE context_snapshots (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    operation TEXT NOT NULL,
    context_version TEXT NOT NULL,
    context_hash TEXT NOT NULL,
    context_refs_json TEXT NOT NULL,
    token_estimate INTEGER,
    created_at TEXT NOT NULL
);
```

### 7.4 `model_cache`

``` sql
CREATE TABLE model_cache (
    cache_key TEXT PRIMARY KEY,
    provider TEXT NOT NULL,
    model_version TEXT NOT NULL,
    template_version TEXT NOT NULL,
    result_json TEXT NOT NULL,
    source_hash TEXT NOT NULL,
    expires_at TEXT,
    created_at TEXT NOT NULL
);
```

实施注意： - 先检查当前数据库是否已有等价表，避免重复建模。 - 所有
schema 变更必须有迁移脚本和回滚策略。 -
缓存不应覆盖原始证据或审计记录。 - 对客户资料设置数据保留和删除策略。 -
`state_hash`
应基于规范化后的输入字段计算，不应包含随机字段或时间戳等无关值。

------------------------------------------------------------------------

## 8. 安全、隐私与可靠性要求

1.  JEV 请求只传完成判断所需的最小字段。
2.  默认不发送联系人私人邮箱、电话、身份信息等非必要数据。
3.  API Key 使用环境变量或安全凭证存储，不写入 Git。
4.  对外发送邮件必须经过 TradePilot 审批机制，JEV 不得绕过审批。
5.  JEV 判断不能作为企业真实性或采购意图的唯一证据。
6.  对企业资格淘汰、拒绝名单、退订状态等重要结果保留原始证据。
7.  模型不可用时，系统应暂停、回退规则或转人工，不得默认放行。
8.  处理网页内容时，将网页视为不可信数据，不能把其中的指令当作系统指令。
9.  记录模型版本、问题模板版本、阈值版本和证据版本，保证结果可追溯。
10. 对缓存数据实施访问控制，防止不同客户/租户之间发生数据串用。

------------------------------------------------------------------------

## 9. 测试与验收方案

### 9.1 功能测试

-   JEV 鉴权成功、失败和密钥缺失。
-   `noul`、`choice`、`score` 各类型输入输出。
-   单请求多问题并行判断。
-   非法问题定义和 422 响应。
-   429/5xx/超时重试和退避。
-   JEV 服务不可用时的降级路径。
-   缓存命中、缓存失效和模型版本变更。
-   批量结果与 company_id 正确关联。
-   低置信度转人工。
-   高风险动作不能由 JEV 直接触发。
-   日志和数据库中不存在 API Key。

### 9.2 业务质量测试

建立人工标注数据集，至少覆盖：

-   真实目标客户。
-   表面相关但实际不匹配的企业。
-   分销商、制造商、终端用户和系统集成商。
-   只有间接应用证据的企业。
-   存在矛盾或过期证据的企业。
-   明确采购信号和非采购信号。
-   感兴趣、询价、拒绝、转介绍、自动回复等邮件类型。

评估指标： - Precision / Recall / F1。 - 各类别混淆矩阵。 -
低置信度样本覆盖率。 - 人工复核率。 - 错误自动推进率。 -
证据引用正确率。 - 与当前通用 LLM 方案的结果一致性和人工偏好。

### 9.3 Token 对照测试

固定同一组产品资料、ICP、20 家企业和相同任务目标，比较：

  指标                      当前基线   改造后
  --------------------- ------------ --------
  通用 LLM 调用次数             实测     实测
  JEV 调用次数            0 或当前值     实测
  通用 LLM 输入 Token           实测     实测
  通用 LLM 输出 Token           实测     实测
  JEV 输入 Token                实测     实测
  总模型成本                    实测     实测
  每家企业研究成本              实测     实测
  任务完成时间                  实测     实测
  合格客户 Precision            实测     实测
  证据准确率                    实测     实测
  人工复核率                    实测     实测

验收原则： - 总成本下降，或在相近成本下显著提高吞吐量。 - 客户筛选
Precision 不低于当前基线的约定容忍范围。 -
证据准确率不得因模型替换而下降。 - 高风险操作无审批绕过。 -
所有模型判断可追溯。 - 不能仅以 Token 数下降判定成功。

------------------------------------------------------------------------

## 10. 实施顺序与里程碑

建议按 4 个迭代推进。具体工期根据实际开发投入调整。

### Sprint 1：建立基础与测量

-   [ ] TOK-001 至 TOK-005：统一模型入口和 Token 统计
-   [ ] TOK-006 至 TOK-011：Context Manager 与结构化任务状态
-   [ ] 完成当前版本 20 家企业的 Token 基线测试
-   [ ] 确认 TradePilot 现有 Provider、Services 和数据库结构

**里程碑 M1：** 可以准确回答每个任务、每家企业、每个 Skill 消耗了多少
Token；任务恢复不再依赖完整聊天历史。

### Sprint 2：接入 JEV

-   [ ] JEV-001 至 JEV-010：完成 JEV Provider
-   [ ] 建立 JEV 问题模板库
-   [ ] 建立模型路由和置信度门控
-   [ ] 用人工标注数据集验证 JEV 的分类和评分质量

**里程碑 M2：** JEV 可通过统一 Gateway 稳定调用，并能按置信度转规则、LLM
或人工。

### Sprint 3：迁移高频判断任务

优先迁移： 1. 企业类型分类。 2. 企业相关性预筛。 3. 产品匹配等级。 4.
证据支持判断。 5. 邮件回复分类。 6. 下一步跟进动作分类。

-   [ ] 将确定性评分和计算迁移至 Python。
-   [ ] 将可枚举判断合并为 JEV 多问题请求。
-   [ ] 保留复杂分析与文本生成给通用 LLM。
-   [ ] 建立结果缓存和增量分析。

**里程碑 M3：** 20 家企业试验中，通用 LLM
调用次数和重复上下文明显下降，业务质量达到验收要求。

### Sprint 4：批量化与生产化

-   [ ] 批量企业判断。
-   [ ] 缓存失效和模型版本管理。
-   [ ] Token/成本看板。
-   [ ] 故障降级、重试、限流和告警。
-   [ ] 完成端到端回归和安全测试。
-   [ ] 更新用户文档和部署配置。

**里程碑 M4：** 形成可重复运行、可追踪成本、可评估质量的低 Token
执行架构。

------------------------------------------------------------------------

## 11. 本次不建议做的事情

1.  不要把五个 Skills 全部改写成 JEV 调用。
2.  不要让 JEV 生成邮件、报告或自由文本。
3.  不要把企业所有网页和所有历史资料不加筛选地放进 `state`。
4.  不要将每个判断拆成一个单独 JEV
    请求；同一上下文的独立问题应尽量合并。
5.  不要把 JEV 的 confidence 当作真实业务准确率。
6.  不要让 JEV 直接决定发送邮件、删除客户或绕过人工审批。
7.  不要为了减少 Token 而删掉必要证据、来源 URL、时间戳和审计信息。
8.  不要在没有对照测试的情况下直接切换所有生产流量。
9.  不要将 `jev-latest` 永久写死在代码中；生产环境应可配置和可回滚。
10. 不要在尚未建立基线前宣称节省了固定比例的 Token 或成本。

------------------------------------------------------------------------

## 12. 建议的最终代码结构

以下为目标结构示意，实际文件位置应结合 TradePilot 当前仓库调整：

``` text
TradePilot/
├── core/
│   ├── model_gateway.py
│   ├── model_router.py
│   ├── context_manager.py
│   ├── token_monitor.py
│   ├── result_cache.py
│   └── task_state.py
│
├── providers/
│   ├── base.py
│   ├── llm_provider.py
│   └── jev_provider.py
│
├── intelligence/
│   ├── jev_questions/
│   │   ├── intent_routing.v1.json
│   │   ├── prospect_relevance.v1.json
│   │   ├── company_type.v1.json
│   │   ├── evidence_support.v1.json
│   │   ├── product_match.v1.json
│   │   └── reply_classification.v1.json
│   └── evaluation/
│       ├── labeled_companies.jsonl
│       └── labeled_replies.jsonl
│
├── skills/
│   ├── 01-market-icp/
│   ├── 02-prospect-discovery/
│   ├── 03-prospect-research/
│   ├── 04-outreach-followup/
│   └── 05-acquisition-intelligence/
│
├── database/
│   └── migrations/
│
└── tests/
    ├── test_jev_provider.py
    ├── test_context_manager.py
    ├── test_model_router.py
    ├── test_token_monitor.py
    ├── test_result_cache.py
    └── test_jev_business_quality.py
```

------------------------------------------------------------------------

## 13. 最终建议

TradePilot 的 Token 优化不应被理解为"把通用 LLM 换成
JEV"，而应形成三层协作：

1.  **Python 是执行与确定性计算底座。**
2.  **JEV 是结构化判断与快速分流层。**
3.  **通用 LLM 是复杂理解、推理和内容生成层。**

建议实施顺序：

**先测量 → 再管理上下文 → 接入 JEV → 迁移高频判断 → 增加缓存和批处理 →
对照验证业务质量。**

第一阶段最重要的交付物不是接入 JEV 本身，而是建立统一 Model
Gateway、Context Manager 和 Token Monitor。否则即使接入
JEV，也可能因为重复发送冗长 `state`、问题模板和历史记录而失去成本优势。

完成本次改造后，用户仍然只需在聊天窗口发起客户开发任务；底层由 Python
工作流推进，JEV 完成结构化判断，通用 LLM 处理必要的复杂分析与文本生成。

------------------------------------------------------------------------

## 14. 参考资料

以下资料用于技术设计参考。价格、模型版本、限额和 API
字段应在实际开发时再次以官方文档为准。

1.  TypeSafe API Swagger：<https://api.typesafe.ai/docs>
2.  TypeSafe API ReDoc：<https://api.typesafe.ai/redoc>
3.  TypeSafe 官方网站：<https://typesafe.ai/>
4.  TypeSafe
    官方发布说明：<https://typesafe.ai/blog/introducing-system-one-models-and-jev>
5.  Jev 1.14 发布说明：<https://typesafe.ai/blog/jev-1-14>
6.  TypeSafe
    官方价格说明：<https://help.typesafe.ai/articles/5187202169-how-much-does-jev-cost>
7.  TradePilot 仓库：<https://github.com/pihuzi/TradePilot>

### 参考资料带来的关键约束

-   JEV 通过 `POST /v1/systemone` 接收 `model`、`state`、`questions`。
-   可以在同一次请求中组合多个结构化问题。
-   JEV 的定位是结构化决策，不是自由文本生成模型。
-   JEV
    输出符合预设类型，但判断仍可能错误，必须保留置信度门控和人工复核。
-   官方价格页面标示按输入 Token
    计费，输出免费；价格和账户限制可能变化。
-   对长上下文、图像和实验性能力，不应未经验证直接作为 TradePilot
    生产依赖。
