# Research Validator v0.4.2

新研究使用 [结构化记录与独立复核](STRUCTURED.md)。下文保留历史 JSON 和 Markdown 契约及其退出码。

## v0.4.1 兼容入口

## Markdown 入口

直接传 UTF-8 原文。AGENTS.md 要求 Agent 在归档、汇报和发布前自动执行。普通文件保存不会启动后台任务。CI 检查提交到 research/submissions/目录名/ 的 record.md 或 record.json 二选一，加 profile.txt、evidence.json、review.json。切勿提交私人报告或账户资料。

```sh
python3 -m research.validation --input report.md --profile deep-research --evidence evidence.json --repair
python3 -m research.validation --input work/validation/run-XXX/record.md --profile deep-research --evidence evidence.json --review review.json
python3 -m research.validation.benchmark
D=tests/fixtures/validator041
python3 -m research.validation --test-mode --input "$D/alder.md" --profile quick-screen --review "$D/alder.review.json"
```

- 参考 [三种模拟输入](../../tests/fixtures/validator041)。真实报告必须提供独立的 Author 行。使用标题、Company、Ticker、Security、CIK、Currency、Unit、Research Date、Next Check（ISO 日期加指标）、估值日和明确财期。支持横表、纵表、标题下键值表。附录用 Appendix A 或 Attachment A，列 Document ID、Publication Date、Fiscal Year End 或 Period End、发行人身份、单位和原件摘录。修订用 Amends 指向旧 ID，只列更改的期间与字段。单期覆盖，多重冲突转人工。以研究日为可用性上限。明确模拟标识与 --test-mode 缺一不可，模拟输出默认进入 work/validation-tests，队列跳过。
- 真实来源须另交 evidence.json。例如 `{"documents":{"AR-1":{"locator":"attachment:annual.pdf","published_at":"2026-04-01","status":"verified","sha256":"..."}}}`。locator 也可为具体 HTTPS 页面。sha256 绑定 UTF-8 原文从来源起始行到下个来源前（或末尾），含换行。先查看 record.json 中的 line 和 sha256，独立核实原件及摘录后才能登记。程序不下载链接、不打开文中路径，指纹只能防止摘录变更，无法证明来源真实。查不到原件保持 UNKNOWN。真实深研或估值还需 evidence.valuation 中的 personal-valuation 原生模型。
- 结构化假设用 `### Thesis 1 — statement` 和逐行字段 Supporting Evidence、Contradicting Evidence、Key Metrics、Invalidation Conditions、Next Review Trigger、Confidence Basis。theses.json 提供十个监测字段，未验证时 last_verified_at 为 UNKNOWN，缺列表为空。没有定时监测或交易逻辑。
- original.md 与 record.md 保留原件和修复副本。record.json 含全文、表格、来源和单元格位置，line 从 1 开始，start/end 为行内从 0 开始的半开区间。无法解析的数据用 null 和 UNKNOWN 记录。自由叙述、图片、省略标签的公式及非标准模型需 Reviewer 回查，不能假设所有数字已抽取。
- 依次核对来源和历史算术。明确且可定位的数字只改副本，身份标签修复仅限模拟。年末 FCFF 等距折现，缺年不外推。桥接按 EV 加现金减债务，特殊资本结构另审。机器结论 machine_decision 与含独立复核的 decision 分开。语义判断见 [Skill](../../.cursor/skills/research-review/SKILL.md)。仅后者 PASS 放行对应环境。原生 JSON 保留 v0.4.0 摘要契约，Markdown 绑定版本、完整原文、类型、台账与运行模式。详见[问题与评价](ISSUES-041.md)。


在仓库根目录运行，Python 3.10+，只使用标准库。每次执行都在 `work/validation/run-*/` 生成新文件。命令不会改写输入、下载用户提供的网址、发送文章或触发交易。

## 先跑已复核的真实样例

```sh
D=research/validation/examples
python3 -m research.validation --input "$D/mu.json" --profile quick-screen \
  --evidence "$D/mu.evidence.json" --review "$D/mu.review.json" --repair
python3 -m research.validation.queue
python3 -m research.validation.replay
```

MU 样例只复核[跟踪笔记](../coverage/README.md)中的单季数据及外推边界。独立审查者打开 [8-K 原件](https://www.sec.gov/Archives/edgar/data/723125/000072312526000042/mu-20261217.htm)及[业绩附件](https://www.sec.gov/Archives/edgar/data/723125/000072312526000042/a2027q1ex991-pressrelease.htm)，检查了普通股、GAAP 稀释 EPS、指引和已实现数据。替换为 challenge.json 和 challenge.review.json 可重放故意写错的推断，预期退出 1。反例不属于原始笔记。

## 新研究如何验收

1. 作者保存结构化记录和独立证据台账。先运行上述第一条命令，换成自己的两个输入和 profile，去掉 --review。缺审查会被拦截。命令打印摘要、待办、digest 和 output 目录。可用 --out 指定父目录。
2. --repair 只改副本。可规范代码与币种、从同一 URL 或 accession 补齐已核实的来源元数据、按同一期间和口径恢复已知数值、重算明确指定的比率。缺值不填零。不得改假设、模型、风险偏好、历史原件或投资结论。无安全修改即停止，每次最多三轮。新外部证据和手工修订需另存版本，Agent 对同一问题累计也只试三轮。
3. 将受验的 record.json 和 evidence.json 交给另一上下文使用 [research-review](../../.cursor/skills/research-review/SKILL.md)。独立打开原件、查修订、核实文字与数字的对应关系。将 review.json 加入 --review 再跑。数据、假设、台账、类型或版本改变后旧摘要失效。不要只改摘要。修复后仍有实质问题时继续分类处理。
4. 最后由新 Python 进程重新读取输出副本，全量复验并比对。若不一致则阻断。report.json 含每轮 checks、repairs、unresolved、digest 和退出码，report.md 为逐项证据。original.json 是解析后的输入快照。独立进程复验的是同一套规则，独立判断来自另一位审查者。

| 结论 | 退出码 | 后续动作 |
|---|---:|---|
| PASS | 0 | 无阻断项。Minor 仍留痕，发布和交易另行授权 |
| BLOCKED | 1 | Critical 或 Major 失败、缺证据、缺复核、复验不一致。先看 FAIL 和 UNKNOWN 的区别 |
| HUMAN REVIEW | 2 | 技术问题已清，仍有 Judgment 需本人取舍。命令参数错误也会由 argparse 返回 2，须以成功解析的 JSON decision 为准 |

## 数据契约

用 [mu.json](examples/mu.json)、[mu.evidence.json](examples/mu.evidence.json)、[mu.review.json](examples/mu.review.json) 作为三个独立输入。字段名区分大小写。日期为 YYYY-MM-DD。回放按 as_of 判断当时可得性，retrieved_at 可晚于它。

| profile | 共用字段之外的必选内容 |
|---|---|
| quick-screen | 一条以上当前事实及下一验证点即可 |
| initial-research | hypotheses、risks、独立标记的 assumption 和 inference |
| deep-research | initial-research 加 changes、valuation |
| valuation | 原生 personal-valuation 记录或嵌入 valuation 的结构化记录 |
| earnings-update | earnings_period、comparison、changes，至少一条事实匹配该财报期末 |
| thesis-review | initial-research 加 previous_thesis、changes |

- 统一结构需要 author、as_of、identity、sources、claims、next_check。非必需章节可省略，留空或已提供的模型仍检查。文本型章节要具体。首次比较可在 changes 中说明无前版及原因。
- identity 含公司全称 company、ticker、字符串 cik、security、currency。无 CIK 时用 not-applicable 并写 cik_reason。与台账中的 identity 对齐。SEC 原件路径另核对 CIK 和 accession。
- sources 使用唯一 id、原始 url、published_at、period_end、basis，SEC 文件加 accession。比较列用不同 id 和真实期末，同一文件同一期间同一口径只登记一次。历史对照加 role=historical。当前资料默认最大天数为 quarter、ttm、ytd、instant 各 155，annual 460，price 7。这是资料时效预警，不替代交易日历或最新申报查询。
- 证据台账 filings 按 id 对应来源。增加 status、origin、locator、retrieved_at 和 metrics。已查证用 verified，访问失败用 unavailable。原件类别 SEC、IR、exchange、original 优先。修订另列 id，amends 或 supersedes 指向原 id 或 accession，附发布时间与核验状态。截止日前的替代或修订阻断旧口径，发布时间不明则未知。缺少外部申报索引时无法自动发现未登记的修订。
- claims 使用唯一 id、text、kind、source_ids。区分 fact、guidance、assumption、inference、opinion（另有 owner）、calculation。数字事实每条一个 metric、value、unit、scale、currency、period_end、basis。单位倍率支持 1、千、百万、亿、十亿，非金额币种用 N/A。对应 metrics 以 metric 为键，值含 value、unit、scale、currency。多来源逐项匹配。比率用 operator=ratio、operands=[分子事实ID,分母事实ID]、unit=ratio、value 及相关来源，同期间同量纲且分母非零。文本内未结构化的数字、跨币种折算、不同业务分部与衍生口径仍需人工或 AI 核对。
- hypotheses 是数组，每条写 text、evidence（fact ID 数组）、counterevidence、invalidation。证据关联可程序验证，证据力度由 reviewer 判断。
- 原生模型按 [personal-valuation](../../.cursor/skills/personal-valuation/SKILL.md) 复算。直接输入旧 record.json 可以看各项结果。原生 identity 需补入 cik、security 并提供独立 identity 台账才能完整通过，旧版留原处，不补造身份。嵌入模型沿用外层主体，核对同一估值日和股类，模型来源也需逐项复核。非标准反求仅对已有专用适配器可复算。没有可执行驱动时保留 UNKNOWN。不要为通过而扩大反求区间。

## 各模块与自动化

| 使用者 | 入口 |
|---|---|
| 00 | python3 -m research.validation.queue 查询同一输出目录按指纹汇总的最新结论、问题和建议。不同版本分行，历史失败不被清除 |
| 01 | 快筛先 quick-screen。进入候选研究后按深度升级 |
| 02 | 估值用 valuation，持仓假设复核用 thesis-review。真实账户和输出保留在仓库外 |
| 03 | 归档和发布前按实际类型复核。仅使用与验收内容一致的稿件，不自动发布 |
| 04 | python3 -m research.validation.replay 复放历史与标注样本。用 verify-investing 跑全部回归 |

GitHub Actions 在 PR 和 main 推送时运行回归、离线历史回放、MU 正例及全部 **公开** research/submissions/子目录。每个目录放 profile.txt（只写类型）、record.json、evidence.json、review.json。可先运行 `python3 -m research.validation.queue --check research/submissions`。CI 不自动改文件。缺任一必要文件、任何非 PASS 都会使提交包验收失败。验收报告和回放摘要保留 14 天。CI 成功只表示这组测试与提交包通过，历史记录中的已知失败不会被追认为合格。

程序不自动读取任意 Markdown、私人聊天或外部原件，不自动调用付费大模型。独立上下文由执行任务的 Agent 发起。身份、已查原件声明与审查文字不能通过摘要认证。请保留实际审查会话，不接受研究者自产的复核文件。公开包不要含账户、私人路径、鉴权链接或未授权内容。
