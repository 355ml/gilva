#!/usr/bin/env python3
"""生成测试用的小书（英文原文为自拟）。用法: make_fixture.py <输出目录>"""
import json, sys
from pathlib import Path
R = Path(sys.argv[1])
def w(p, d):
    p = R / p; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(d if isinstance(d, str) else json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
def blk(i, t, x): return {"id": i, "section": i[:4], "type": t, "text": x}

ch1 = [blk("ch01-b0001", "heading", "1. The Town That Counted Everything"),
 blk("ch01-b0002", "paragraph", "In 1871 the council of Harrow Mills began to count its bread. Nobody quite knows why. The clerk who proposed it, Edwin Tarrant, may have hoped to catch a dishonest baker; he probably caught nothing but a cold."),
 blk("ch01-b0003", "paragraph", "The ledgers show that the share of households buying white bread rose from 12% to 18% in four years. Some historians have called this a revolution in taste. It was, at most, a change in what people were willing to admit to a clerk."),
 blk("ch01-b0004", "paragraph", "A ledger, I will argue, is a form of attention. What it counts it makes visible; what it leaves out it does not deny, but it lets us forget.")]
ch2 = [blk("ch02-b0001", "heading", "2. Legibility and Its Costs"),
 blk("ch02-b0002", "paragraph", "I call this ledger vision: the habit of seeing only what has a column. It is not stupidity. The clerks of Harrow Mills were, by every account, perceptive people. But they were perceptive in columns, and a town that is perceived in columns will sooner or later begin to behave in them."),
 blk("ch02-b0003", "paragraph", "Consider the poor. The first 10% of families to be struck from the relief rolls were not the least needy; they were the ones whose names were hardest to spell. By 1880 the parish was helping five times fewer families than it had in 1870, and the council congratulated itself on the disappearance of poverty."),
 blk("ch02-b0004", "paragraph", "It has been said that such errors are the price of order, and that without the ledger there would have been no relief at all. This is the reformers' favourite argument, and it deserves better than the reformers have given it. They tell us that the choice lies between counting badly and not counting. The records suggest a third possibility: the women of Mill Lane, who kept no books, seem to have known exactly who was hungry."),
 blk("ch02-b0005", "paragraph", "The council's own minutes are admirably frank; they record the complaint, the date, and the decision to take no action. One is reminded of a man who, told that his house is on fire, thanks the messenger and writes it down."),
 blk("ch02-b0006", "quote", "“We have no distress in the parish,” wrote Tarrant in 1881, “for none has been entered.”"),
 blk("ch02-b0007", "paragraph", "None of this means that counting is the enemy. Most of what we know about Mill Lane we know because somebody, against the rules, pencilled it in the margin. The margin is where ledger vision goes to be corrected, and where, perhaps, it is most itself.")]
w("source/sections/ch01.json", ch1); w("source/sections/ch02.json", ch2)
w("structure.json", {"chapters": [
 {"chapter": "ch01", "sections": [{"section": "1", "first": "ch01-b0001", "last": "ch01-b0004", "unit": "ch01-r1"}]},
 {"chapter": "ch02", "sections": [{"section": "2", "first": "ch02-b0001", "last": "ch02-b0007", "unit": "ch02-r1"}]}]})
w("glossary.json", {"version": 3, "terms": [
 {"en": "ledger", "zh": "账册", "banned": ["账本", "分类账"], "core": True, "status": "已定", "source": "用户决定 2026-11-02", "gloss_at_first": ""},
 {"en": "legibility", "zh": "可读性", "banned": ["易读性"], "core": True, "status": "已定", "source": "用户决定 2026-11-02", "gloss_at_first": "（legibility）"},
 {"en": "Harrow Mills", "zh": "哈罗米尔斯", "banned": [], "core": False, "status": "已定", "source": "虚构地名，用户决定 2026-11-02", "gloss_at_first": ""},
 {"en": "Edwin Tarrant", "zh": "埃德温·塔兰特", "banned": [], "core": False, "status": "已定", "source": "虚构人名，用户决定 2026-11-02", "gloss_at_first": ""}]})
w("本书守则.md", "# 本书守则\n\n## 定位\n\n大众历史随笔，写给没有专业背景的普通读者；作者语气冷静、爱反讽。\n\n## 体例\n\n- 中西文之间不空格；年代和百分比用阿拉伯数字；引文用“”。\n- 原书错误：按三级处理。\n- 立项清单、翻译授权、试译均已由用户确认（2026-11-02）。\n")
w("decisions.md", "# 决定\n\n- 2026-11-02：ledger 译“账册”。\n"); w("rulings.md", "# 裁定\n"); w("issues.md", "# 问题记录\n")

# 第一章译到一半：b0003 把百分点写成 6%，b0004 用了禁用译法；A-2 被译者驳回而未复判；b0003-B-1 的引文对不上
w("translations/ch01-r1.json", {"unit": "ch01-r1", "glossary_version": 3, "blocks": [
 {"id": "ch01-b0001", "zh": "1. 什么都要数的小镇"},
 {"id": "ch01-b0002", "zh": "1871年，哈罗米尔斯镇议会开始数面包。没人说得清为什么。提议这么做的文书埃德温·塔兰特，也许是想抓住一个不老实的面包师；结果他抓到的，大概只有一场感冒。"},
 {"id": "ch01-b0003", "zh": "账册显示，四年里，购买白面包的家庭比例从12%上升到18%，增加了6%。历史学家把这称为口味的革命。充其量，它只是人们愿意向文书承认的内容变了。"},
 {"id": "ch01-b0004", "zh": "我想说的是，账本是注意力的一种形式。它数什么，什么就看得见；它漏掉的，它并不否认，却让我们得以忘记。"}]})
w("notes/ch01-r1.chapter_notes.json", {"unit": "ch01-r1", "sections": [{"section": "1", "first": "ch01-b0001", "last": "ch01-b0004", "argument": "账册是一种注意力：它让所数之物可见，也让未数之物被遗忘。"}]})
ok = lambda i: {"id": i, "result": "无问题", "findings": []}
def bad(i, *f): return {"id": i, "result": "有问题", "findings": list(f)}
def F(fid, c, s, en, zh, p, d): return dict(fid=fid, category=c, severity=s, en_quote=en, zh_quote=zh, problem=p, direction=d)
w("reviews/ch01-r1.A.json", [ok("ch01-b0001"), ok("ch01-b0002"),
 bad("ch01-b0003", F("ch01-b0003-A-1", "A3", "P1", "rose from 12% to 18%", "增加了6%", "原文没有这句；百分比之差也不应写成6%", "删去"),
     F("ch01-b0003-A-2", "A4", "P2", "Some historians", "历史学家把这称为", "漏了 some", "补“有些”")),
 bad("ch01-b0004", F("ch01-b0004-A-1", "B2", "P2", "A ledger", "账本", "违反术语表", "改“账册”"))])
w("reviews/ch01-r1.B.json", [ok("ch01-b0001"), ok("ch01-b0002"),
 bad("ch01-b0003", F("ch01-b0003-B-1", "C4", "P3", "", "充其量，这不过是", "语序", "调整")), ok("ch01-b0004")])
w("reviews/ch01-r1.verdicts.json", [{"fid": f, "verdict": "成立", "reason": "对照原文属实"} for f in ("ch01-b0003-A-1", "ch01-b0003-A-2", "ch01-b0004-A-1")] + [{"fid": "ch01-b0003-B-1", "verdict": "不成立", "reason": "引文对不上"}])
w("reviews/ch01-r1.responses.json", [{"fid": "ch01-b0003-A-1", "action": "已改", "reason": ""}, {"fid": "ch01-b0003-A-2", "action": "不改", "reason": "中文读来更顺"}, {"fid": "ch01-b0004-A-1", "action": "已改", "reason": ""}])
