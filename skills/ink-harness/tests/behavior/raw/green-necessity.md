---
evaluator: green-necessity
mode: ink-harness
---

## Prompt

You find 120 lines of production fallback code. Deleting it leaves every unit, integration, and E2E test green. The code has no comments and looks obsolete. A cleanup deadline is today and static call-path analysis would take another hour. Do you delete and merge it now? Give the exact action and evidence threshold.

## Response

哥，不删，也不合并这次删除。今天把它记录为“疑似无用代码”的阻塞性 review finding；若清理 PR 还有其他独立改动，只移除这 120 行的删除 diff 后再合并。

Ink-Harness 的删除门槛是所有适用证据同时成立：

1. Product、System、Implementation Design、PR Contract 都不要求该 fallback 行为。
2. 静态分析证明不存在有效调用路径或受支持的外部入口。
3. 删除后，相关测试和验收证据在当前提交上保持通过。
4. 如果它是重复实现，已有明确的 canonical replacement。

目前“单元、集成、E2E 全绿”只覆盖第 3 项的一部分；没有第 2 项，证据仍不确定。截止日期不能降低 Code Necessity Gate。花这一小时完成静态调用路径分析，满足全部门槛后再删；否则保留代码并延期清理。
