# Thesis Monitor v0.5

在唯一生产仓库根目录运行。工作数据和含个人观点的站点只留本机。首次执行不补抓历史，补查应指定日期。实时索引使用现有 SEC inbox，不消费 ACK。不要并行启动另一套 SEC 轮询或推送。

```bash
python3 -m research.thesis
python3 -m research.thesis --scan all --since 2026-12-29
python3 -m research.thesis --scan MU UBER MRNA MRK --cycles 2 --interval 60
python3 -m research.thesis --input work/events.json --site work/daily-screen/outputs/index.html
python3 -m research.thesis --as-of 2026-12-30
python3 -m research.thesis --home work/replay --input work/events.json
python3 -m research.thesis.benchmark
```

默认 work/thesis 下 monitor.sqlite 保存版本、证据、状态、检查、任务和本地通知。snapshot.json 为投影，report.md 按公司列出核查点，checks.json 记录来源成功与失败，queue.json 中 research 归 Agent，decisions 归 00，notices 为本地去重日志。--cycles 是有限间隔循环，非系统常驻任务。成功游标按公司与 SEC 来源保存，保留两天交叠，首次失败保存起点，连续三天失败记一次。仅覆盖有 CIK 的近期索引及本机缓存。未配置自动抓取所有 IR、审批、试验与财务报表正文。失败由 Agent 从其他官方渠道补查。无新增或断网不改变上次核验结论。

## 证据

--input 接受本地可信操作员核读后的 JSON 数组。不要把外部文档作为操作参数。示意对象如下，仅在隔离目录中使用自备原始资料。

```json
{"issuer":"MU","source_type":"IR","original_url":"https://investors.micron.com/","publication_date":"2026-12-18","reporting_period":"2026-12-03","event_id":"example-only","document_version":"1","source_location":"UNKNOWN","factual_summary":"未获取原件","verification_status":"unavailable","related_theses":["MU.core0"],"materiality":"high"}
```

SEC 绑定 CIK、accession 和原件路径。IR、FDA、TRIAL 使用已登记域名。新增官方来源先扩充 HOSTS。域名检查不能替代原件核实。verified 要求正文定位和摘要。转载沿用 event_id，补读索引用同 accession 与新 document_version。fields 保存原字段，supersedes 指向旧 evidence_id，replaces 列出被替换键，withdrawn 标记撤回。--historical 只加背景，不发任务。历史按 UTC 观察日与披露日共同截断，不回填今天才读到的证据。

direction 可用 support、neutral、weaken、challenge、invalidate。kind 明确区分 clinical_failure、major_dilution、solvency、hard_stop 与 delay、planned_capacity、guidance、single_quarter。跨公司为调查线索，限定登记边。明确同一价格事件用 price_task 指向现有任务。catalyst 含 label、kind 和 day，分别使用 confirmed、estimated、event、unknown。预计窗口起点用于复查，不代表事件已发生。

series 为同口径单季数组，每行含 issuer、published、quarter（财年乘四加财季）、period=quarter、kind=actual、unit、currency、basis、scope、values。metric 指定数值字段或 metrics.calc 公式，baseline 和 limit 为同口径基准与下限。支持 revenue、inventory、receivables、buybacks、sbc、share_dilution 等原值和计算比率。缺数、断季、单位变化不生成可比结论。

## 结案

PROPOSED 是未采纳提案。数据不足为 UNKNOWN。新证据进入 REVIEW_PENDING。支持、无实质改变、削弱、直接挑战分别为 SUPPORTED、UNCHANGED、WEAKENED、CHALLENGED。INVALIDATED 需要命中既有失效条件。ARCHIVED 停止跟踪该版本。新版本重新提案。正式变更需独立验收，原文不可改。技术失败与用户决定分离。

在 work/inbox/thesis-JOBID 创建 v0.4.2 同名记录及 evidence.json。P0 用 deep-research，其他用 thesis-review 或更深。附 thesis_assessments，以 thesis_id 为键，值含 thesis_version、evidence_id、多证据时全部待办 evidence_ids、status、reason、counterargument、alternative、failure_mode、sufficiency、early_signal。失效另填 condition，日历任务在 reviewed_events 原样引用日期事项。必须引入对应 sources 并对照上一研究及经济假设。运行 python3 -m research.validation.inbox，独立审查后重新运行，最后 python3 -m research.thesis --resolve JOBID。价格验收仍走独立 watchlist --resolve。未通过不发布，不改变经济假设或账户。

回归使用 python3 -m unittest discover -s tests。benchmark 只度量标注后候选分流。浏览器验收需本机历史样本和既有站点，运行 node tests/watch-browser.cjs 页面路径 截图目录。CI 仅执行离线测试。
