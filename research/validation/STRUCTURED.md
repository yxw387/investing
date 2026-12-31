# Structured Research v0.4.2

## 研究者入口

新研究以版本化 record.json 为权威，原始证据另存。先阅读 [生产 Skill](../../.cursor/skills/structured-research/SKILL.md)。每个目录只放一份研究及其材料。真实研究放 work/inbox/编号/ 下，包含 record.json、evidence.json 和原件附件。此目录在 Git 之外。模拟任务使用独立目录和 --test-mode。不要将模拟结果当作投资研究。

```sh
python3 -m research.validation.inbox
python3 -m research.validation.inbox --watch
python3 -m research.validation.queue --decisions
```

首条运行一次，第二条每五秒检测变更，需保持进程运行。没有安装后台常驻服务。工作流索引 work/validation/inbox.json 只指向当前生效的版本。技术任务在 packages 下，00 读取 decisions。work/validation-tests/simulation.json 单独保留模拟结果。单文件可直接调用，下面仅为合成回归示例。

```sh
D=tests/fixtures/v042
python3 -m research.validation --test-mode --input "$D/swapped.json"
python3 -m research.validation --test-mode --input "$D/swapped.json" --review "$D/swapped.review.json"
python3 -m research.validation.quality
```

第一条返回 3，并写 review-task.json。第二条重放该样本已有独立复核，验证摘要后才可归档。新研究不得借用旧审查。单文件默认查找同名 .evidence.json 或同目录 evidence.json。结构化入口自动修复副本，上限三轮。单文件退出码为 0 PASS、1 BLOCKED、2 HUMAN REVIEW、3 REVIEW_PENDING。批量 inbox 只要有未通过项即返回 1，具体状态读索引。任务交给新上下文按 [review Skill](../../.cursor/skills/research-review/SKILL.md) 写回同目录 independent.json。重新扫描或等待 watch 自动续办。单文件重跑原命令并加 --review 指向返回文件。

## 字段契约

参见 [最小样例](../../tests/fixtures/v042/clean.json)、[独立台账](../../tests/fixtures/v042/clean.evidence.json)、[初研和决策样例](../../tests/fixtures/v042/flow/choice.json)。用 `python3 -m research.validation.contract` 导出编辑器用的 JSON Schema。执行契约是 record.contract 和 dependencies.evaluate。现有 Markdown、v0.4.0 JSON、个人估值原生输入仍用[旧入口](README.md)，不会被静默转成新记录。

- research_id、schema_version（0.4.2）、author、company、security_identity（company、ticker、cik、security、currency）、research_type、research_date、information_cutoff、validation_status（新建填 DRAFT）。日期用 ISO 日，身份与独立 evidence.identity 逐项相符。不得信任自报 PASS。
- sources 每项含 id、locator、period_end、published_at、amends。定位用具体 HTTPS 原件或 attachment:文件名，模拟原件用 simulated:文件名。附件在证据台账旁，禁止路径和符号链接。evidence.documents 以来源 ID 索引，保存同样元数据、status、facts，附件可另提供 sha256。status=verified 须由采集者核实原件。运行时对本地原件重新取摘要。新证据、修订或原件变化后须重审。HTTPS 内容变化必须由采集者刷新台账或保存快照，程序不请求文中链接。
- financial_facts 每项 id、metric、raw_value、currency、unit、period、location、source_id。原始金额单位 one、thousand、million、billion 或 per_share，股数用含 shares 的 metric。未确认时 raw_value=null。事实 ID 在修订中保持不变，按公报链、指标和期间替换。不同原件互相矛盾时不另猜一个值。
- calculated_metrics 每项 id、op、inputs、value。value 可为 null，由程序生成。add、sub、ratio 和 mul 为二元，乘法至少一项为标量，terminal_value 依次为下一期 FCFF、WACC、g。只支持已定义的同期间运算，禁止执行任意表达式。金额结果采用左侧金额单位，假设默认小数标量，金额假设须标 unit。多期增长和完整 DCF 用原估值器。引用使用双花括号包裹 ID，例如 {{gross_profit}}，不要在正文抄数。
- assumptions 每项 id、kind=investor_assumption、value、statement。程序不改经济输入。claims 每项 id、kind（fact、management_guidance、ai_inference 或 investor_assumption）、statement、refs。投资假设与指引不能作为原始财务事实。
- investment_theses 每条含 thesis_id、statement、supporting_evidence（来源或指标 ID 列表）、contradicting_evidence、key_metrics（ID 列表）、invalidation_conditions、next_review_trigger、confidence_basis。复核后补 last_verified_at 和 status。counter_evidence、invalidation_conditions、risks、catalysts、unresolved_questions 是顶层文本数组。monitoring_requirements 每条含 metric ID 和 next_review 日期。
- valuation_reference 无模型时为 null。深研和估值必须提供 evidence.valuation 原生模型及其 record.fingerprint(model) 摘要，复用 personal-valuation 检查并核对重叠字段。原六种 profile 约束保留，深研、财报更新和假设重审还需 changes，财报更新提供 earnings_period 与 comparison，假设重审提供 previous_thesis。
- human_decisions 只接收 category 为 growth、normalization、risk_tolerance、thesis_change、position、trade、method 的条目。必须有 question、why、options（至少两项）、supporting_evidence、contradicting_evidence、valuation_impact、urgency。审核 Judgment 附同格式 decision。需要补数据或修技术错误时不进入投资者队列。

## 权限与交付

纯 Python 负责检查、重算、取本地原件摘要、手工或自动检测文件变化、生成任务、验证复核覆盖、独立解释器复验和归档。仅 PASS 生成 archive 下的 research.md、executive.md、valuation.md、research.json、theses.json 与清单。旧运行按版本留存。产物由相同事实表和计算图生成，禁止手改。

Codex 研究 Agent 负责采集、结构化、根据原件修正语义和主动委派。Python 不会自行启动模型。应由不同上下文审查全部来源、声明和投资逻辑。身份声明与摘要可以拦住同名自审及过期文件，无法认证换名者的真实身份。程序不自动订阅外部服务。投资者仅裁决取舍。无复核时机器检查即使通过也不可归档。

## v0.4.2 验收证据

[独立预标注输入与真值](../../tests/fixtures/v042/labels.json) · [首轮 Markdown 快照](../../tests/fixtures/v042/first) · [01 委派试运行](../../tests/fixtures/v042/pilot) · [复跑程序](quality.py)

2026-12-31 在主分支 9eecacf 上开发。测试原件与答案由独立上下文编写。结构化案例是开发期预标注测试，不主张为冻结盲测。Reviewer 只看原件和受验记录，不看真值。复核文件保留真实独立上下文的结论，CI 只复验这些文件。归因表绑定具体 issue 摘要。新报告仍需独立复核。

|范围|自动命中|AI 新增|安全修复|重大问题错误放行|正确报告误阻断|程序 UNKNOWN|
|---|---|---|---|---|---|---|
|13 份结构化|29/31|1|27/27|0/9|0/2|4/693|
|3 份陌生 Markdown 首测|0/2|2|0/1|0/2|1/1|13/52|
|相同 Markdown 揭晓后回归|1/2|1|1/1|0/2|0/1|0/45|

只将变异目标对应的明确 FAIL 计入自动命中。UNKNOWN 以首轮适用的机器检查为分母，单个缺失字段会影响多个指标。结构化另外一项为债务未披露，程序已标 UNKNOWN，复核确认缺证据，不计入 AI 新增。重大错误放行按含 Critical 的报告计，修好具体目标后通过不算误放行。安全修复须有原始失败、目标编辑和复验通过。16 份没有生成投资者问题，另测一份利润率选择进入 HUMAN REVIEW。每份 CLI 复跑时间见 CI 产物 quality.json，不含独立 AI 等待，首次 Markdown 未计时。无可用实际费用数据，记 null。

真实回放在 work/history042 取六份仓库文件的只读副本，核对原件哈希。MU 仅验证本地样例的单季稀释 EPS 及其论断边界。NVDA 和 MRNA 的证券类别在原档中缺失，身份检查保留 BLOCKED。没有对三个公司的最新披露做联网复核。历史回放与合成样本不写入正式收件箱。

额外由隔离的 01 Agent 仅用指定模拟原件完成初筛并自行委派独立审查。首轮 REVIEW_PENDING，写回复核后自动生成五类产物。另有初研假设及决策路由、跨期拒绝、篡改、自审、输入改变后重算和幂等回归。未测试全市场自主采集、无限后台运行或对所有陌生格式的通用识别。
