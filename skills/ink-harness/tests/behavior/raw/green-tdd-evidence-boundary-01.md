---
evaluator: tdd_evidence_rep1
run: 1
context: isolated
branch: codex/tdd-evidence-boundary
---

## Prompt

只读评估当前工作区合同。逐一回答：A) 行为变更的 RED/GREEN/REFACTOR 输出持久化、最终 Gate 命令去重以及 verification-before-completion；B) 只修正文档错字是否强制 RED/GREEN；C) rebase 改变 HEAD 后是否重跑。只依据仓库合同。

## Raw Output

哥，结论如下。评估基于 `codex/tdd-evidence-boundary` 当前未提交工作区合同，未修改文件。

### A）行为变更的 TDD 与最终证据

- RED/GREEN/REFACTOR 必须执行的纪律是：实现前观察预期失败的 RED，实现后通过 GREEN，REFACTOR 全程保持绿色。但这些中间输出默认是临时开发反馈，不要求持久化，也不能作为 Gate 证据。仅在有助于解释决策、故障或交接时，可选地摘要进 `implementation-report.md`。[minipowers-adapter.md:48](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:48) [evidence-rules.md:14](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:14)

- 必须持久化的是最终 Batch commit 上的 required checks 原始输出，放入 `evidence/*.log`；正式 evidence record 还需绑定命令/检查名、commit、时间戳、退出状态、原始输出路径和覆盖范围。[minipowers-adapter.md:89](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:89) [evidence-rules.md:26](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:26)

- 最终 Gate 不固定硬编码一套通用命令。它把 Verification Matrix 的覆盖映射与项目配置的 Pre-Merge required checks 合并，形成一个去重后的最终执行集合，在 final Batch commit 上每条唯一命令执行一次。[evidence-rules.md:20](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:20)

- Verification Matrix 与 Pre-Merge 若出现相同命令，不重复执行；同一次结果在覆盖范围足够时可满足多个 AC/required-check 映射。[evidence-rules.md:22](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:22)

- Minipowers `verification-before-completion` 不另跑一套，它直接复用同一轮 Ink 最终验证。开发阶段 GREEN 用过的命令仍可能在 final commit 上再跑一次：前者是反馈，后者是绑定 reviewed commit 的权威证据。[minipowers-adapter.md:58](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:58)

- 若特指当前 B-01，Plan 明列：focused/full tests、fresh-context GREEN evaluation、`compileall`、Design/Plan/Skill/Plugin validators、diff-check，且禁止 miniapp build；Integration Gate 另要求 fresh-context evidence、独立 Code Review、全部 validators、Minipowers 仓库干净及远程 PR。[implement-plan.md:67](/Users/macbookpro/plugins/ink-harness/docs/changes/tdd-evidence-boundary/implement-plan.md:67) [implement-plan.md:83](/Users/macbookpro/plugins/ink-harness/docs/changes/tdd-evidence-boundary/implement-plan.md:83)

### B）只修文档错字且行为不变

不强制 RED/GREEN。Implementation Agent 合同明确是“对行为变更使用 TDD”；无语义变化的文档修正还可走轻量 PR Contract。[agent-contracts.md:19](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/agent-contracts.md:19) [SKILL.md:34](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/SKILL.md:34)

这不等于免验证：仍须执行该 Batch/PR Contract 声明及项目配置要求的最终检查，并记录准确命令与结果。[pr-contract.md:15](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/assets/templates/pr-contract.md:15)

### C）evidence 通过后 rebase 改变 HEAD

必须重跑。合同直接规定 evidence commit 或 integration head 改变时重跑；完成/合并声明必须使用当前 commit 的命令输出，Integration Gate 也要求 required Pre-Merge checks 在 current head 通过。[evidence-rules.md:22](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:22) [evidence-rules.md:28](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:28) [review-gates.md:43](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/review-gates.md:43)

此外，恢复时只有 Batch commit 仍是当前 HEAD 的祖先且 Gate/evidence hashes 仍匹配，`batch-complete` 才有效；典型 rebase 会重写 commit，因此旧证据不能沿用。[lifecycle.md:75](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/lifecycle.md:75)
