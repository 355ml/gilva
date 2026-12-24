#!/usr/bin/env python3
"""回读校验：从成品里抽出文字，逐块确认译文都在、次序没乱。只用标准库，只读。

用法: readback.py <书目录> <成品文件> [--pair]
成品可以是 .md .txt .html .xhtml .epub .docx。--pair：对照版，连原文一起查。

查：缺块、错位、成品里残留的字面 ** 和 &amp; 一类标记；HTML 和 EPUB 里排成 <table> 的表格，逐行比对每一栏，空格子也算。空白、强调标记、上标写法的差别不算。
成品比译文多出的文字（目录、署名、译者注等）列出开头，供你判断，不算错。
一段错位时，它和原位置之间的块也会一起报出来。
查不了：版式、目录跳转、图片、公式的显示效果，以及只有几个字的重复块是否张冠李戴。
Markdown 以外的格式里，公式常变成图片或公式对象：独立公式不查，只报数量；
行内公式、公式图片的占位记号（⟦编号⟧）和交叉引用跳过，只比对它们前后的文字。
整章挪了位置、章内次序没乱的，只列出来，不算错。DOCX 里的表格不逐栏比，要看图。

退出码: 0 全部对上；1 有缺块、错位或残留标记；2 用法或文件错误。
"""
import argparse, html, posixpath, re, sys, zipfile
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree as ET

import book as B

# 短于这个长度的块（如“小结”）会在别处偶然出现，要先用长块定位，再在两个长块之间找它
ANCHOR = 12
# 渲染后的行内公式最多占多少字符；放得太宽会跨到别的块去
GAP = 200


class Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.tables, self.cell = [], 0, [], False

    def handle_starttag(self, tag, attrs):
        self.skip += tag in ("script", "style", "head", "rt")
        if tag == "table":
            self.tables.append([])
        elif tag == "tr" and self.tables:
            self.tables[-1].append([])
        elif tag in ("td", "th") and self.tables and self.tables[-1]:
            self.tables[-1][-1].append("")
            self.cell = True

    def handle_endtag(self, tag):
        self.skip -= tag in ("script", "style", "head", "rt") and self.skip > 0
        self.cell = self.cell and tag not in ("td", "th")

    def handle_data(self, d):
        if not self.skip:
            self.out.append(d)
            if self.cell:
                self.tables[-1][-1][-1] += d


TABLES = []


def strip_html(s):
    t = Text()
    t.feed(s)
    TABLES.extend(t.tables)
    return "".join(t.out)


def rows_of(s):
    """表格块的各行各栏；没有竖线的行是表题，不算。"""
    return [[norm(x) for x in row.split("|")] for row in s.split("\n") if " | " in row]


def misaligned(texts):
    """排成表格后栏位对不上的块 [(编号, 说明)]。成品里找不到对应表格的不报，那是图片或别的排法。"""
    made, bad = [[[norm(c) for c in r] for r in t] for t in TABLES], []
    for i, s in texts.items():
        want = rows_of(s)
        head = {c for r in want for c in r if c}
        near = max(made, key=lambda t: len(head & {c for r in t for c in r}), default=[])
        if not want or len(head & {c for r in near for c in r}) < len(head) / 2:
            continue
        for r in want:
            got = next((x for x in near if x and x[0] == r[0]), None) or next((x for x in near if set(r) & set(x) - {""}), [])
            if got != r:
                n = next((k for k, (x, y) in enumerate(zip(r, got)) if x != y), min(len(r), len(got)))
                bad.append((i, f"“{r[0][:12]}”一行应有 {len(r)} 栏、成品 {len(got)} 栏，从第 {n + 1} 栏起对不上"))
    return bad


def extract(path):
    kind = path.suffix.lower()
    if kind in (".md", ".txt"):
        return path.read_text(encoding="utf-8")
    if kind in (".html", ".xhtml"):
        return strip_html(path.read_text(encoding="utf-8"))
    if kind not in (".epub", ".docx"):
        B.die(f"不认识 {kind}；可用 .md .txt .html .xhtml .epub .docx")
    try:
        z = zipfile.ZipFile(path)
        if kind == ".docx":
            parts = [n for n in ("word/document.xml", "word/footnotes.xml", "word/endnotes.xml") if n in z.namelist()]
            paras = (p for n in parts for p in ET.fromstring(z.read(n)).iter() if p.tag.endswith("main}p"))
            return "\n".join("".join("\n" if e.tag.endswith("main}br") else e.text or "" for e in p.iter()
                                     if e.tag.endswith(("main}t", "main}br"))) for p in paras)
        opf = next(e.get("full-path") for e in ET.fromstring(z.read("META-INF/container.xml")).iter() if e.tag.endswith("rootfile"))
        root = ET.fromstring(z.read(opf))
        href = {e.get("id"): e.get("href") for e in root.iter() if e.tag.endswith("}item")}
        spine = [href[e.get("idref")] for e in root.iter() if e.tag.endswith("}itemref")]
        return "\n".join(strip_html(z.read(posixpath.join(posixpath.dirname(opf), html.unescape(h))).decode("utf-8")) for h in spine)
    except (zipfile.BadZipFile, KeyError, StopIteration, ET.ParseError) as e:
        B.die(f"{path} 打不开或结构不对：{e!r}")


def norm(s):
    s = re.sub(r"</?(?:sup|sub|em|i|b|strong|a|span)\b[^>]*>", "", s)
    s = s.translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))
    return re.sub(r"[\s*\\​﻿]+", "", s)


# 原文 html 里有、text 里没有的注号，在这个位置留个记号；成品里有没有注号都认
MARK = "\ue000"


def with_notes(b):
    """带注号位置的原文；html 和 text 对不上的，仍用 text。"""
    h = re.sub(r"<sup[^>]*>(?:<[^>]+>|\s)*\d+(?:<[^>]+>|\s)*</sup>", MARK, b.get("html") or "")
    t = html.unescape(re.sub(r"<[^>]+>", "", h))
    return t if MARK in t and norm(t.replace(MARK, "")) == norm(html.unescape(b["text"])) else b["text"]


def pattern(s, exact):
    """一块文字的匹配式。渲染过的成品里，行内公式处允许是任何内容，链接只剩文字。"""
    if exact:
        return re.escape(norm(s))
    s = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", s)
    # 译文数据里写成 &lt; 的，成品里显示为 <
    bits = [norm(html.unescape(x.replace("`", ""))) for x in B.MATH.split(s)]
    return f".{{0,{GAP}}}?".join(re.escape(x).replace(re.escape(MARK), r"\d*") for x in bits if x)


def locate(blocks, text):
    """blocks 是 (编号, 文字长度, 匹配式)。返回 (缺块, 错位, 已对上的区间)。"""
    def find(pat, a=0, z=len(text)):
        rx = re.compile(pat, re.S)
        m = got = rx.search(text, a, z)
        # 开头的短语可能在前一块里也有，收紧到最靠后的起点
        while m:
            got, m = m, rx.search(text, m.start() + 1, got.end())
        return got and got.span()

    lost, moved, spans = [], [], {}

    def record(i, pat, a, z):
        at = find(pat, a, z)
        if at:
            spans[i] = at
            return at[1]
        (moved if find(pat) else lost).append(i)
        return a

    pos = 0
    for i, size, pat in blocks:
        if size >= ANCHOR:
            pos = record(i, pat, pos, len(text))
    ends, nxt = [], len(text)
    for i, _, _ in reversed(blocks):
        ends.append(nxt)
        nxt = spans[i][0] if i in spans else nxt
    pos = 0
    for (i, size, pat), end in zip(blocks, reversed(ends)):
        if i in spans:
            pos = spans[i][1]
        elif size < ANCHOR:
            pos = record(i, pat, pos, end)
    return lost, moved, spans


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("file")
    p.add_argument("--pair", action="store_true")
    a = p.parse_args()
    bk, path = B.Book(a.book), Path(a.file)
    if not path.exists():
        B.die(f"{path} 不存在")
    raw = extract(path)
    text, md = norm(raw), path.suffix.lower() in (".md", ".txt")
    ids = list(dict.fromkeys(i for _, us in bk.chapters for u in us for i in bk.units[u]))
    ids += [i for i in bk.src if i not in set(ids)]
    skip = {"image", "decoration", "anchor"} | (set() if md else {"formula"})
    formulas = 0 if md else sum(bk.src[i]["type"] == "formula" for i in ids)
    use = [i for i in ids if bk.src[i]["type"] not in skip]
    zh = {i: b.get("zh", "") for u in bk.units for i, b in bk.trans(u)[0].items()}

    def cells(i, s):
        """表格块用“ | ”分单元格，排成真正的表格后就没有这个符号了。"""
        return s if md or bk.src[i]["type"] != "table" else "\n".join(x.replace("|", " ") if " | " in x else x for x in s.split("\n"))

    def plain(i):
        s = cells(i, bk.src[i]["text"])
        return s if md else "\n".join(x for x in s.split("\n") if not x.startswith("```"))

    want = {"中文": {i: cells(i, zh.get(i, "")) if bk.src[i]["type"] in B.TRANSLATE else plain(i) for i in use}}
    if a.pair:
        want["原文"] = {i: cells(i, bk.src[i]["text"] if md else with_notes(bk.src[i])) for i in use if bk.src[i]["type"] in B.TRANSLATE}
    bad, covered = 0, []
    for lang, texts in want.items():
        # 原注常集中排在章末或书末，单独按自己的次序查
        for part in (False, True):
            blocks = [(i, len(norm(s if md else B.prose(s))), pattern(s, md or bk.src[i]["type"] == "code")) for i, s in texts.items()
                      if (bk.src[i]["type"] == "note") == part]
            empty = [i for i, _, _ in blocks if not norm(texts[i])]
            blocks = [b for b in blocks if b[2]]
            lost, moved, spans = locate(blocks, text)
            if moved:
                # 可能是有意把整章挪了位置：各章分开定位，章内次序都对就不算错
                again, chap = {}, {i: c for c, its in bk.chapter_ids.items() for i in its}
                for b in blocks:
                    again.setdefault(chap.get(b[0]), []).append(b)
                parts = {c: locate(bs, text) for c, bs in again.items()}
                whole = [c for c, bs in again.items() if c and not parts[c][1] and {b[0] for b in bs} & set(moved)]
                if whole:
                    print(f"{lang}整章挪了位置，章内次序没乱：{', '.join(whole)}{'（原注）' if part else ''}；是有意挪的就不用管")
                    for c in whole:
                        mine = {b[0] for b in again[c]}
                        moved = [i for i in moved if i not in mine]
                        lost = [i for i in lost if i not in mine] + parts[c][0]
                        spans.update(parts[c][2])
            covered += spans.values()
            for label, got in (("译文数据为空", empty), ("成品里找不到", lost), ("次序不对", moved)):
                bad += len(got)
                if got:
                    print(f"{lang}{label} {len(got)} 块：{', '.join(got[:20])}{' …' if len(got) > 20 else ''}")
    if not md:
        for lang, texts in want.items():
            off = misaligned({i: (zh.get(i, "") if lang == "中文" else bk.src[i]["text"]) for i in texts if bk.src[i]["type"] == "table"})
            bad += len(off)
            for i, why in off:
                print(f"{lang}表格错栏 {i}：{why}")
    marks = re.findall(r".{0,10}&(?:amp|lt|gt|nbsp|quot);.{0,10}", raw)
    if not md:
        code = {re.sub(r"\s", "", x) for i in use if bk.src[i]["type"] == "code" for x in plain(i).split("\n")}
        # 原文自己带星号的（如 bull***t）不是残留的标记
        own = "\n".join(s for texts in want.values() for s in texts.values())
        starred = {x for x in re.findall(r"\S*\*\*\S*", own)}
        raw = re.sub("|".join(map(re.escape, sorted(starred, key=len, reverse=True))) or r"(?!)", "", raw)
        marks += [m for x in raw.split("\n") if re.sub(r"\s", "", x) not in code for m in re.findall(r".{0,10}\*\*.{0,10}", x)]
    bad += len(marks)
    for m in marks[:10]:
        print(f"残留的字面标记：{m!r}")
    extra, pos = [], 0
    for x, y in sorted(covered) + [(len(text), len(text))]:
        if x - pos >= 4:
            extra.append(text[pos:x])
        pos = max(pos, y)
    if extra:
        print(f"成品里多出的文字 {len(extra)} 处，请判断是否该有：")
        for s in extra[:15]:
            print(f"  {s[:60]}{'…' if len(s) > 60 else ''}（{len(s)} 字）")
    if formulas:
        print(f"独立公式 {formulas} 个，没有查，要看渲染效果")
    print(f"{path.name}：共查 {sum(map(len, want.values()))} 块，问题 {bad} 处", file=sys.stderr)
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
