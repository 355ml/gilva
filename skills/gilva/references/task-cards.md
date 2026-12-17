# 子代理任务卡

**每张卡（E.7、E.11 除外）都附上：** 本书守则；`decisions.md` 和 `rulings.md`（有尚未回写的条目时）；输出文件路径和 `formats.md` 的格式；本任务的完成标准。`principles.md` 和 `review-rules.md` 本来就写给子代理，提示词里给绝对路径让它自己读；`unit-cycle.md`、`delivery.md` 写给统筹，只把表里列出的条款抄进提示词，并把其中的“你”改成“统筹”。

**稿子用导出件**（E.1、E.5 除外）：表里写的“原文块”“译文”“中文稿”，都指 `book.py export` 的导出件（`unit-cycle.md` 开头）。提示词里不给 `translations/` 和 `notes/` 的路径。

| 任务卡 | 给它的材料 | 写进提示词的条款 | 输出 |
|---|---|---|---|
| E.1 译者 | 本单元原文块、术语表（注明版本号）、衔接材料（`unit-cycle.md` 步骤 1）、`样板段落.md`（试译时没有；缺了就不给，并在汇报里说明） | `principles.md` 全部；`unit-cycle.md` 步骤 1；`checks.md` 的报警含义 | `translations/<unit>.json`；`notes/<unit>.*` 各文件 |
| E.2 A 审校 | 本单元原文块和译文、术语表 | `principles.md` 第 1、4、5、6、7 小节；`review-rules.md` 全部 | `reviews/<unit>.A.json` |
| E.3 B 审校 | 本单元译文（先读）、原文块（后看）、书籍定位 | `principles.md` 第 2、3 小节；`review-rules.md` 全部 | `reviews/<unit>.B.json` |
| E.4 核验 | A、B 审校记录，原文块和译文，术语表，书籍定位 | `principles.md` 第 1–5 小节；`unit-cycle.md` 步骤 3；`review-rules.md` 全部 | `reviews/<unit>.verdicts.json` |
| E.4b 第二次核验 | 存疑的意见及第一次核验理由，原文块和译文，术语表 | 同 E.4 | `reviews/<unit>.verdicts2.json` |
| E.4c 驳回复判 | 被驳回的意见、`responses.json`，原文块和译文，术语表 | 同 E.4；`unit-cycle.md` 步骤 4 第 5 条 | `reviews/<unit>.rejudge.json` |
| E.5 译者修订与回查 | 成立的意见（精简流程是 A 的全部意见）或冷读标记、原文块和译文、术语表、`chapter_notes` | `principles.md` 全部；`unit-cycle.md` 步骤 4；`unit-cycle.md` 冷读的“回查” | 修订后的 `translations/<unit>.json`、`reviews/<unit>.responses.json`，冷读回查结论填进冷读记录 |
| E.6 修订后抽查 | 抽中的块：原文、修订后译文、修订前快照；术语表 | `unit-cycle.md` 步骤 5 第 1 条；`review-rules.md`；读稿五问第五问 | `reviews/<unit>.spotcheck.revised.<n>.json` |
| E.6b “无问题”块复审 | 抽中的块：原文和译文；术语表 | 同 E.2 和 E.3 | `reviews/<unit>.spotcheck.clean.<n>.json` |
| E.7 冷读 | 本章中文稿（每块带块编号）、前文提要（`unit-cycle.md` 冷读）、书籍定位 | `cold-read-prompt.md` | `reviews/<chapter>.coldread.json` |
| E.8 漏查复核 | 本单元原文块和译文、术语表 | 同 E.2 和 E.3 | `reviews/<unit>.recheck.<n>.json` |
| E.9 补查 | 同类问题清单、本单元原文块和译文、术语表 | `principles.md` 相应条款；`review-rules.md` | `reviews/<unit>.recheck.<n>.json` |
| E.10 全书一致性 | 全书中文（按章分批）、术语表、体例表 | `principles.md` 第 4、5、6 小节；`review-rules.md` | `reviews/final.consistency.json` |
| E.11 全书连读 | 一段章节的中文、前文提要、书籍定位 | `cold-read-prompt.md`，读的范围换成这一段章节，另外留意各章之间的语气、用词和衔接，尤其是单元交界处 | `reviews/final.readthrough.json` |
| E.12 校样核对 | 校样文件、交付稿、上一轮问题单（复核时） | `delivery.md` 交付后第 2、3 条 | `proof_issues.jsonl` |
| E.13 编辑意见 | 编辑意见、相关块的原文和译文、术语表 | `principles.md` 相应条款；`changes.md` 第 7 条 | `editor_responses.jsonl` |
| E.14 渲染初查 | 成品文件 | `delivery.md` 交付第 5 条 | 截图和检查结果，写进交付说明 |
| E.15 辅文起草 | 原书辅文、书籍定位、全书各章的前文提要 | `principles.md` 第 1–3 小节 | 辅文草稿，交用户确认 |

## 读稿五问

读中文稿时用前四问；回到原文抽查时用第五问。

1. **算得清吗？** 数字、比例、排序、人群指代，分母唯一吗？对象明确吗？
2. **看得见吗？** 抽象名词和学科用语是否已转成读者看得懂的具体说法？读起来是叙事，还是词条拼盘？
3. **顺得下吗？** 有没有读着绊的长定语、生硬的被动句、照搬分号造成的逻辑断层？
4. **认得出吗？** 陌生的人名、地名、族名首次出现时，读者不查资料能知道它是什么吗？
5. **对得上吗？** 回到原文抽查：限定语、术语、作者的语气都还在吗？
