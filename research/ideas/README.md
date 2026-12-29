# 投资机会发现

[首次复核](../reviews/2026-12-29.md) · [候选](2026-12-29.tsv) · [淘汰](../rejected/2026-12-29.tsv) · [基线](../universe/screen-2026-12-29.csv)

每次运行先核实远端提交、最近判断、行情日、申报日和缓存日期。缺失项标未知。以历史 universe.csv、screens.csv、历次 screen 文件和判断日志的并集作覆盖索引。代码粒度保留跨市场证券，人工复核 ADR、双重上市、改名和复用代码。机器入池不代表研究过。尊重明确停止跟踪的历史记录。

1. 依仓库验证技能运行 doctor、test、dashboard-status、dashboard-build 和 validate。缓存齐全才加 --cached。使用隔离副本，测试会写入模拟股票。以 outputs/screen.csv 为准。按六条路径检查新增、上升、持续和落榜，先排除样本或代码变化。
2. A 用 research/overlap.py 处理有权读取的相邻两季持仓。核 CIK、CUSIP、股类、拆股、修订、保密和披露时间。原始持仓不入库。B 看全体路径和排名。C 对齐财报公告时点与市场调整后收益，缺日线则只报告经营变化。D 记录量价、在手订单、库存、资本开支与供给。E 重跑已存模型检查，反求增长和利润率，复核终值及可动用现金。F 查资产处置、监管和被迫交易。G 核实买方开支、供应商议价及成本归属。H 至少检视一种低覆盖业务或地区。未取得证据的渠道不强行选股。
3. 用当日 TSV 模板追加判断，原有文件只读。discovery_date 是首次进入该系统的日期，续评沿用原日。每次按 last_updated 取最新状态，淘汰放 rejected，其余放 ideas。保留历史判断，复开需有新事实。七个分项依次为预期差、不对称、证据、下行可分析性、可验证性、时间收益和增量，满分 25/20/15/15/10/10/5。用中文分号逐项说明，未知不得分。置信度表示本次分流判断把握。得分只排研究时间。
4. 在仓库根目录执行以下命令。新一轮把日期和文件改成实际值，加 --save 才独占创建新快照。若输入有新股、退市或日期错位，先核样本。只在相同覆盖下谈排名变化。另写 reviews 日期报告，记录数据缺口、反方和复开条件。提交前检查差异及个人信息。

```sh
python3 research/ideas/pipeline.py 2026-12-29 research/universe/screen-2026-12-29.csv
python3 research/reviews/stress_20261229.py
python3 -m unittest discover -s tests -p test_idea_pipeline.py -v
# 下一轮示例，先写当日判断
python3 research/ideas/pipeline.py YYYY-MM-DD outputs/screen.csv --previous research/universe/screen-2026-12-29.csv --save
```

只运行单次，未配置定时任务。校验覆盖结构、日期、分数和计价币种。公告时点、股本、来源可靠性与论证仍需逐项复核。

## 同日复核

[2026-12-29 首轮反馈](2026-12-29.01.tsv) · [退出队列](../rejected/2026-12-29.01.tsv) · [携程证据](../reviews/2026-12-29-tcom.md)

同日新增判断使用 YYYY-MM-DD.01.tsv、.02.tsv 依次追加。pipeline.py 合并截至指定日的两个目录，按日期和版本逐代码取最后判断。先看状态再看分数。仅变更研究取舍时保留原始评分，REJECTED 不参与排序。机器交叉命中与人工研究队列分开，机器再次命中不会改变判断。ADBE 仅在用户主动重开后考虑，东鹏饮料待安全边际明显改善，满帮继续观察。
