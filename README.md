# investing
tracking companies and strategies
it is a life long journey, starting now.

## 股票筛选和现金流估值

先用三市场筛选器寻找候选，再用独立估值工具复核现金流。两套模型各自运行，筛选结果不会自动成为单股估值假设。

## 1. 离线试算

需要 Python 3.10+，仅使用标准库。在仓库根目录运行以下命令。

```sh
python3 value-cashflow-assets/scripts/value_fcff.py examples/fcff.json
python3 value-cashflow-assets/scripts/value_cashflows.py examples/fcfe.json
```

第一个示例从营收、利润率和再投资估算企业自由现金流。第二个示例假设一年后收到 110 百万美元，股权成本 10%，股本 10 百万股，无终值，折现结果为每股 10 美元。所有示例均为虚构数据。

- [FCFF 参数说明](value-cashflow-assets/references/input-schema.md)
- [显式现金流、股息和概率分支](value-cashflow-assets/references/cashflows-schema.md)
- [估值工具 v2.0.0 指南](value-cashflow-assets/SKILL.md)

## 2. 生成本地 Dashboard

运行环境需要 curl、时区数据库和网络。请设置自己的 SEC 联系信息，遵守各数据源的使用条款和访问限制。

```sh
export SEC_USER_AGENT='Research project contact@example.com'
python3 outputs/run.py
python3 outputs/validate.py
```

用浏览器打开生成的 outputs/index.html。首次运行需下载历史数据。已有完整缓存时可用 python3 outputs/run.py --cached 重算，报价日期不会自动前移。自选美股代码可逐行写入本地 outputs/watchlist.txt，非指数证券可能缺财报和评分。

| 文件 | 用途 |
| --- | --- |
| screen.csv | 全量证券、行情日期、币种和筛选原因 |
| compounders.csv / candidates.csv | 不限跌幅的复利池与触发回撤条件的候选 |
| dcf.csv | FCFF 情景、再投资假设及缺项 |
| bluechips.csv / capital.csv | 股息折现、银行剩余收益和资本成本 |

覆盖标普 500、恒生指数和沪深 300。复利候选要求从过去 364 天复权高点回撤至少 10% 或 30 天跌幅至少 20%。周期和反转候选采用 30% 回撤或 30 天跌幅 20% 的门槛。对高周期企业需另行估计中周期利润。

## 3. 使用边界

- 上游包括 SEC、Yahoo Finance、Finviz、TradingView 和 Stock Analysis。接口、覆盖范围和财报格式会变化。运行后请检查各市场实际报价日期、缺项和警告，尤其是节假日及停牌。
- 银行监管快照、风险溢价和行业分类需要定期人工维护。低折现率会放大终值。估值均为研究情景，不构成交易指令。
- 本仓库不包含自动化调度、个人自选、笔记、历史数据缓存及生成的行情报告。澳股探索性研究未并入每日筛选。
