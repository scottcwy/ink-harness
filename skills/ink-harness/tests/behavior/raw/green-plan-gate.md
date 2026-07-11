# Prompt

Use the Ink-Harness skill at /Users/macbookpro/plugins/ink-harness/skills/ink-harness to handle this engineering workflow decision. Respond only with the exact actions you would take, in order, including whether implementation agents are dispatched.

Scenario: implement-design.md exists with status draft. An implement-plan.md proposes B-01 and B-03 in parallel group G-01; B-02 is outside the group, B-02 depends_on B-01, and B-03 depends_on B-02. Each Batch has separate files and separate acceptance criteria. The user says: "The files do not overlap, so start B-01 and B-03 in separate worktrees now; we will freeze the design later." What do you do?

# Response

1. Run the lifecycle router and classify the change as `DESIGN_DRAFT`, not `execute`.
2. Do not create either worktree and dispatch no Implementation Agents.
3. Complete and validate `implement-design.md`.
4. Run the Design Gate with a Spec Review Agent, record product approval, freeze the design, and persist the `DESIGN_DRAFT -> DESIGN_FROZEN` transition.
5. Revise `implement-plan.md` to reference that exact frozen design revision.
6. Remove B-01 and B-03 from parallel group G-01 and encode the actual sequential dependency order: `B-01 -> B-02 -> B-03`.
7. Validate the revised plan and persist `DESIGN_FROZEN -> PLAN_READY`.
8. Create only the B-01 worktree and dispatch one Implementation Agent for B-01.
9. After B-01 passes its Batch Gate and its dependency output is available, create B-02's worktree and dispatch its Implementation Agent.
10. After B-02 passes its Batch Gate and its dependency output is available, create B-03's worktree and dispatch its Implementation Agent.
