#!/usr/bin/env python3
"""成对比较：同一段原文的两种译法逐块并排，隐去哪份是哪份，判完再揭晓。只用标准库。

用法: pair.py make --a <书目录>... --b <书目录>... --out <目录> [--unit 单元...] [--ids 块编号...] [--per N] [--seed N] [--min-words N] [--no-source]
      pair.py score <目录> [--answers 文件]
      pair.py agree <答案文件> <另一份答案文件>

make   a 是不带改动的几次翻译，b 是带改动的几次，都是同一本样本书的副本，各自译到翻译这一步。
       按给出的次序一一配对，每对出一组题。输出三个文件：
         sheet.md      题目：原文、左、右。只把这一份交给判定者
         answers.json  答卷：每题填“左”“右”或“平”
         key.json      答案：每题哪边是 b。判完之前别给判定者看
       两份译文一样的块、标题、原文不足 --min-words 个词（默认 15）的块不出题。
       --unit 只比这几个单元（默认全书）。--ids 只比这几块：改动只影响得到少数块时，事先定下看哪几块。
       --per 每对最多出几题（默认全出），用 --seed 定下抽哪些、左右怎么排。
score  按 key.json 揭晓，报每对里 b 胜、负、平各几题，并按采用条件给结论：
       每对都是胜多于负，且合计的胜数至少是负数的两倍。
agree  两份答卷有多少题判得一样。用来校另一家模型当判定者准不准：先由人判一份，
       一致的不到八成，那个判定者就不能用。

判定者不能是译这些稿子的模型。答卷可以由人填，也可以交给另一家的模型填。

退出码: 0 正常；1 还有题没判；2 用法或文件错误。
"""
import argparse, json, random, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "skills/gilva/scripts"))
import book as B

SIDE = {"左": "左", "右": "右", "平": "平", "l": "左", "r": "右", "=": "平", "left": "左", "right": "右", "tie": "平"}


def texts(root):
    bk = B.Book(root)
    zh = {i: b.get("zh", "") for u in bk.units for i, b in bk.trans(u)[0].items()}
    return bk, zh


def cmd_make(a):
    if len(a.a) != len(a.b):
        B.die(f"--a 给了 {len(a.a)} 个目录，--b 给了 {len(a.b)} 个，要一样多")
    out, rng = Path(a.out), random.Random(a.seed)
    out.mkdir(parents=True, exist_ok=True)
    sheet, key, same = ["# 成对比较", "", a.ask, ""], [], 0
    for n, (ra, rb) in enumerate(zip(a.a, a.b), 1):
        bk, za = texts(ra)
        _, zb = texts(rb)
        ids = [i for _, us in bk.chapters for u in us if not a.unit or u in a.unit for i in bk.units[u]
               if bk.src[i]["type"] in B.TRANSLATE - {"heading"} and B.words(bk.src[i]["text"]) >= a.min_words
               and (not a.ids or i in a.ids)]
        lost = [i for i in ids if not za.get(i) or not zb.get(i)]
        if lost:
            B.die(f"第 {n} 对有块没译：{', '.join(lost[:10])}（{ra} 或 {rb}）")
        diff = [i for i in ids if za[i].strip() != zb[i].strip()]
        same += len(ids) - len(diff)
        picked = set(rng.sample(diff, a.per)) if a.per and a.per < len(diff) else set(diff)
        for i in (i for i in diff if i in picked):
            q, b_left = len(key) + 1, rng.random() < 0.5
            left, right = (zb[i], za[i]) if b_left else (za[i], zb[i])
            sheet += [f"## 第 {q} 题", ""] + ([] if a.no_source else [f"原文：{bk.src[i]['text']}", ""]) + [f"**左**：{left}", "", f"**右**：{right}", ""]
            key.append({"q": q, "pair": n, "id": i, "b": "左" if b_left else "右", "run_a": str(ra), "run_b": str(rb)})
    if not key:
        B.die("没有可出的题：两种译法逐块相同，或者块都太短")
    (out / "sheet.md").write_text("\n".join(sheet), encoding="utf-8")
    (out / "key.json").write_text(json.dumps(key, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "answers.json").write_text(json.dumps({str(k["q"]): "" for k in key}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{len(a.a)} 对，共 {len(key)} 题；另有 {same} 块两份译文一样，没有出题。题目在 {out / 'sheet.md'}，答卷填 {out / 'answers.json'}")
    return 0


def answers(path):
    got = B.load(Path(path))
    if not isinstance(got, dict):
        B.die(f"{path} 应是 题号: 答案 的对象")
    bad = [q for q, v in got.items() if v and str(v).strip().lower() not in SIDE]
    if bad:
        B.die(f"{path} 第 {'、'.join(bad[:10])} 题的答案认不出，可用：左、右、平")
    return {str(q): SIDE.get(str(v).strip().lower(), "") for q, v in got.items()}


def cmd_score(a):
    root = Path(a.dir)
    key, got = B.load(root / "key.json"), answers(a.answers or root / "answers.json")
    if not key:
        B.die(f"{root} 里没有 key.json")
    todo = [k["q"] for k in key if not got.get(str(k["q"]))]
    pairs, lines = sorted({k["pair"] for k in key}), []
    total = {"胜": 0, "负": 0, "平": 0}
    for n in pairs:
        c = {"胜": 0, "负": 0, "平": 0}
        for k in key:
            v = got.get(str(k["q"]))
            if k["pair"] == n and v:
                c["平" if v == "平" else "胜" if v == k["b"] else "负"] += 1
        for x in c:
            total[x] += c[x]
        lines.append((n, c))
        print(f"第 {n} 对：b 胜 {c['胜']}，负 {c['负']}，平 {c['平']}")
    print(f"合计：b 胜 {total['胜']}，负 {total['负']}，平 {total['平']}")
    if todo:
        print(f"还有 {len(todo)} 题没判：{', '.join(map(str, todo[:20]))}")
        return 1
    ok = all(c["胜"] > c["负"] for _, c in lines) and total["胜"] >= 2 * total["负"] and total["胜"] > 0
    print("结论：达到采用条件（每对都胜多于负，合计胜数不少于负数的两倍）" if ok else "结论：没有达到采用条件")
    return 0


def cmd_agree(a):
    x, y = answers(a.one), answers(a.other)
    both = [q for q in x if x[q] and y.get(q)]
    if not both:
        B.die("两份答卷没有都判了的题")
    hit = sum(x[q] == y[q] for q in both)
    print(f"都判了的 {len(both)} 题里，一致 {hit} 题（{hit / len(both):.0%}）")
    print("不一致的题：" + ("、".join(q for q in both if x[q] != y[q]) or "无"))
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="command", required=True)
    m = sub.add_parser("make")
    m.add_argument("--a", nargs="+", required=True)
    m.add_argument("--b", nargs="+", required=True)
    m.add_argument("--out", required=True)
    m.add_argument("--per", type=int)
    m.add_argument("--unit", nargs="+")
    m.add_argument("--ids", nargs="+")
    m.add_argument("--seed", type=int, default=1)
    m.add_argument("--min-words", type=int, default=15)
    m.add_argument("--no-source", action="store_true")
    m.add_argument("--ask", default="每题是同一段原文的两种译法。只看和这次要比的方面，在答卷里填：左（左边好）、右（右边好）、平（差不多）。")
    s = sub.add_parser("score")
    s.add_argument("dir")
    s.add_argument("--answers")
    g = sub.add_parser("agree")
    g.add_argument("one")
    g.add_argument("other")
    a = p.parse_args()
    sys.exit({"make": cmd_make, "score": cmd_score, "agree": cmd_agree}[a.command](a))


if __name__ == "__main__":
    main()
