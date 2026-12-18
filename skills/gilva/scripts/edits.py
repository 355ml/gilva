#!/usr/bin/env python3
"""用户交付后的改动：比对用户改过的稿子和交付时的译文，记下改了哪些块，再统计。只用标准库。

用法: edits.py <书目录> <用户改过的稿子> [--version 交付版本]   比对，新发现的改动追加到 user_edits.jsonl
      edits.py <书目录>                                          统计 user_edits.jsonl

稿子可以是 .md .txt .html .xhtml .epub .docx，要和交付物是同一种版式（纯中文版）。
比对只看要译的块：在稿子里原样找不到的块算被改过，它前后两个没改的块之间的文字算改后的样子。
连着改了几块、又分不清各块边界的，合成一条记录。空白、强调标记的差别不算改动。
挪了位置的块、用户另加的整段文字只报数量，不记录，请你对照稿子看。

记下的每条改动由你归类（formats.md C.3）：kind 填“译文问题”“用户偏好”或“其他”，
判为译文问题的再填 category 和 severity。统计只数归了类的。

统计给出：改动条数、其中的译文问题、每千英文词的译文问题数、各类别和严重度的分布，
以及有多少译文问题落在审校没提过成立意见的块上（这是审校和冷读漏掉的）。
比对不改译文数据；用户的改动要不要写回译文，照 delivery.md 交付后一节办。

退出码: 0 正常；1 有改动还没归类；2 用法或文件错误。
"""
import argparse, datetime, json, re, sys
from pathlib import Path

import book as B
import readback as R

KIND = {"译文问题", "用户偏好", "其他"}
DROP = re.compile(r"[\s*\\​﻿]")


def flat(raw):
    """去掉行内标记后的原文，和它压掉空白后的样子；idx[k] 是压缩文本第 k 个字在原文里的位置。"""
    raw = re.sub(r"</?(?:sup|sub|em|i|b|strong|a|span)\b[^>]*>", "", raw).translate(str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789"))
    idx = [k for k, c in enumerate(raw) if not DROP.match(c)]
    return raw, "".join(raw[k] for k in idx), idx


def compare(bk, path):
    md = path.suffix.lower() in (".md", ".txt")
    raw, text, idx = flat(R.extract(path))
    ids = [i for _, us in bk.chapters for u in us for i in bk.units[u] if bk.src[i]["type"] in B.TRANSLATE]
    zh = {i: b.get("zh", "") for u in bk.units for i, b in bk.trans(u)[0].items()}
    blocks = [(i, len(R.norm(zh.get(i, "") if md else B.prose(zh.get(i, "")))), R.pattern(zh.get(i, ""), md)) for i in ids]
    lost, moved, spans = R.locate([b for b in blocks if b[2]], text)
    piece = lambda a, z: raw[idx[a]:idx[z - 1] + 1].strip() if z > a else ""
    found, extra, run, pos = [], 0, [], 0
    for i in ids + [None]:
        if i in lost:
            run.append(i)
            continue
        if i is not None and i not in spans:
            continue
        end = spans[i][0] if i else len(text)
        after = piece(pos, end)
        if run:
            lines = [x.strip() for x in after.split("\n") if x.strip()]
            if len(lines) == len(run):
                found += [{"ids": [j], "before": zh[j], "after": s} for j, s in zip(run, lines)]
            else:
                found.append({"ids": run, "before": "\n".join(zh[j] for j in run), "after": after})
        elif end - pos >= 4:
            extra += 1
        run, pos = [], spans[i][1] if i else end
    return found, moved, extra


def cmd_compare(bk, a):
    path, log = Path(a.file), Path(a.book) / "user_edits.jsonl"
    if not path.exists():
        B.die(f"{path} 不存在")
    found, moved, extra = compare(bk, path)
    old = B.rows(log)
    seen = {(tuple(x.get("ids", [])), x.get("after")) for x in old}
    new = [{**x, "version": a.version or "", "date": datetime.date.today().isoformat(), "kind": "", "category": "", "severity": "", "reason": ""}
           for x in found if (tuple(x["ids"]), x["after"]) not in seen]
    if new:
        with log.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(x, ensure_ascii=False) + "\n" for x in new)
    print(f"{path.name}：改过 {len(found)} 处，新记下 {len(new)} 条，写在 {log}")
    for x in new[:20]:
        print(f"  {'、'.join(x['ids'])}：{x['after'][:40] or '（删掉了）'}{'…' if len(x['after']) > 40 else ''}")
    if moved:
        print(f"挪了位置的块 {len(moved)} 个，没有记录：{', '.join(moved[:10])}")
    if extra:
        print(f"用户另加的文字 {extra} 处，没有记录，请对照稿子看")
    return 0


def cmd_stats(bk, a):
    log = Path(a.book) / "user_edits.jsonl"
    items = B.verify(log, B.rows(log), ["ids", "before", "after"], {"kind": KIND | {""}, "category": B.CATEGORY | {""}, "severity": set(B.WEIGHT) | {""}})
    if not items:
        print("user_edits.jsonl 里还没有记录")
        return 0
    todo = [x for x in items if not x.get("kind")]
    bad = [x for x in items if x.get("kind") == "译文问题"]
    half = [x for x in bad if not (x.get("category") and x.get("severity"))]
    if half:
        B.die(f"{log}：判为译文问题的要填 category 和 severity，缺的有 {'、'.join(x['ids'][0] for x in half[:10])}")
    words = sum(B.words(bk.src[i]["text"]) for u in bk.units for i in bk.units[u] if bk.src[i]["type"] in B.TRANSLATE)
    count = lambda key, src: "，".join(f"{k} {n}" for k, n in sorted(((k, sum(x.get(key) == k for x in src)) for k in {x.get(key) for x in src}), key=lambda p: (-p[1], p[0])))
    print(f"用户改动 {len(items)} 条（{count('kind', [x for x in items if x.get('kind')]) or '都还没归类'}）；全书英文 {words} 词")
    if bad:
        flagged = set()
        for u in bk.units:
            v1, v2 = ({v["fid"]: v["verdict"] for v in bk.review(u, n)} for n in ("verdicts", "verdicts2"))
            for layer in "AB":
                for r in bk.review(u, layer):
                    # 精简流程没有核验，有意见就算提过
                    if any((v2.get(f["fid"]) or v1.get(f["fid"]) or "成立") == "成立" for f in r.get("findings", [])):
                        flagged.add(r["id"])
        missed = [x for x in bad if not flagged & set(x["ids"])]
        print(f"译文问题 {len(bad)} 条，每千英文词 {len(bad) / words * 1000:.2f} 条；严重度：{count('severity', bad)}")
        print(f"  类别：{count('category', bad)}")
        mqm = [{"m": B.MQM.get(x["category"]) or "不计"} for x in bad]
        print(f"  MQM 维度：{count('m', mqm)}")
        print(f"  落在审校没提过成立意见的块上：{len(missed)} 条{'（' + '、'.join(x['ids'][0] for x in missed[:10]) + '）' if missed else ''}")
    if todo:
        print(f"还没归类 {len(todo)} 条：{'、'.join(x['ids'][0] for x in todo[:10])}")
    return 1 if todo else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("file", nargs="?")
    p.add_argument("--version")
    a = p.parse_args()
    bk = B.Book(a.book)
    sys.exit(cmd_compare(bk, a) if a.file else cmd_stats(bk, a))


if __name__ == "__main__":
    main()
