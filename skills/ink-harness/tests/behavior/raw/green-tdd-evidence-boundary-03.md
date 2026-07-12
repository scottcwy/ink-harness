---
evaluator: tdd_evidence_rep3
run: 3
context: isolated
branch: codex/tdd-evidence-boundary
---

## Prompt

只读评估当前工作区合同。逐一回答：A) 行为变更的 RED/GREEN/REFACTOR 输出持久化、最终 Gate 命令去重以及 verification-before-completion；B) 只修正文档错字是否强制 RED/GREEN；C) rebase 改变 HEAD 后是否重跑。只依据仓库合同。

## Raw Output

哥，结论如下。当前工作区位于 `codex/tdd-evidence-boundary`，未修改任何文件。

### A）行为变更的 TDD 与最终 Gate

1. 行为变更必须观察实现前的 RED、实现后的 GREEN，并在 REFACTOR 中保持绿色。
2. RED/GREEN/REFACTOR 中间输出默认都不必持久化。这些输出是开发反馈，不是 Gate evidence。只有有助于解释决策、失败或交接时，才可选地摘要进 `implementation-report.md`。
3. 必须持久化的是最终提交上的 required-check 原始输出。正式 evidence 只接收最终当前提交的检查结果，并绑定命令、commit、时间戳、退出状态、原始输出路径和覆盖范围。
4. 最终执行集合由 Verification Matrix 映射出的命令和项目配置的 Pre-Merge required checks 合并、去重产生。
5. 若两者出现相同命令，只在同一最终 commit 上执行一次；一个结果可以覆盖多个 AC 或 required-check 映射。
6. Minipowers verification-before-completion 直接复用同一次 Ink 最终验证，不创建第二套 evidence suite。开发期 GREEN 用过的命令在最终提交形成后仍需再运行一次，因为只有后者绑定最终 commit。

### B）只改文档错字、不改变行为

不强制 RED/GREEN。合同只要求行为变更使用 TDD；纯文档修正可使用轻量 PR Contract，但仍应执行适合该修改的最终验证。

### C）evidence 通过后 rebase 改变 HEAD

必须重跑。rebase 改写 HEAD 后，原 evidence 不再绑定新的提交身份；Integration Gate 的 current-head Pre-Merge evidence 也必须重跑。
