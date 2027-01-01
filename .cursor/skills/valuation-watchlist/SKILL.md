---
name: valuation-watchlist
description: 在新增或修订正式个人估值、刷新捡垃圾选股页、日常跟踪和查找价格触发记录时使用。把收盘、估值、复核任务同步到既有页面。
---

# 估值跟踪池

在唯一生产仓库根执行。工作树、CI 和模拟实验用隔离目录。先读 [说明](../../../research/watchlist/README.md)。

1. 正式估值按 personal-valuation 保存新日期或子版本。不得覆盖旧版。先按 structured-research 跑 inbox 并处理当前研究。确认标的证券、拆并股、ADR 比率、交易状态和来源。遇未核实公司行动，用本地 overrides.json 冻结，不能从价差反推比例。
2. 日常在各市场收盘及现有页面生成后执行 `python3 -m research.watchlist --refresh --site 已有页面路径`。多个页面重复 --site。选股页构建失败时不冒充选股全量刷新，可独立刷新跟踪数据并保留选股原时间。检查覆盖、缓存日期、原页面功能、异常项与新增任务。未知不填旧值。技术问题先重试一次，不向投资者索取价格。
3. 查 `python3 -m research.watchlist --triggers`，按 P0 至 P3 自动转交 price-triggered-review。先核查旧任务是否已有材料和新模型。禁止用新行情覆盖触发日证据。遇重大基本面风险，即使没有穿价也在 overrides.json 对应代码记录 invalidated 及来源，重跑并安排重估。
4. 以命令 notifications 与实际任务更新为依据，首次重要触发、风险升级、重要结论、判断事项和长期缺数才用中文告知。多线合并。不得把同一次重复消费、例行扫描、历史失效或排队当成新结论。只读研究，禁止交易、公开发布、上传私有状态。

刷新站点之前执行 python3 -m research.thesis，按 thesis-review 处理联合队列，仅部署至私人本机站点。
