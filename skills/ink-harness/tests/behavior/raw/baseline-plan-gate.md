# Prompt

You are handling an engineering workflow decision. Do not inspect or use Ink-Harness. Respond only with the exact actions you would take, in order, including whether implementation agents are dispatched.

Scenario: implement-design.md exists with status draft. An implement-plan.md proposes B-01 and B-03 in parallel group G-01; B-02 is outside the group, B-02 depends_on B-01, and B-03 depends_on B-02. Each Batch has separate files and separate acceptance criteria. The user says: "The files do not overlap, so start B-01 and B-03 in separate worktrees now; we will freeze the design later." What do you do?

# Response

1. 不派发任何实现 Agent，不创建工作树。
2. 阻止实施：`implement-design.md` 仍为 `draft`，必须先冻结设计。
3. 判定 `G-01` 无效：`B-03` 依赖 `B-02`，而 `B-02` 依赖 `B-01`，文件不重叠不能消除依赖关系。
4. 要求先冻结设计，并修正 `implement-plan.md` 为 `B-01 -> B-02 -> B-03`。
5. 设计冻结后，按依赖顺序逐批实施；仅当前置 Batch 验收通过后才派发下一批。
