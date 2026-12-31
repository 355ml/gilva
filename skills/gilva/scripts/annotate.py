#!/usr/bin/env python3
"""把首现括注和译者注插进译文，位置不对的挪到对的地方。只用标准库。

用法: annotate.py <书目录>            只演练：列出要改哪些块、哪些地方要你看
      annotate.py <书目录> --write    写进译文

首现括注取自 glossary.json 的 gloss_at_first，插在译名在全书正文段落里第一次单独出现的地方，别处的同一括注删掉。
落在标题、图表题和括号里的往后顺延；译名外面套着引号的，括注放在引号外。
译者注取自书目录的 annotations.jsonl，每行一条：
  {"id": "ch03-b0012", "after": "译文里的一小段", "note": "说明"}        插入“（译者注：说明）”
  {"id": "ch03-b0012", "after": "二十英里", "insert": "（约32公里）"}     原样插入，换算单位一类用
after 在这一块译文里只能出现一次（不算括注和译者注）；以句号结尾的，插在句号前。

可以重复跑：先去掉清单里和术语表里的，再按现在的译文重新插。要改已插入的译者注，先在译文里删掉旧的，再改清单。
对不上的条目一条都不写，报出来由你改清单。--write 之前每个要改的单元都得有快照，不然统稿抽查看不出改了哪些块。

退出码: 0 正常；1 有对不上的条目；2 用法或文件错误。
"""
import argparse, collections, json, re, sys
from pathlib import Path

import book as B

CROWDED = 4


def load_notes(bk):
    path = bk.root / "annotations.jsonl"
    notes = B.verify(path, B.rows(path), ["id", "after"])
    for n, x in enumerate(notes, 1):
        if x["id"] not in bk.unit_of:
            B.die(f"{path.name} 第 {n} 条的块编号 {x['id']} 不存在")
        if not x["after"] or bool(x.get("note")) == bool(x.get("insert")):
            B.die(f"{path.name} 第 {n} 条要写 after，再在 note 和 insert 里写一个")
    return [(x["id"], x["after"], f"（{bk.note_label}：{x['note']}）" if x.get("note") else x["insert"]) for x in notes]


def akin(en, text):
    """原文里有没有这个词，或者它的变体：每个词都有开头几个字母相同的就算。"""
    low = text.lower()
    return all(re.search(rf"\b{re.escape(w[:max(3, len(w) - 3)])}", low) for w in re.findall(r"[a-z]+", en.lower()))


def plan(bk):
    """返回 (现译文, 新译文, 对不上的, 要看一眼的)。"""
    now = {i: b.get("zh", "") for u in bk.units for i, b in bk.trans(u)[0].items()}
    order, notes = [i for i in bk.order() if i in now], load_notes(bk)
    glossed = [(t, g) for t in bk.terms if (g := bk.gloss(t))]
    clean, bad, look = dict(now), [], []
    for i, after, text in notes:
        clean[i] = clean.get(i, "").replace(text, "")
    for t, g in glossed:
        for i in order:
            for x in bk.gloss_forms(t, g):
                clean[i] = clean[i].replace(x, x[:-len(g)])
    put = collections.defaultdict(dict)
    for t, g in glossed:
        i, at = bk.first_use(t, clean, order)
        if i is None:
            look.append(f"{t['en']}：译文里没有单独出现“{t['zh']}”，没插括注")
            continue
        end = bk.after_quote(clean[i], at, t["zh"])
        if put[i].get(end, g) != g:
            bad.append(f"{i} “{t['zh']}”后面有两种括注：{put[i][end]}、{g}；术语表里留一条")
        put[i][end] = g
        if not t["en"][:1].isupper() and not akin(t["en"], bk.src[i]["text"]):
            look.append(f"{i} 原文里没有 {t['en']}，看“{t['zh']}”在这里是不是这个词；不是的，术语表写“不要”，改用 annotations.jsonl 插：{clean[i][max(0, at - 8):end + 8]}")
        if bk.src[i]["type"] not in B.BODY:
            look.append(f"{i} 括注落在{bk.src[i]['type']}里：{t['zh']}{g}")
    here = collections.defaultdict(list)
    for t, g in glossed:
        i, _ = bk.first_use(t, clean, order)
        # 括注里带着说明，清单里又给同一个词写了注，读者会连着看两遍
        if i and g.startswith(B.NOTE_PREFIXES):
            here[i].append((t, g))
    for i, after, text in notes:
        zh = clean[i]
        for t, g in here[i]:
            if text.startswith(B.NOTE_PREFIXES) and t["en"] in g and (t["en"] in text or t["zh"] in after):
                bad.append(f"{i} “{t['zh']}”在术语表和 annotations.jsonl 里各有一条注，会插两遍；留一条")
        if (n := zh.count(after)) != 1:
            bad.append(f"{i} “{after}”在译文里出现 {n} 次，要正好一次")
            continue
        end = zh.index(after) + len(after) - after.endswith("。")
        if end in put[i]:
            bad.append(f"{i} “{after}”后面已有{put[i][end]}；两条合成一条，写进术语表的 gloss_at_first，如“（{bk.note_label}：原文，说明）”")
        elif zh.startswith(B.NOTE_PREFIXES, end):
            bad.append(f"{i} “{after}”后面已有别的译者注；先在译文里删掉旧的")
        else:
            put[i][end] = text
            if text.startswith(B.NOTE_PREFIXES) and any(m.start() < end < m.end() for m in B.PAREN.finditer(zh)):
                look.append(f"{i} 译者注插进了作者自己的括号里，会套成两层；after 写到后括号为止：{after}")
    new = dict(now)
    for i, adds in put.items():
        zh = clean[i]
        for end, text in adds.items():
            if zh[end:end + 1] in ("·", "（", "》"):
                look.append(f"{i} 插在人名或书名中间，或紧挨别的括号：{zh[max(0, end - 12):end]}{text}{zh[end:end + 8]}")
        if len(adds) > CROWDED:
            look.append(f"{i} 一块里插了 {len(adds)} 处，读着碍眼，看能不能少几处")
        for end in sorted(adds, reverse=True):
            zh = zh[:end] + adds[end] + zh[end:]
        new[i] = zh
    # 只去掉了错位的括注、没有再插的块
    for i in order:
        if i not in put:
            new[i] = clean[i]
    return now, new, bad, look


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("--write", action="store_true")
    a = p.parse_args()
    bk = B.Book(a.book)
    now, new, bad, look = plan(bk)
    changed = [i for i in now if now[i] != new[i]]
    if not a.write:
        for i in changed:
            print(f"[{i}]\n现在：{now[i]}\n改成：{new[i]}\n")
    for title, xs in (("要看一眼", look), ("对不上", bad)):
        print(*(f"{title}：{x}" for x in xs), sep="\n") if xs else None
    if bad:
        print(f"有 {len(bad)} 条对不上，没有写", file=sys.stderr)
        sys.exit(1)
    if a.write:
        units = list(dict.fromkeys(bk.unit_of[i] for i in changed))
        if naked := [u for u in units if not bk.snapshots(u)]:
            B.die(f"{'、'.join(naked)} 没有快照；先 book.py snapshot")
        for u in units:
            path = bk.root / "translations" / f"{u}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            for b in data["blocks"]:
                if b["id"] in new:
                    b["zh"] = new[b["id"]]
            path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{'改了' if a.write else '要改'} {len(changed)} 块", file=sys.stderr)


if __name__ == "__main__":
    main()
