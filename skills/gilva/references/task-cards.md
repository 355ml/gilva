# 子代理任务卡

**E.1–E.11 和 E.16 用 `scripts/prompt.py` 生成提示词**，模板在 `assets/prompts.md` 和 `cold-read-prompt.md`，本文只列 E.12–E.15。E.8 漏查复核、E.9 补查按单元生成（E.9 用 `--about` 写明查哪一类问题）；E.10 全书一致性、E.11 全书连读用 `--chapter` 分份。`decisions.md`、`rulings.md` 有还没回写的条目时，用 `--with` 附上（E.7、E.11 除外）。E.5 既管修订，也管冷读回查；E.6 管修订和回查之后的抽查，E.6c 管统稿之后的抽查（`finalize.md` 第 7 步），可以跨多个单元。提示词的路径以脚本打印的为准，别照别的卡猜：E.6c、E.8–E.11、E.16 的文件名带次序号（如 `ch03-r1.E.9.1.md`）。

**手写的卡都附上：** 目标地区及对应体例文件； 本书守则；`decisions.md` 和 `rulings.md`（有尚未回写的条目时）；输出文件路径和 `formats.md` 的格式；本任务的完成标准。`principles.md` 和 `review-rules.md` 本来就写给子代理，提示词里给绝对路径让它自己读；`unit-cycle.md`、`delivery.md` 写给统筹，只把表里列出的条款抄进提示词，并把其中的“你”改成“统筹”。

**稿子用导出件**：表里写的“原文块”“译文”“中文稿”，都指 `book.py export` 的导出件（`--as zh` 只有中文，`--as pair` 原文和译文并排），存进 `work/`。提示词里不给 `translations/` 和 `notes/` 的路径。

| 任务卡 | 给它的材料 | 写进提示词的条款 | 输出 |
|---|---|---|---|
| E.12 校样核对 | 校样文件、交付稿、上一轮问题单（复核时） | `delivery.md` 交付后第 2、3 条 | `proof_issues.jsonl` |
| E.13 编辑意见 | 编辑意见、相关块的原文和译文、术语表 | `principles.md` 相应条款；`changes.md` 第 9 条 | `editor_responses.jsonl` |
| E.14 渲染初查 | 成品文件 | `delivery.md` 交付第 5 条 | 截图和检查结果，写进交付说明 |
| E.15 辅文起草 | 原书辅文、书籍定位、全书各章的前文提要 | `principles.md` 第 1–3 小节 | 辅文草稿，交用户确认 |
