#!/usr/bin/env python3
"""把审校、冷读和机械检查的结果与植入清单比对，算检出率和误报。只用标准库，不写被测目录。

用法: measure.py <干净的书目录> <植入清单.json> <跑过审校的副本>... [--known FILE] [--label 说明] [--out FILE]

副本是 seed.py 生成、再由审校子代理写进了 reviews/ 的目录。给几个副本就逐个算，最后列出各项的最低、平均、最高。

怎样算命中：一条意见或冷读标记，和某条植入在同一块，并且它引的中文片段与植入的片段有重叠，
或者它引的原文片段与植入对应的原文片段有重叠。类别对不对另外统计，不影响命中。

没命中任何植入的意见不一定是误报，干净译文里也可能有真问题。经人对照原文判定成立的，
写进 --known 的文件（每条：id、zh 或 en 片段、what），以后不算误报。其余的才算误报，全部列在输出里供判定。
冷读标的是读者停下来的地方，没对上植入的标记只计数，不算误报。

前后不一这类错误，审校可能报在没改动的另一处。植入清单里给这条加 also（数组，每项 id 加 zh 或 en 片段），
报在那些地方的也算命中。

--out 把全部结果写成 JSON。退出码: 0 正常；2 用法或文件错误。
"""
import argparse, collections, datetime, json, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent.parent / "skills/gilva/scripts"))
sys.dont_write_bytecode = True
import book as B
import seed as S


def spans(text, piece):
    """piece 在 text 里每次出现的 (起, 止)。"""
    out, at = [], text.find(piece) if piece else -1
    while at >= 0:
        out.append((at, at + len(piece)))
        at = text.find(piece, at + 1)
    return out


def overlap(text, a, b):
    return any(x1 < y2 and y1 < x2 for x1, x2 in spans(text, a) for y1, y2 in spans(text, b))


def touches(item, where, zh, en, zh_piece, en_piece):
    """意见 item 和某个片段是不是说的同一处。"""
    if item["id"] != where:
        return False
    return overlap(zh, item.get("zh_quote") or "", zh_piece or "") or overlap(en, item.get("en_quote") or "", en_piece or "")


def collect(bk):
    """副本里的全部意见和冷读标记，每条带来源和核验的最终结论。"""
    items = []
    for u in bk.units:
        v1, v2 = ({v["fid"]: v["verdict"] for v in bk.review(u, n)} for n in ("verdicts", "verdicts2"))
        for layer in "AB":
            for r in bk.review(u, layer):
                for f in r.get("findings", []):
                    v = v1.get(f["fid"])
                    items.append({**f, "id": r["id"], "by": layer, "verdict": v2.get(f["fid"], v) if v == "存疑" else v})
    for ch, _ in bk.chapters:
        for m in (bk.coldread(ch) or {}).get("marks", []):
            items.append({**m, "fid": m["mid"], "by": "冷读", "verdict": None})
    return items


def checked(clean, seeds, zh, src):
    """机械检查能报出哪些植入：每条单独植入干净译文，看它所在的块有没有多出报警。与哪次运行无关。"""
    out = set()
    for s in seeds:
        unit = clean.unit_of[s["id"]]
        block = clean.trans(unit)[0][s["id"]]
        before = {(i, c, x) for i, c, x in B.alarms(clean, unit) if i == s["id"]}
        keep, block["zh"] = block["zh"], S.apply({s["id"]: zh[s["id"]]}, src, [{**s, "also": []}])[s["id"]]
        if {(i, c, x) for i, c, x in B.alarms(clean, unit) if i == s["id"]} - before:
            out.add(s["sid"])
        block["zh"] = keep
    return out


def rate(n, d):
    return round(n / d, 3) if d else None


def measure(seeds, zh, src, known, by_check, run):
    bk = B.Book(run)
    items = collect(bk)
    rows = []
    for s in seeds:
        hit = [x for x in items if touches(x, s["id"], zh[s["id"]], src[s["id"]], s.get("zh_mark") or s["zh_seeded"], s["en"])
               or any(touches(x, o["id"], zh[o["id"]], src[o["id"]], o.get("zh"), o.get("en")) for o in s.get("also", []))]
        for x in hit:
            x.setdefault("hits", []).append(s["sid"])
        review = [x for x in hit if x["by"] in "AB"]
        rows.append({"sid": s["sid"], "id": s["id"], "type": s["type"], "category": s["category"], "severity": s["severity"],
                     "by": sorted({x["by"] for x in hit}), "fids": [x["fid"] for x in hit],
                     "category_right": any(x.get("category") == s["category"] for x in review) if review else None,
                     "kept": (any(x["verdict"] == "成立" for x in review) or any(x["by"] == "冷读" for x in hit)) if hit else False,
                     "killed": bool(review) and all(x["verdict"] == "不成立" for x in review),
                     "judged": any(x["verdict"] for x in review), "check": s["sid"] in by_check})
    stray = [x for x in items if not x.get("hits")]
    for x in stray:
        x["known"] = any(touches(x, k["id"], zh[k["id"]], src[k["id"]], k.get("zh"), k.get("en")) for k in known)
    false = [x for x in stray if not x["known"]]
    words = sum(B.words(bk.src[i]["text"]) for u in bk.units for i in bk.need(u))

    def recall(pick=lambda r: True, got=lambda r: r["by"]):
        chosen = [r for r in rows if pick(r)]
        return {"n": len(chosen), "hit": sum(bool(got(r)) for r in chosen), "rate": rate(sum(bool(got(r)) for r in chosen), len(chosen))}

    by_review = [r for r in rows if set(r["by"]) & set("AB")]
    judged = [r for r in by_review if r["judged"]]
    false_review = [x for x in false if x["by"] in "AB"]
    false_judged = [x for x in false_review if x["verdict"]]
    return {
        "run": str(run), "words": words, "seeds": len(rows),
        "检出率": {
            "全部": recall(), "P1、P2": recall(lambda r: r["severity"] in ("P1", "P2")),
            "经核验后仍成立": recall(got=lambda r: r["kept"]),
            "按来源": {k: recall(got=lambda r, k=k: k in r["by"]) for k in ("A", "B", "冷读")},
            "机械检查": recall(got=lambda r: r["check"]),
            "按类型": {t: recall(lambda r, t=t: r["type"] == t) for t in dict.fromkeys(r["type"] for r in rows)},
            "按类别": {c: recall(lambda r, c=c: r["category"] == c) for c in sorted({r["category"] for r in rows})},
        },
        "类别归对": {"n": len(by_review), "hit": sum(bool(r["category_right"]) for r in by_review),
                     "rate": rate(sum(bool(r["category_right"]) for r in by_review), len(by_review))},
        "误报": {"审校": len(false_review), "审校每千词": round(len(false_review) / words * 1000, 2) if words else None,
                 "冷读": sum(x["by"] == "冷读" for x in false), "已知真问题": sum(x["known"] for x in stray)},
        "核验": {"误杀": {"n": len(judged), "hit": sum(r["killed"] for r in judged), "rate": rate(sum(r["killed"] for r in judged), len(judged))},
                 "拦截": {"n": len(false_judged), "hit": sum(x["verdict"] == "不成立" for x in false_judged),
                          "rate": rate(sum(x["verdict"] == "不成立" for x in false_judged), len(false_judged))}},
        "没检出": [{k: r[k] for k in ("sid", "id", "type", "category", "severity")} for r in rows if not r["by"]],
        "植入明细": rows,
        "待判定": [{k: x.get(k) for k in ("fid", "id", "by", "category", "severity", "verdict", "zh_quote", "en_quote", "problem", "note", "type")
                    if x.get(k) is not None} for x in false],
    }


def show(r):
    d = r["检出率"]
    pct = lambda x: "—" if x["rate"] is None else f"{x['rate']:.0%}（{x['hit']}/{x['n']}）"
    print(f"\n{r['run']}：植入 {r['seeds']} 处，原文 {r['words']} 词")
    print(f"  检出率 {pct(d['全部'])}；P1、P2 {pct(d['P1、P2'])}；经核验后仍成立 {pct(d['经核验后仍成立'])}")
    print("  按来源：" + "，".join(f"{k} {pct(v)}" for k, v in {**d["按来源"], "机械检查": d["机械检查"]}.items()))
    print("  按类型：" + "，".join(f"{k} {v['hit']}/{v['n']}" for k, v in d["按类型"].items()))
    print(f"  类别归对 {pct(r['类别归对'])}")
    m = r["误报"]
    print(f"  误报：审校 {m['审校']} 条（每千词 {m['审校每千词']}），另有 {m['已知真问题']} 条是已知的真问题；冷读有 {m['冷读']} 条标记没对上植入（读者的停顿，不算误报）")
    print(f"  核验：误杀 {pct(r['核验']['误杀'])}，拦截 {pct(r['核验']['拦截'])}")
    if r["没检出"]:
        print("  没检出：" + "，".join(f"{x['sid']}（{x['type']}）" for x in r["没检出"]))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("seeds")
    p.add_argument("runs", nargs="+")
    p.add_argument("--known")
    p.add_argument("--label", default="")
    p.add_argument("--out")
    a = p.parse_args()
    seeds = S.load_seeds(a.seeds)
    src = S.source_text(a.book)
    zh = S.apply(S.clean_text(a.book), src, seeds)
    known = S.read(a.known) if a.known and Path(a.known).exists() else []
    for k in known:
        if k.get("id") not in zh or not (k.get("zh") or k.get("en")):
            S.die(f"{a.known} 里有一条缺 id，或 zh、en 都没写：{k}")
    by_check = checked(B.Book(a.book), seeds, S.clean_text(a.book), src)
    results = [measure(seeds, zh, src, known, by_check, Path(r)) for r in a.runs]
    for r in results:
        show(r)
    if len(results) > 1:
        print(f"\n{len(results)} 次合计（最低 / 平均 / 最高）")
        for name, get in (("检出率", lambda r: r["检出率"]["全部"]["rate"]), ("P1、P2 检出率", lambda r: r["检出率"]["P1、P2"]["rate"]),
                          ("经核验后仍成立", lambda r: r["检出率"]["经核验后仍成立"]["rate"]),
                          ("审校误报每千词", lambda r: r["误报"]["审校每千词"]), ("核验误杀率", lambda r: r["核验"]["误杀"]["rate"]),
                          ("核验拦截率", lambda r: r["核验"]["拦截"]["rate"])):
            v = [get(r) for r in results if get(r) is not None]
            if v:
                print(f"  {name}：{min(v):.2f} / {sum(v) / len(v):.2f} / {max(v):.2f}")
        tally = collections.Counter(x["sid"] for r in results for x in r["没检出"])
        if tally:
            print("  每次都没检出：" + ("，".join(s for s, n in tally.items() if n == len(results)) or "无"))
    if a.out:
        Path(a.out).write_text(json.dumps({"label": a.label, "date": datetime.date.today().isoformat(), "seeds_file": Path(a.seeds).name,
                                           "runs": results}, ensure_ascii=False, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
