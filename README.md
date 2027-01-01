# Investing · 捡垃圾研究台

先在标普 500、恒生指数和沪深 300 里找经营上站得住、价格上偏便宜的公司，再用反向 DCF 和同行比较判断便宜是否来自预期差。筛选结果是研究清单，不会自动变成单股估值假设或交易指令。

[新研究生产与自动验收 v0.4.2](research/validation/STRUCTURED.md) · [历史输入 v0.4.1](research/validation/README.md) 可直接验收 Markdown 或 JSON，按字段复核修订和估值，并输出假设监测接口。

## [00｜Chief of Staff · 投资研究工作台](research/universe/README.md)

[研究台账](research/universe/universe.csv) · [本周任务与核验](research/universe/week1.md#滚动执行表) · [观点归属](research/universe/views.md) · [跟踪名单](research/coverage/watchlist.txt)

## [研究报告自动验收 v0.4.0](research/validation/README.md)

六类验收、原始证据核对、独立复核、受限自动修复及复验。用 `python3 -m research.validation.queue` 查询本机待办。

## 1. 离线试算

需要 Python 3.10+，仅使用标准库。在仓库根目录运行以下命令。

```sh
python3 value-cashflow-assets/scripts/value_fcff.py examples/fcff.json
python3 value-cashflow-assets/scripts/value_cashflows.py examples/fcfe.json
python3 -m unittest discover -s tests -v
python3 .cursor/skills/verify-investing/control-investing doctor
python3 .cursor/skills/personal-valuation/scripts/check_valuation.py examples/personal-valuation/demo-fcff.json
```

公司估值默认走 [personal-valuation](.cursor/skills/personal-valuation/SKILL.md)：九步流程、强制检查、按公司类型选择研究模块。关键假设是否可信，仍由你判断。

Agent 验证请用 [verify-investing](.cursor/skills/verify-investing/SKILL.md)。它会跑上述离线命令、在有缓存或网络时重建 Dashboard，并把证据留在 `work/verify-evidence/`。

第一个示例从营收、利润率和再投资估算企业自由现金流。第二个示例假设一年后收到 110 百万美元，股权成本 10%，股本 10 百万股，无终值，折现结果为每股 10 美元。所有示例均为虚构数据。

- [FCFF 参数说明](value-cashflow-assets/references/input-schema.md)
- [显式现金流、股息和概率分支](value-cashflow-assets/references/cashflows-schema.md)
- [估值工具 v2.0.0 指南](value-cashflow-assets/SKILL.md)

## 2. 生成本地 Dashboard

运行环境需要 curl、时区数据库和网络。请设置自己的 SEC 联系信息，遵守各数据源的使用条款和访问限制。

```sh
export SEC_USER_AGENT='Research project contact@example.com'
python3 outputs/run.py
python3 outputs/run.py --retry-missing
python3 outputs/run.py --markets US
python3 outputs/validate.py
```

用浏览器打开生成的 outputs/index.html。默认页是捡垃圾。首次运行需下载历史数据。已有完整缓存时可用 python3 outputs/run.py --cached 重算，报价日期不会自动前移。缺报表缓存时用 `--retry-missing` 只补抓缺失项。自选可逐行写入本地 outputs/watchlist.txt，支持美股代码以及 `9988.HK`、`000858.SZ`、`600436.SS` 这类后缀。

| 文件 | 用途 |
| --- | --- |
| 捡垃圾.csv | 全市场捡垃圾排序、现金收益率差、隐含增速和入围原因 |
| screen.csv | 全量证券、行情日期、币种、分类和筛选原因 |
| compounders.csv / candidates.csv | 不限跌幅的复利池与触发回撤条件的候选 |
| dcf.csv | FCFF 情景、反向 DCF 隐含增速、再投资假设及缺项 |
| bluechips.csv / capital.csv | 股息折现、银行剩余收益和资本成本 |

## 3. 怎样捡垃圾

1. 先看经营分组：优质复利、困境反转、周期股、待核验。高周期公司不直接用当期利润当便宜。
2. 再看现金是否便宜：FCF 收益率或盈利收益率减去门槛利率。门槛利率不低于无风险利率加 3 个百分点，也不低于 6%。
3. 对已估值公司做反向 DCF：在其他基准假设不变时，现价要求怎样的五年增长。历史增速明显高于隐含增速，才构成预期差。
4. 用同市场、同行业的 FCF 收益率和 PE 看相对便宜，避免只因为整个市场折价而入选。
5. 回撤、利润率下滑和近期公告只作为催化，不再是入围前提。未下跌但现金收益率和预期差足够的复利公司也会进入捡垃圾。
6. 困境反转按近三年利润率中位数估值。高周期且利润或现金收益率偏高的公司进入周期陷阱观察，不进入捡垃圾。

复利价格候选仍保留：距过去 364 天复权高点回撤至少 10%，或 30 天跌幅至少 20%。周期和反转的价格标签仍用 30% 回撤或 30 天跌幅 20%。这些标签用于对照，不再单独定义捡垃圾。

## 4. 使用边界

- 上游包括 SEC、Yahoo Finance、Finviz、TradingView 和 Stock Analysis。接口、覆盖范围和财报格式会变化。运行后请检查各市场实际报价日期、缺项和警告，尤其是节假日及停牌。
- 银行监管快照、风险溢价、行业分类和 Damodaran 行业 β 需要定期人工维护。β 取 2026 年 1 月行业平均值，再按公司杠杆调整。低折现率会放大终值。估值均为研究情景，不构成交易指令。
- 捡垃圾分数未经样本外收益回测。年度财务是可得修订数据，不能直接当作历史时点回测样本。
- 公开研究记录与跟踪名单保存在 research 目录。历史行情缓存及生成的行情报告未入库。澳股探索性研究未并入每日筛选。

[04｜基础设施状态、运行命令与路线图](research/STATE.md)

### 估值跟踪池 v0.4.3

在既有选股页点击“估值跟踪池”。运行 `python3 -m research.watchlist --status` 查看覆盖和队列，`python3 -m research.watchlist --history UBER` 查看版本。见[导入、收盘刷新、价格线和到价复核](research/watchlist/README.md)。

[投资假设监控 v0.5](research/thesis/README.md) · 在仓库根运行 `python3 -m research.thesis`，本地复核清单位于 work/thesis/report.md。

[Codex 原生 Skills 安装、更新和验收](SKILLS.md)
