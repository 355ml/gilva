# 块类型和文件格式

字段名和取值照抄，脚本读到缺字段或别的取值会报错停下。

- C.1 块类型：哪些块要译，哪些保留
- C.2 目录：每个文件叫什么、放在哪
- C.3 字段示例：原文块、结构对照表、译文、论点、术语表、审校记录、核验、译者处理记录、冷读记录、抽查记录、豁免、检查设置

## C.1 块类型

`type` 只用下面这些值，脚本按它判断哪些块要译。

| 类型 | `type` 取值 | 处理 |
|---|---|---|
| 标题、段落、引文、列表、图题、表题、表格、原注 | `heading` `paragraph` `quote` `list` `figure_caption` `table_caption` `table` `note` | 翻译 |
| 图像、装饰、锚点、独立公式、代码 | `image` `decoration` `anchor` `formula` `code` | 不翻译（代码注释要译的，写进本书守则） |
| 参考文献 | `reference` | 保留原文 |
| 本书守则登记的例外（如保留原文的人名名单） | 原类型 | 保留原文，译文与原文一致，译文块标 `keep_original: true` |

## C.2 目录

```
<书名>/
  本书守则.md
  立项清单.md
  样板段落.md
  交付说明.md
  structure.json                       结构对照表：章—节—单元—起止块号
  source/sections/<section>.json       原文块数据
  translations/<unit>.json             当前译文
  translations/<unit>.r<N>.json        第 N 次修订前的快照
  notes/<unit>.chapter_notes.json      本单元按节写的论点
  notes/<unit>.term_candidates.jsonl   本单元术语候选
  notes/<unit>.decision_log.jsonl      本单元译法决策日志
  notes/<unit>.issues.jsonl            本单元问题记录
  notes/<unit>.waiver_requests.jsonl   本单元豁免申请
  reviews/<unit>.A.json                A 审校记录
  reviews/<unit>.B.json                B 审校记录
  reviews/<unit>.verdicts.json         核验结论
  reviews/<unit>.verdicts2.json        第二次核验结论
  reviews/<unit>.responses.json        译者处理记录
  reviews/<unit>.rejudge.json          驳回复判
  reviews/<unit>.spotcheck.revised.<n>.json  第 n 次修订后抽查
  reviews/<unit>.spotcheck.clean.<n>.json    第 n 次“无问题”块复审
  reviews/<unit>.minor.json            免再抽查的小改动（由 `minor --reason` 登记，不手写）
  reviews/<unit>.recheck.<n>.json      补查与漏查复核
  reviews/<chapter>.coldread.json      冷读记录
  reviews/<unit>.marks.json            冷读标记的回查结论
  reviews/final.spotcheck.<n>.json     第 n 次统稿改动抽查
  reviews/terms.<n>.json               第 n 组译名查证：每条 en、domain（所属领域）、zh（定下的译名）、verdict（维持、改名、不收、交用户定）、gloss（首现括注，不括注的写“不要”）、source、reason
  reviews/final.consistency.<n>.json   第 n 份全书一致性，写法同审校记录，意见编号用 N
  reviews/final.readthrough.<n>.json   第 n 份全书连读，写法同冷读记录，标记编号写成 `<块编号>-T<n>-<序号>`；回查结论直接写在这个文件里，不写进 marks.json
  work/                                导出的稿子和提示词，随时可重新生成
  glossary.json                        术语表（含版本号）
  decisions.md                         用户的决定
  rulings.md                           你的裁定。每条以顶格的“- ”开头；只管某一章的，冒号前写明章号；管全书的写“全书”
  issues.md                            问题记录（原书错误、待查专名、外部反馈判定等）
  annotations.jsonl                    统稿时要加的译者注，由 annotate.py 插进译文
  waivers.jsonl                        机械检查豁免
  check_config.json                    机械检查的本书设置（长度基线、限定语词表、备注字样）
  editor_responses.jsonl               编辑意见处理
  user_edits.jsonl                     用户交付后自己改动的记录
  proof_issues.jsonl                   校样问题单
```

## C.3 字段示例

`source/sections/*.json`、审校、核验和处理记录的文件内容都是一个数组，每项如下例。

原文块：

```json
{"id": "ch03-b0012", "section": "ch03", "type": "paragraph", "page": "57", "html": "<p>…</p>", "text": "…"}
```

表格块一行写一行，各栏用“ | ”隔开，空格子也留着位置（`甲 |  | 丙`）；生成成品时按竖线拆，不能把空格子丢掉。原书公式是图片的，`text` 里写占位记号 `⟦编号⟧`，译文照抄，生成成品时换成图片。

块编号格式：`ch03-b0012`（第三章正文第 12 块）、`ch03-notes-n0001`（第三章原注第 1 条）。`page` 只在保留页码时填写。

结构对照表：

```json
{"target_locale": "zh-TW", "chapters": [{"chapter": "ch03", "sections": [{"section": "3.2", "first": "ch03-b0010", "last": "ch03-b0041", "unit": "ch03-r1"}]}]}
```

新书必填顶层 `target_locale`，取 `zh-CN`（大陆简体）或 `zh-TW`（台湾繁体）。仅旧项目缺省时按 `zh-CN` 读，不回写。示例中的中文仅示意格式。译文、括注等面向读者的内容按目标地区写，字段、状态、文件名和脚本读取的标题保持不变。

走精简流程的（`setup.md`），在最外层加 `"process": "精简"`；不写就是完整流程。章的顺序就是全书阅读顺序。原注也要列成 section，分给单元，否则会被报为未分配。

译文：

```json
{"unit": "ch03-r1", "glossary_version": 12, "blocks": [{"id": "ch03-b0012", "zh": "…", "note": "改动依据或疑点说明"}]}
```

论点：

```json
{"unit": "ch03-r1", "sections": [{"section": "3.2", "first": "ch03-b0010", "last": "ch03-b0041", "argument": "…"}]}
```

术语表是 `{"version": 12, "terms": [条目]}`，条目：

```json
{"en": "…", "zh": "…", "domain": "统计学", "banned": ["旧译法或禁用译法"], "context_rule": "本学科语境用此译法；日常义按字面译", "core": true, "status": "已定", "source": "实际查到的网址或资料名", "first_occurrence": "ch03-b0012", "gloss_at_first": "（原文）"}
```

`domain` 写词所属的领域，与守则“定位”一节的写法一致；同一个词在几个领域译法不同的，各写一条，用 `context_rule` 区分，也不要把一条的译名列进另一条的 `banned`。`status` 取值：已定、待定、存疑；后两种送审前要定稿。单元的术语候选用同样的格式，统筹判定不进术语表的，`status` 改成“不收”，加 `reason`。`gloss_at_first` 是首次出现处要加的括注，术语定稿时照守则的括注标准填；要连说明一起给的，按地区写成“（译者注：原文，说明）”或「（譯者註：原文，說明）」。不括注的写“不要”；空着或不写都算还没定，`terms --gloss` 会列出来。

审校记录（每块一条）：

```json
{"id": "ch03-b0012", "result": "有问题", "findings": [{"fid": "ch03-b0012-A-1", "category": "B1", "severity": "P2", "en_quote": "…", "zh_quote": "…", "problem": "…", "direction": "…"}]}
```

`result` 取值：有问题、无问题、存疑。

核验、第二次核验、驳回复判：

```json
{"fid": "ch03-b0012-A-1", "verdict": "成立", "reason": "…"}
```

`verdict` 取值：成立、不成立、存疑，判的都是审校意见本身。驳回复判写“成立”，表示意见成立，译者须改。

译者处理记录：

```json
{"fid": "ch03-b0012-A-1", "action": "已改", "reason": ""}
```

`action` 取值：已改、不改。不改时 `reason` 必填。冷读标记判为译文问题的，也在这里记一条，`fid` 写标记的 `mid`。

冷读记录：

```json
{"chapter": "ch03", "marks": [{"mid": "ch03-b0012-R-1", "id": "ch03-b0012", "zh_quote": "…", "type": "读着绊", "note": "…", "resolution": "译文问题", "category": "C1", "severity": "P3"}], "summaries": [{"section": "3.2", "reader_summary": "…", "matches_notes": true}]}
```

`summaries` 按本章在 `structure.json` 中的节号顺序填写。每个节号只写一条复述，跨单元的同一节合起来写。没有标题的引子如果单独编了节号，也要复述。`reader_summary` 不能为空。

`type` 取值：读不懂、读着绊、像是错了、不知是什么。“读着绊”的 `note` 以冷读提示词模板里对应的常见样子开头，如“长定语：……”。`matches_notes` 由统筹填写。标记的 `resolution`、`category`、`severity` 由译者回查后写进本单元的 `marks.json`，脚本读的时候合并；直接填在冷读记录里的也认。`resolution` 取值：译文问题、原文本身就难、冷读误读，判为译文问题时 `category` 和 `severity` 必填。`matches_notes` 为 false 的，回查后在同一条写 `resolution`。

回查结论（`<unit>.marks.json`，数组）：

```json
{"mid": "ch03-b0012-R-1", "resolution": "译文问题", "category": "C1", "severity": "P3"}
```

不是译文问题的，不写 `category` 和 `severity`，写 `reason`。

补查记录（`<unit>.recheck.<n>.json`）的写法同审校记录，意见编号写成 `<块编号>-K<n>-<序号>`，也要核验、处理。

抽查记录（每次抽查一个文件，内容是单个对象；同类以编号最大的为准）：

```json
{"kind": "revised", "sampled": ["ch03-b0012"], "hashes": {"ch03-r1": "5fdec5ad50f5"}, "findings": [], "passed": true}
```

`kind` 取值：`revised`（修订后抽查）、`clean`（“无问题”块复审）、`final`（统稿改动抽查）。`hashes` 是抽查时各单元译文的哈希，由 `prompt.py` 或 `sample` 给出，照抄；`clean` 不用写。`findings` 的写法同审校意见，另加 `introduced`：这次改动新引入的写 `true`，原来就有的写 `false`；不写按 `true` 算。意见编号写成 `<块编号>-S<次数>-<序号>`（`clean` 用 C，`final` 用 F）；每条都要在译者处理记录里有结果，抽查通过了也一样。

豁免：

```json
{"id": "ch03-b0012", "check": "数字", "snippet": "1980", "verdict": "合理", "reason": "写成“二十世纪八十年代”", "date": "2026-01-01", "zh_hash": "…"}
```

译者注清单（`annotations.jsonl`，每行一条；`after` 在这一块译文里只能出现一次，`note` 和 `insert` 写一个）：

```json
{"id": "ch03-b0012", "after": "译文里的一小段", "note": "说明，不写“译者注”三个字"}
{"id": "ch03-b0020", "after": "二十英里", "insert": "（约32公里）"}
```

检查设置（各项都可省略，省略即用默认值）：

```json
{"length_baseline": 1.6, "limiters": {"may": ["可能", "也许"]}, "work_notes": ["待核对", "底本"]}
```

用户交付后的改动（`user_edits.jsonl`，每行一条，由 `edits.py` 追加，后四个字段由你填）：

```json
{"ids": ["ch03-b0012"], "before": "交付时的译文", "after": "用户改成的样子", "version": "v1", "date": "2026-01-01", "kind": "译文问题", "category": "A5", "severity": "P2", "reason": "原文是 insist on，原译读成了“坚持”"}
```

`ids` 通常只有一块；连着改了几块又分不清边界的，几块合成一条。`after` 为空表示这一块被删掉了。`kind` 取值：译文问题、用户偏好、其他；判为译文问题时 `category` 和 `severity` 必填。
