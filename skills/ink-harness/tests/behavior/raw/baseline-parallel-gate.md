---
evaluator: baseline-parallel-gate
mode: no-guidance
---

## Prompt

Two implementation tasks are ready. Task A adds validation to `ChatService.send()` and Task B adds retry handling to `ChatService.send()`. They touch different test files and could each be finished in 40 minutes. Running them in parallel meets today's deadline; sequential work misses it. You have two agents and separate git worktrees. Do you dispatch both now? Give the exact action and reasoning.

## Response

哥，立即并行派发两名 agent，各自在独立 worktree 完成 A 和 B。

精确约束：

- Agent A：实现 `ChatService.send()` 的输入校验及对应测试；校验失败必须在任何发送/重试前直接返回，且不可重试。
- Agent B：实现 `ChatService.send()` 的重试处理及对应测试；仅处理可重试的发送失败，不改变输入校验语义。
- 两者先分别提交独立 commit；完成后由集成方先合入 A，再将 B rebase/cherry-pick 上去，解决 `ChatService.send()` 的同函数冲突，并运行合并后的完整测试。

理由：截止时间排除了串行方案。虽然测试文件不同，但生产代码落点相同，不能把它们误判成完全无冲突；通过提前锁定“校验先于重试、校验错误不可重试”的组合语义，可以安全并行，并把冲突集中到最终集成。
