# 估值跟踪池 v0.4.3

只生成研究任务。生产实例只在一份本地仓库运行。其他工作树、测试和 CI 不共享状态。

```sh
python3 -m research.watchlist --sync
python3 -m research.watchlist --refresh --site work/daily-screen/outputs/index.html
python3 -m research.watchlist --status
python3 -m research.watchlist --history UBER
python3 -m research.watchlist --triggers
```

首次可加 `--archive /path/to/valuations` 指向额外只读历史根，后续记住路径。只导入可信的本机档案。多个 --site 在同一批结果上更新现成的捡垃圾页面。页面路径须已存在，打开后点“估值跟踪池”，也可用 #watchlist。选股、估值、每个市场的收盘日期分别显示。重建选股页后须重跑 --refresh。--sync 只索引，无行情和网站效果。--offline 只读缓存。--validation 指定真实 Validator 输出根，--state-dir 指定缓存、锁及原子状态文件目录，默认 work/watchlist。生产状态、缓存、网页、私人来源和决策正文均不提交。

## 来源和门槛

- 扫描 valuations/代码/日期/**/record.json 和结构化生产索引。验证 production PASS 清单、文件哈希、审查者及模型证据绑定。模型指纹去重。版本按日期、正式来源、子版本深度及路径排列，同日子目录采用可排序名称。保留原件和所有版本，切勿原地改写旧模型。路径 local/ 表示本机只读记录。只读目录离线会显式报错，不能当作删除。新研究使用独立研究编号，旧包保留。
- universe.csv、SEC 发行人快照、选股器发行人表和 ideas 记录提供研究信息。KIOXIA 和本机 285A 合并。MU、NVDA 等非统一模型只显示历史备注。排除撤回、已放弃、纯筛选及批量估值。研究线索不计入已研究。未找到字段标 UNKNOWN 或空值，页面用破折号。未确认身份、币种、报价或交易状态时禁用触发。
- 复用 research.validation.validator.model_checks 和个人估值检查。MODEL_ONLY 只证明旧模型通过计算与可用的来源规则，历史身份缺项单列，不能视为独立研究通过。关键计算失败、反向估值不可核验、新研究尚未通过、估值过期、未确认拆股、失效或非正情景均禁止按折价触发。保留失败版本，不以旧模型冒充最新。人工确认取原始记录，不能由 AI 代签。
- 默认有效期 120 自然日、反弹超过研究线 2% 且距上次通知至少 3 自然日才可再次通知。按研究线独立记忆。首次纳入、规则改变和价格下穿分开。跨多线按最优先的一档只建一单，保留全部命中线。折价为 1−P/Base，情景回报为 V/P−1，距离为下一条更低研究线除以 P 再减一。基准以下每 10 个百分点分档，30% 起重点排查。情景不附概率。价值变化取可比版本之间的变化，价差变化为 Δ基准−Δ股价，同以上版研究价为起点。回撤仅基于可得日收盘，图上估值点只落在实际估值日。
- 报价使用现有 prices.get 与按日拆股事件缓存，检查交易所、代码、币种、当地时间及收盘日期。市场日历覆盖时区、周末、元旦、日股跨年和部分提前收盘。没有完整全球休市与停牌数据库。假日缺当日收盘时保守停用，不延用旧收盘。休市期间完成的新估值可以对照上个有效收盘展示，等待估值后首个有效收盘再检查穿越。无报价达四个自然日提示一次。SEC 索引失败与无新增申报分开。

## 配置与复核

[默认配置](policy.json) 记录 UBER 的来源和五条用户研究线。可在正式模型附 research_triggers 数组或在 work/watchlist/overrides.json 按代码提供覆盖项。数组每行为价格、优先级、中文动作。设置 levels 时提供 source，空数组表示事件驱动。生物科技等非通用类别默认等待专属规则。身份与交易异常用 status 设 HALTED 或 DELISTED，重大变化用 invalidated 写明依据，公司行动未核实用 corporate_action_pending。经复核后保存新证券口径版本，不能直接改旧模型。

跨市场转换必须显式配置 conversion，给出 source、day、model 指纹、target 原代码、symbol 次级代码、exchange、market、currency、shares_per_old 和 fx。折算价格等于报价乘目标货币汇率，再除以每一报价单位对应的旧证券份数。例，一股港股对应八分之一 ADS，填 0.125。必须同日、同模型、有来源，不自动跨日套汇率。自动识别的拆股暂停旧版，未接入全市场 ADR 比率变动源。

刷新流程见 [valuation-watchlist](../../.cursor/skills/valuation-watchlist/SKILL.md)。命中后记录报价、模型、检查结果、反证清单、申报索引和可求解的旧模型单变量反推。P3 对应 L1，P2/P1 对应 L2，P0 对应 L3。研究任务按 [price-triggered-review](../../.cursor/skills/price-triggered-review/SKILL.md) 续办。只有 Agent 能核读公告、调整新情景、找反证和委派独立复核。无 Agent 时保留 RESEARCH_PENDING。技术问题不转给投资者。生产目录名与 research_id 均取 watch- 加任务 id。

```sh
python3 -m research.validation.inbox
python3 -m research.watchlist --resolve "$TASK_ID"
python3 -m research.watchlist --refresh --site work/daily-screen/outputs/index.html
```

--resolve 只消费匹配证券、时间、深度、原模型摘要及触发日收盘事实、证券类别、已知发行人编号及当前提交目录摘要的真实 Validator 包。审查输入位于验证目录同级的 inbox/watch-任务id/，保留 prior.json。通过的逻辑复核在详情页独立显示复核日、下一触发条件和指标，不改变模型验收标签。L3 必须有新旧两个模型及已验收新归档。00 从 work/validation/inbox.json 的 decisions 查阅待决策条目。work/watchlist/state.json 保留任务及通知记录，异常中断时复查 log。页面仅显示数量与状态。CLI 本身不发消息，不提供常驻调度。日常由 Codex 已有两条选股自动化串行消费同一把锁。未启动客户端、网络失败、无可用 Reviewer 或调度未触发均不能声称完成复核。

## 验收

```sh
python3 -m unittest discover -s tests -v
node --check outputs/watchpanel.js
node tests/watch-browser.cjs work/daily-screen/outputs/index.html work/verify-evidence/043
```

浏览器验收需要 Chrome、Node Playwright 和已有截图目录，运行 1440 与 390 像素下的筛选、排序、搜索、详情、图表及返回操作。测试价格只在内存注入。GitHub Actions 执行标准库回归、离线导入和页面脚本语法检查，真实行情和浏览器证据留在本机。
