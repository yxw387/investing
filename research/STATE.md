# 00｜Chief of Staff v0.6

[每日简报](CHIEF.md) 只读汇总本机队列、SEC 覆盖与新增交叉候选。未配置常驻调度。

# 04｜投资研究基础设施 v0.5

[投资假设监控](thesis/README.md) 已接入本机台账、SEC inbox、结构化验收和估值池。冻结 6ba2a03 的独立结构化留出 16 例，重大信号检出 7/7，追踪参数造成一次重复告警，已补回归。语义核读仍需 Agent。有限间隔检查已执行，未启用常驻提醒。个人证据与结论只存 work/。

# 04｜投资研究基础设施 v0.4.3

## 估值跟踪池与到价复核

[运行说明](watchlist/README.md) · [研究续办](../.cursor/skills/price-triggered-review/SKILL.md)。生产仓库 work/watchlist/state.json 保存事件，00 继续使用 v0.4.2 决策索引。2026-12-31 收盘回放，仓库 12 家 15 版，合并本机旧档后 14 家 18 版。UBER 台账更新至 12 月 31 日。旧模型通过不代表新研究已经通过。定时配置与浏览器截图属于本机运行证据，CI 不访问私人档案。

## 历史 v0.4.2

## 2026-12-31 · 结构化生产与自主验收

[新建研究入口](validation/STRUCTURED.md) · [01–03 生产 Skill](../.cursor/skills/structured-research/SKILL.md)。00 使用 work/validation/inbox.json 的 decisions。04 运行 python3 -m research.validation.quality。独立审查不可用时保留 REVIEW_PENDING。没有安装常驻监听或开通付费服务。

本地 162 项通过，既有 138 项未新增回归。结构化 27/27 安全修复，含重大缺陷样本 0/9 错误放行。陌生 Markdown 首轮 0/2，揭晓后回归 1/2。MU 仅通过档案切片，NVDA、MRNA 缺证券类别。对模拟单句委托已实测委派和归档，不能推断所有外部原件均可自动获取。

## 历史 v0.4.1

## 2026-12-30 · Markdown 验收

01–03 直接传报告给 [Validator](validation/README.md)，00 读取报告和 theses.json，04 维护 [问题登记](validation/ISSUES-041.md) 和独立样本。模拟材料与正式研究隔离。修复不替代独立审查。旧版 JSON 审查契约保留。[PR #11](https://github.com/yxw387/investing/pull/11) 的程序冻结于 4f3c5b3，138 项本地测试通过。开发变异命中 42/42。三轮不同冻结点独立留出分别命中 3/7、2/11 和 3/6。非标准标签、正文推断与自动修复覆盖有限，禁止以单独程序结论放行。

## 历史 v0.4.0

## 2026-12-30 · [Research Validator](validation/README.md)

基线 ca3710d，[PR #10](https://github.com/yxw387/investing/pull/10)。六类研究、个人估值复算、独立 review、限次修复和独立进程复验已接入。00 用 python3 -m research.validation.queue 查本机待办。01–03 按 AGENTS.md 触发，04 维护规则和标注样本。公开提交包交由 [GitHub Actions](https://github.com/yxw387/investing/actions/workflows/research-validation.yml) 检查。[首轮远端验收](https://github.com/yxw387/investing/actions/runs/52690204351) 已完成，含产物上传。

- 14 份估值只读复放。估值子项 9 份通过，BIDU、VIPS、TSLA、TWST 在原参数边界内反求失败，后两份自定义反求代回成功仍保留失败。BABA 缺可执行的反求驱动。YMM 现金、债务、股本三项只引用 IR 首页。旧模型缺独立复核与完整身份对照，完整验收均未放行。
- NVDA 12 月 8 日 FCFF 重算为 44.87 / 144.96 / 419.78，与对应版本记录一致。MU 抽取单季 GAAP 稀释 EPS 及其外推边界，独立检查 SEC 原件和反例。21 个标注断言含 17 错、3 对、1 个不可获取，逐项命中。样本不代表总体错误率。
- 下一优先级为补全历史原件定位、核对未覆盖的修订和身份，逐个复核实际使用的模型。方法和投资假设不自动改。缺原件或独立上下文时必须阻断。以下为上版运行基线，保留当日状态。

## v0.3.1 · 每日交叉筛选

2026-12-29 核验。代码基线 92058c1。运行事实以本机状态命令和平台记录为准。公开仓库只保存程序、研究记录和验收摘要。

## 接手入口

| 模块 | 权威输入和责任 | 使用方式 |
|---|---|---|
| 00 | [公司台账](universe/README.md)、待复核队列、daily.sqlite 的 runs | 每天先查 --status 看最后成功、最新失败和近七天次数，再看 --history。失败时 --report 仍指向旧版 |
| 01 | outputs/refresh.py 生成美股快照，research.daily 维护交叉候选 | --report 读 results 中的 both，--history 对照 entered、exited、review。按 [分流规范](ideas/README.md) 另存人工判断，不自动改淘汰记录 |
| 02 | [估值存档](../valuations/README.md)、[组合接口](portfolio/README.md) | 用 symbol、币种和日期对齐，核验 CUSIP 和股类。私人账户只写仓库外数据库 |
| 03 | [公开研究](coverage/README.md)、[复核记录](reviews/2026-12-29.md)、--report 中的 filings | 引用原件、披露日期和模型版本。原始持仓、行情和私人稿件不随代码分发 |

## 运行

从仓库根目录用 Python 3.10+、curl、macOS 或 Linux。WHALE_DATA 指向有权使用的 Whale’s Tail 的 dist/data 目录。首次完整刷新需将真实项目联系信息放入环境变量 SEC_USER_AGENT。没有该变量时，先用已核验的本地 work 目录作为种子，执行 python3 outputs/refresh.py --quotes-only --cache-dir 路径，随后可直接运行每日命令。

```sh
python3 -m research.daily
python3 -m research.daily --status
python3 -m research.daily --report
python3 -m research.daily --history
```

- 默认先更新美股，已有最新合格快照可加 --reuse-screen。--cache-dir 仅重算指定缓存。无 SEC 联系信息时走 quotes-only 和本地 13F，补行情、质量指标和缺失的 DCF 表，复用历史报表、事件和资本成本。seed_price_date 是种子报价日。价格种子及支持文件限 14 天，不能据此推断公告日期。日期容差不能替代交易所日历。
- 有 SEC 配置时从 roster 的 CIK 检查最近两季 submissions。单独执行 python3 research/refresh13f.py "$WHALE_DATA" 可验收持仓。季度末后 45 天切换。只接受原报或完整重述，新增式修订、总额不符等隔离。网络中断保留旧报告。旧种子已有核验标志的同一申报可复用。不会写回网站。
- 交叉条件沿用 [0.3](README.md)。补充 [State Street SPY](https://www.ssga.com/us/en/intermediary/etfs/library-content/products/fund-data/etfs/us/holdings-daily-us-en-spy.xlsx) 精确标识，仅接受不晚于行情日且相距不超过 10 天的映射。冲突隔离。机构集合或证券身份变化影响进出时进 review。不推断买入成本，不用作历史回测。
- work/daily-screen/outputs 存研究台和 refresh.json。work/research/daily 存私有映射、压缩行情和 SQLite。runs 逐次记录 UTC 时间，snapshots 在事务内存放报告和差异。原样重跑只记运行。并发加锁，行情失败退避重试，外部下载有限重试。美股不足 470、可比机构不足 30、匹配低于 60% 或美股数或匹配数较前版下降超过 5% 时拒绝发布交叉结果。阈值为运行保护，变更股票池需先核实。
- 调度独立于代码。墨尔本 09:15 公告监测已配置，未见首跑记录。原三市场扫描在另一工作目录，周二至周六 09:00。每日 10:45 本机交叉验收任务已回读为 ACTIVE，按异常和变化汇报，首次定时执行和通知送达待验。电脑离线时不保证运行。没有开通付费服务或云端私有存储。

## 验收与已知问题

- v0.1 部分可证实。存档和检查器可用，未找到统一历史研究库。七份 record.json 中五份通过，BIDU、VIPS 的反向目标无法在原边界内求解，与存档一致。保持原模型。
- v0.2 [#5](https://github.com/yxw387/investing/pull/5) 和 [#8](https://github.com/yxw387/investing/pull/8) 已合并。CIK、去重、基线和复核状态有测试。云端公告任务与本地 inbox.sqlite 独立。未配置本机实时 SEC 抓取。
- v0.3 [#7](https://github.com/yxw387/investing/pull/7) 已合并。Whale’s Tail v42 部署成功，本地源提交 89a50f9 一致。登录页可达，未验证登录后的机构、共同持仓、回撤及公司页。真实申报原件离线重放两季通过，未验证联网修订。
- v0.3.1 使用 12 月 28 日收盘、12 月 24 日标识及 2026 Q3 持仓。46 家中 44 家可比，Oaktree 季度错位，Robotti 缺核验。512 只中匹配 368 → 506，补回 1,236 条持仓，仍有 23,471 条未映射。SYY 隔离。13 只美股自选均覆盖。UNH 缺 DCF 输入，ABNB 和 ROIV 有三条历史 ROIC 警告。
- [研究台路径](../.cursor/skills/verify-investing/features/dashboard-browse.md) 已在 12 月 28 日快照上点选美股，旧版 904 → 509。发现旧银行缓存沿用市净率。增加收盘价与每股净资产校验后，旧三市场快照报 100 条错误，在隔离目录按原日期重建后 904 条零错误。新美股日报 512 条零错误。手机端未验。
- 运行 python3 .cursor/skills/verify-investing/control-investing test。84 项通过。本机证据 work/verify-evidence/infra031/，含估值检查、实采日志、重放和三市场隔离重建。已复用 verify-investing、personal-valuation、portfolio-review 和 value-cashflow-assets 的入口。未找到 verified-workflow 和其余拟议专用技能，先沿用已有检查和测试。

## 下一步

1. 补 SEC 联系配置，验证两季在线原件、异常送达与首轮定时执行。先核对退出是否由漏报或股类变化造成。
2. 合并三市场扫描和美股任务的共用缓存前先对齐自选、版本与交易日。补企业行动及映射变化记录。
3. 确认私有计算环境和数据使用权限后迁移调度。按周分开统计手工和定时运行、延迟、失败恢复率、成本和人工时间。无记录的指标保留未知。
