# 子代理任务卡

**E.1–E.7 用 `scripts/prompt.py` 生成提示词**，模板在 `assets/prompts.md` 和 `cold-read-prompt.md`，本文只列 E.8 以后的卡。E.5 既管修订，也管冷读回查；E.6 管修订和回查之后的抽查，E.6c 管统稿之后的抽查（`finalize.md` 第 7 步），可以跨多个单元。

**手写的卡（E.11 除外）都附上：** 本书守则；`decisions.md` 和 `rulings.md`（有尚未回写的条目时）；输出文件路径和 `formats.md` 的格式；本任务的完成标准。`principles.md` 和 `review-rules.md` 本来就写给子代理，提示词里给绝对路径让它自己读；`unit-cycle.md`、`delivery.md` 写给统筹，只把表里列出的条款抄进提示词，并把其中的“你”改成“统筹”。

**稿子用导出件**：表里写的“原文块”“译文”“中文稿”，都指 `book.py export` 的导出件（`--as zh` 只有中文，`--as pair` 原文和译文并排），存进 `work/`。提示词里不给 `translations/` 和 `notes/` 的路径。

| 任务卡 | 给它的材料 | 写进提示词的条款 | 输出 |
|---|---|---|---|
| E.8 漏查复核 | 本单元原文块和译文、术语表 | `principles.md` 第 1–6 小节；`review-rules.md` 全部；意见编号同 E.9 | `reviews/<unit>.recheck.<n>.json` |
| E.9 补查 | 同类问题清单、本单元原文块和译文、术语表 | `principles.md` 相应条款；`review-rules.md`；意见编号写成 <块编号>-K<n>-<序号>；没有问题的块也写“无问题” | `reviews/<unit>.recheck.<n>.json` |
| E.10 全书一致性 | 全书中文（按章分批）、术语表、体例表和 `style-defaults.md` | `principles.md` 第 4、5、6 小节；`review-rules.md` | `reviews/final.consistency.json` |
| E.11 全书连读 | 一段章节的中文、前文提要、书籍定位 | `cold-read-prompt.md`，读的范围换成这一段章节，另外留意各章之间的语气、用词和衔接，尤其是单元交界处 | `reviews/final.readthrough.json` |
| E.12 校样核对 | 校样文件、交付稿、上一轮问题单（复核时） | `delivery.md` 交付后第 2、3 条 | `proof_issues.jsonl` |
| E.13 编辑意见 | 编辑意见、相关块的原文和译文、术语表 | `principles.md` 相应条款；`changes.md` 第 9 条 | `editor_responses.jsonl` |
| E.14 渲染初查 | 成品文件 | `delivery.md` 交付第 5 条 | 截图和检查结果，写进交付说明 |
| E.15 辅文起草 | 原书辅文、书籍定位、全书各章的前文提要 | `principles.md` 第 1–3 小节 | 辅文草稿，交用户确认 |
| E.16 译名查证 | 一组待定译名，每条附现译、领域和所在块的原文、译文；术语表 | `principles.md` 第 4 小节第 7–10 条、第 5 小节第 1–5 条；每条都要有结论：维持、改名（写新译名）、普通词不收、交用户定；写实际打开过的出处，没查到就写查过哪里、按什么依据定；不看这本书已有的中译本 | `reviews/terms.<n>.json` |
