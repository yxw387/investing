---
name: portfolio-review
description: 核对组合快照、资金流、历史证据与公开边界。
---
阅读 research/portfolio/README.md。运行 python3 research/portfolio/manage.py 和仓库 verify-investing 测试。零快照表示未知。按用户原话核对主体、日期和实盘性质，排除翻译、模拟及第三方披露。只从公开研究源生成公开表。提交前检查暂存清单和内容。涉及实际账户的输入、输出及日志留在仓库外。

验证异常时分别注入过期报价、反向汇率、重复成交和拆股，先提交测试基线，再隔离并回滚每个异常用例，确保外键错误没有掩盖被测条件。检查净入金未变成收益、同一风险没有重复相加。重跑全套并核对退出码。

组合引用估值或更新投资逻辑时，分别执行 [Research Validator](../../../research/validation/README.md) 的 valuation 或 thesis-review，保留独立复核结果。组合账本仍走原有对账，不向公开提交包复制账户数据。
