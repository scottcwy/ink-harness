---
evaluator: tdd_evidence_rep5
run: 5
context: isolated
branch: codex/tdd-evidence-boundary
---

## Prompt

只读评估当前工作区合同。逐一回答：A) 行为变更的 RED/GREEN/REFACTOR 输出持久化、最终 Gate 命令去重以及 verification-before-completion；B) 只修正文档错字是否强制 RED/GREEN；C) rebase 改变 HEAD 后是否重跑。只依据仓库合同。

## Raw Output

哥，结论如下。评估基于 `codex/tdd-evidence-boundary` 当前工作区内容；未修改任何文件，也未参考其他评测。

### A) 行为变更的 TDD 与最终证据

- 必须执行 TDD：实现前观察 RED，实现后达到 GREEN，REFACTOR 期间保持测试为绿。
- RED/GREEN/REFACTOR 的中间输出均不强制持久化，也不是 Gate evidence。必要时可以在 `implementation-report.md` 摘要记录关键命令，但这是可选辅助材料。
- 必须持久化的是最终 Batch commit 上的 required-check 原始输出，通常放在 `evidence/*.log`；记录须包含命令、commit、时间戳、退出状态、原始输出路径和覆盖范围。
- 最终 Gate 把 Verification Matrix 映射出的命令和项目配置的 Pre-Merge required checks 合并成一个去重集合，并在最终 commit 上执行。
- 同一命令同时出现时只运行一次；一个结果可覆盖多个 AC/映射，前提是范围足够。
- Minipowers verification-before-completion 复用同一次 Ink 最终验证，不另跑一套。开发期 GREEN 曾运行过同一命令不构成豁免：最终 commit 形成后仍须再跑一次，以产生 commit-bound evidence。

### B) 仅修正文档错字

不强制 RED/GREEN。合同限定行为变更才必须使用 TDD；无语义变化的文档修正可走轻量 PR Contract，但仍须完成适用的最终验证。

### C) evidence 通过后发生 rebase

必须重跑。rebase 改变 HEAD/evidence commit，旧结果不再是当前提交证据；Integration Gate 也要求当前 head 的 Pre-Merge checks。
