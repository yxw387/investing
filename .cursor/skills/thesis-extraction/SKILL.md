---
name: thesis-extraction
description: 在导入历史研究、归档新研究、刷新估值跟踪池或变更公司依赖时提取投资假设并同步监控。
---

# 提取与归属

读 [接口](../../../research/thesis/README.md)。在生产仓库执行 python3 -m research.thesis。核实 snapshot.json 中的公司、版本、来源位置、原句、时间、基准和失效条件。保留直接引语，问题、市场推断、管理层指引和情景输入分列。没有原话依据不得填 USER。没有证据的内容保留 PROPOSED 或 UNKNOWN。

检查研究归档、旧模型、最新季度原件和勘误，新增研究按 structured-research 走独立验收。更新竞争、监管和合作关系时写明受影响假设、机制和可观察量，限制为一跳。按需维护 registry.EDGES 与 ledger.HOSTS 并测试错误主体。按 thesis-review 续办新信号。不要覆盖历史模型、原始观点或修改提醒开关。
