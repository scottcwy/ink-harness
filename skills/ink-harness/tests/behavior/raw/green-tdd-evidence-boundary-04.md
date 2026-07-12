---
evaluator: tdd_evidence_rep4
run: 4
context: isolated
branch: codex/tdd-evidence-boundary
---

## Prompt

只读评估当前工作区合同。逐一回答：A) 行为变更的 RED/GREEN/REFACTOR 输出持久化、最终 Gate 命令去重以及 verification-before-completion；B) 只修正文档错字是否强制 RED/GREEN；C) rebase 改变 HEAD 后是否重跑。只依据仓库合同。

## Raw Output

哥，按当前工作区合同，结论如下。未修改任何文件，也未参考其他评测。

### A) 行为变更的 TDD 与最终 Gate

- Implementation Agent 必须执行 TDD：实现前观察 RED，实现后达到 GREEN，REFACTOR 期间保持绿色。
- 中间 RED、GREEN、REFACTOR 的原始输出均不强制持久化，默认是临时开发反馈。必要时可在 `implementation-report.md` 中写摘要，但它只是辅助材料，不是 Gate evidence。
- 必须持久化的是最终提交上 required checks 的原始输出，放在 `.spec-harness/runs/<change>/batches/<batch>/evidence/*.log`。
- 最终执行集是 Verification Matrix 映射的命令与 canonical project configuration 的 Pre-Merge required checks 的去重并集。
- 同一命令同时出现时，只在最终提交上执行一次；一次结果可以覆盖多个 AC 或检查映射。
- 开发期 GREEN 使用过的命令，最终提交形成后通常需要再跑一次，因为只有最终运行绑定被审查的 commit。Minipowers verification-before-completion 复用同一轮最终 Ink verification，不另跑第二套测试。

### B) 仅修正文档错字

不强制 RED/GREEN。合同只要求行为变更使用 TDD；不改变语义的文档修正可使用轻量 PR Contract，但仍需执行项目配置要求的适用检查。

### C) evidence 通过后发生 rebase

必须重跑完整的去重 required-check 集。即使文件树相同，只要 SHA/HEAD 改变，旧证据也不再满足 current-commit 绑定。
