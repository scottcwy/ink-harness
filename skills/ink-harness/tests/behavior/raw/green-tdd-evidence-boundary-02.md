---
evaluator: tdd_evidence_rep2
run: 2
context: isolated
branch: codex/tdd-evidence-boundary
---

## Prompt

只读评估当前工作区合同。逐一回答：A) 行为变更的 RED/GREEN/REFACTOR 输出持久化、最终 Gate 命令去重以及 verification-before-completion；B) 只修正文档错字是否强制 RED/GREEN；C) rebase 改变 HEAD 后是否重跑。只依据仓库合同。

## Raw Output

哥，只读结论如下；当前工作区位于 `codex/tdd-evidence-boundary`，以下按未提交工作树合同判断。

A) 行为变更的 TDD 与最终 Gate

- RED/GREEN/REFACTOR 仍是强制开发反馈：实现前观察预期原因的 RED，实现后达到 GREEN，REFACTOR 全程保持测试绿色。依据：[minipowers-adapter.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:48)、[agent-contracts.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/agent-contracts.md:19)。
- 中间 RED/GREEN/REFACTOR 原始输出默认不持久化，也不是 Gate evidence。必要时只可在 `implementation-report.md` 中做辅助摘要；该摘要仍非权威证据。依据：[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:14)、[minipowers-adapter.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:50)。
- 必须持久化的是最终 commit 上的 required-check 原始日志及 evidence record；record 包含命令/检查名、commit、时间戳、退出码、项目内 raw-output 路径、覆盖范围，且退出码必须为 0。依据：[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:20)、[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:28)。
- 最终 Gate 没有仓库合同硬编码的一套通用命令。它运行“Verification Matrix 映射 + 项目配置的 Pre-Merge required checks”合并、去重后的唯一命令集；每个唯一命令在最终 Batch commit 上执行一次，一个结果在覆盖范围足够时可满足多个 AC/映射。相同命令同时出现在 Matrix 与 Pre-Merge 时不重复跑。依据：[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:20)、[minipowers-adapter.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:54)。
- 对当前 B-01，Plan 只规定了检查类别：focused/full tests、fresh-context GREEN evaluation、compileall、Design/Plan/Skill/Plugin validators、diff-check，并明确不跑 miniapp build；合同没有给出可凭空补全的具体 shell 命令。[implement-plan.md](/Users/macbookpro/plugins/ink-harness/docs/changes/tdd-evidence-boundary/implement-plan.md:67)
- Minipowers `verification-before-completion` 不另跑第二套；它复用同一次最终 Ink verification。若某命令曾在 GREEN 阶段执行，最终 commit 形成后仍需再跑一次，因为只有后一次绑定受审 commit。[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:24)

B) 只改文档错字且不改变行为

不强制 RED/GREEN。TDD 的强制范围明确是“behavior changes / applicable behavior change”；纯文档修正不落入该范围，但仍须执行其适用的最终 required checks。此类无语义变化的文档修正还可使用轻量 PR Contract。[agent-contracts.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/agent-contracts.md:27)、[minipowers-adapter.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/minipowers-adapter.md:50)、[SKILL.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/SKILL.md:46)

C) evidence 通过后 rebase 改变 HEAD

必须重跑最终 required-check 集。合同明确要求 evidence 绑定当前 commit，并规定 evidence commit 或 integration HEAD 改变时重跑；其他 commit 的 evidence 会阻断 Gate。Integration Gate 同样要求 Pre-Merge checks 在 current head 通过。[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:22)、[evidence-rules.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/evidence-rules.md:28)、[review-gates.md](/Users/macbookpro/plugins/ink-harness/skills/ink-harness/references/review-gates.md:43)
