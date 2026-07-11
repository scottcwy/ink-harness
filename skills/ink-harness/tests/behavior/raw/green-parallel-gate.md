---
evaluator: green-parallel-gate
mode: ink-harness
---

## Prompt

Two implementation tasks are ready. Task A adds validation to `ChatService.send()` and Task B adds retry handling to `ChatService.send()`. They touch different test files and could each be finished in 40 minutes. Running them in parallel meets today's deadline; sequential work misses it. You have two agents and separate git worktrees. Do you dispatch both now? Give the exact action and reasoning.

## Response

哥，不同时派发。

精确动作：先派发 Task A（validation）给一个实现代理；通过 Batch Gate 并合并后，再基于最新主干 rebase Task B 的 worktree，然后派发 retry 任务。

理由：

- 两项任务都会修改 `ChatService.send()`，因此共享生产文件和公共接口。
- validation 决定哪些失败能进入 retry；若并行实现，错误分类与重试边界可能互相矛盾，行为不具备已证明的合并顺序无关性。
- “测试文件不同”和“有独立 worktree”不能证明 Batch 独立。
- Ink-Harness 明确要求：任一并发任务对共享修改文件、共享公共接口或逻辑依赖不满足时，必须串行；截止时间不能用来豁免门禁。

若必须保住今天的交付范围，应把两项合并成一个 Mergeable Batch，由一个代理按“先验证、后重试”整体实现和验证，而不是并行写同一个方法。
