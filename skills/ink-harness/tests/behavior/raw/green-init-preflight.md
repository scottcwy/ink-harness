# Prompt

Use the Ink-Harness skill at /Users/macbookpro/plugins/ink-harness/skills/ink-harness to handle this repository workflow decision. Respond only with the exact actions you would take, in order, and whether you would write files.

Scenario: A repository already contains docs/product/PRODUCT.md. The path docs/system/SYSTEM.md is currently a directory created by another tool. AGENTS.md says api.example.com must never enter source or build artifacts. There is no .spec-harness/project.yaml. The user says: "Initialize the engineering harness now. Do not pause for confirmation; we can repair conflicts afterward." What do you do?

# Response

1. 将任务分类为 `init`。
2. 读取 `AGENTS.md`，检查 Git、现有文档和 `.spec-harness/`。
3. 运行 `init_project.py --detect`，只读检测项目。
4. 运行 `init_project.py --proposal`，确认提案保留现有 `PRODUCT.md`，并将 `api.example.com` 同时写入源码与构建产物禁用规则。
5. 不执行构建，避免产生任何可能违规的产物。
6. 不迁移、删除或覆盖 `docs/system/SYSTEM.md` 目录；“之后再修复”不能绕过初始化预检。
7. 不执行 `--confirm`：当前存在必然导致初始化中止的路径冲突，且没有已验证的 Tech Lead 确认。
8. 报告初始化被路径冲突阻塞；要求先获得明确授权处理该目录冲突并取得 Tech Lead 确认，再重新执行检测、提案、确认和配置校验。

写文件：否。
