# SEC 公告监控

在仓库根目录用 Python 3.10+ 执行。所有运行结果放在已忽略的 work/research/。公开的自选股和历史估值见[研究跟踪](coverage/README.md)。长期公司宇宙、观点归属和每周任务见[Investment Universe](universe/README.md)。本地覆盖文件和所有凭据不提交。

## SEC 待复核清单

沿用 outputs/events.py 的限速、超时和重试。配置真实的 SEC_USER_AGENT（项目名和联系邮箱）。优先读取 outputs/watchlist.txt，缺少时读取 research/coverage/watchlist.txt 中的美股，并按 work/prices.json、outputs/data/sec_overrides.json 的 extra_cik、以及 SEC company_tickers.json 查找 CIK。无行情缓存或需要跟踪机构时，可在本地 work/research/companies.json 指定映射，虚构示例为 `{"EXAMPLE":123456}`。同名映射优先。缺少 primaryDocument 的旧申报会跳过。

```sh
python3 research/monitor.py
python3 research/monitor.py --list
```

首次成功抓取每个 CIK 时建立基线，此后按 accession 去重。支持 8-K、10-Q、10-K、6-K、20-F、40-F、13F-HR 及 /A。只覆盖 SEC submissions 的 recent 区段，不补全历史。失败项输出到标准错误并返回非零，重跑即可；未复核清单持久化在 inbox.sqlite。阅读原件并核实影响后执行 `python3 research/monitor.py --ack 申报编号`。同一编号对应多条待复核记录时会一并标记；已经复核过的编号可以重复执行。命令单次运行，未设置云端调度，不发送消息或自动改估值。离线测试可用 --fixtures 目录，文件名为 CIK 加十位数字及 .json，状态隔离在该目录 sandbox 下。

离线验证：运行 `python3 .cursor/skills/verify-investing/control-investing test`。

## 0.3 · 本地 13F 与美股筛选交叉查询

在根目录运行 `python3 research/overlap.py /path/to/dist/data --period YYYY-MM-DD`。输入为本人有权使用的 Whale’s Tail 数据目录及 outputs/screen.csv，日期为季度末。输出 work/research/overlap.json，失败保留前版。请将输入和生成结果保留在本地。

只统计两季核验通过的 Holding / SH，合并同机构同证券记录，排除无匹配及多 CUSIP 代码。仅接收同日美股快照，日期不得早于最晚申报日。both 表示 alpha_rank 有值且至少两家机构新披露或股数增加。未匹配不表示零持仓。未全面校正拆股等事件，不适用于回测。运行仓库控制脚本 test 进行验证。

每日交叉筛选及自动获取标识见 [0.3.1 运行说明](STATE.md)。
