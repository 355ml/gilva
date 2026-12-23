#!/usr/bin/env python3
"""生成子代理的提示词和它要读的稿子，写进书目录的 work/。只用标准库。

用法: prompt.py <书目录> --card E.2 --unit ch03-r1
      prompt.py <书目录> --card E.6 --unit ch03-r1 --since 1
      prompt.py <书目录> --card E.7 --chapter ch03

任务卡
  E.1 翻译  E.2 忠实度审校  E.3 可读性审校  E.4 核验  E.4b 第二次核验  E.4c 驳回复判
  E.5 修订和冷读回查（要处理的意见和标记自动挑出）  E.6 修订后抽查  E.6b “无问题”块复审
  E.6c 统稿后抽查（不给 --unit 就抽全书；与各单元最近的快照比）
  E.7 冷读（用 --chapter；前文提要取自前面各章的冷读记录）

选项
  --with FILE...   额外给子代理看的文件，如还没回写进守则的 decisions.md、rulings.md。E.7 不接受。
                   E.6、E.6b 附 rulings.md 时，自动略去只管别的章的裁定
  --since N        E.6 与哪个快照比
  --seed N         E.6、E.6b、E.6c 抽样的随机种子

标准输出是提示词文件的路径。派子代理时只需说：“读 <路径>，照它做。”
退出码: 0 正常；2 用法或文件错误，或这一步还没有可派的任务。
"""
import argparse, contextlib, io, json, re, sys
from pathlib import Path
from types import SimpleNamespace

import book as B

SKILL = Path(__file__).resolve().parent.parent
# 译者看得到的上下文：前后各几块，够接上语气和指代
CONTEXT = 5


def template(path, card):
    text = path.read_text(encoding="utf-8")
    if card:
        text = text.split(f"\n## {card}\n", 1)[1]
    return re.search(r"```text\n(.*?)\n```", text, re.S)[1]


def quiet(fn, *args, **opts):
    """调用 book.py 的命令，收下它的标准输出。提示性的标准错误不转出；出错退出时要转出，不然看不到原因。"""
    buf, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err):
            fn(*args, SimpleNamespace(**{**dict(unit=None, ids=None, since=None, seed=None, as_=None, kind=None), **opts}))
    except SystemExit:
        print(err.getvalue(), end="", file=sys.stderr)
        raise
    return buf.getvalue()


def positioning(bk):
    f = bk.root / "本书守则.md"
    m = re.search(r"^## 定位[^\n]*\n(.*?)(?=^#|\Z)", f.read_text(encoding="utf-8") if f.exists() else "", re.S | re.M)
    if not m or not m[1].strip():
        B.die(f"{f} 里没有“## 定位”一节；这张卡要把书籍定位写进提示词")
    return m[1].strip()


def source_sheet(bk, unit):
    ids = bk.units[unit]
    order = [i for _, us in bk.chapters for u in us for i in bk.units[u]]
    a, z = order.index(ids[0]), order.index(ids[-1])

    def show(i):
        b = bk.src[i]
        tag = "" if b["type"] in B.TRANSLATE else "，不译"
        return f"[{i}] {b['type']}{tag}\n{b.get('prefix', '')}{b.get('text', '')}\n"

    out = ["# 前文（只供衔接，不译）\n"]
    for i in order[max(0, a - CONTEXT):a]:
        zh = bk.trans(bk.unit_of[i])[0].get(i, {}).get("zh")
        out += [show(i)] + ([f"译文：{zh}\n"] if zh else [])
    out += ["# 本单元\n"] + [show(i) for i in order[a:z + 1] if i in set(ids)]
    out += ["# 后文（只供衔接，不译）\n"] + [show(i) for i in order[z + 1:z + 1 + CONTEXT]]
    return "\n".join(out)


def chapters_named(text):
    """文字里点名的章号：“第 7—9 章”“第 5、6 章”“ch04”“ch04-b0012”。"""
    got = {int(n) for n in re.findall(r"\bch(\d+)", text)}
    for x in re.findall(r"第\s*(\d[\d\s、，,和至到～~—–-]*)章", text):
        for part in re.split(r"[、，,和]", x):
            ends = [int(n) for n in re.findall(r"\d+", part)]
            if ends:
                got |= set(range(ends[0], ends[-1] + 1))
    return got


def rulings_for(path, chapter):
    """去掉只管别的章的裁定。一条裁定从顶格的“- ”起；只看冒号前点了哪些章，拿不准的都留下。"""
    m = re.search(r"(\d+)$", chapter)
    if not m:
        return None
    parts = re.split(r"(?m)^(?=- )", path.read_text(encoding="utf-8"))
    keep = []
    for x in parts:
        named = chapters_named(re.split(r"[：:]", x.split("\n")[0])[0])
        if not x.startswith("- ") or "全书" in x or not named or int(m[1]) in named:
            keep.append(x)
    if len(keep) == len(parts):
        return None
    return f"（只摘了通用的和本章的裁定，略去 {len(parts) - len(keep)} 条只管别的章的；全文在 {path}）\n\n" + "".join(keep)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("--card", required=True, choices=["E.1", "E.2", "E.3", "E.4", "E.4b", "E.4c", "E.5", "E.6", "E.6b", "E.6c", "E.7"])
    p.add_argument("--unit")
    p.add_argument("--chapter")
    p.add_argument("--with", dest="extra", nargs="+", default=[])
    p.add_argument("--since", type=int)
    p.add_argument("--seed", type=int)
    a = p.parse_args()
    bk = B.Book(Path(a.book).resolve())
    work = bk.root / "work"
    (work / "prompts").mkdir(parents=True, exist_ok=True)

    def save(name, text):
        (work / name).write_text(text, encoding="utf-8")
        return str(work / name)

    def finish(name, text, fill):
        for k, v in fill.items():
            text = text.replace(f"<{k}>", str(v))
        print(save(f"prompts/{name}.md", text + "\n"))

    if a.card == "E.7":
        chapters = dict(bk.chapters)
        if a.chapter not in chapters or a.extra:
            p.error(f"E.7 需要 --chapter，可用值：{', '.join(chapters)}；冷读不附其他材料")
        before = []
        for ch, _ in bk.chapters[:list(chapters).index(a.chapter)]:
            got = [s["reader_summary"] for s in (bk.coldread(ch) or {}).get("summaries", [])]
            before.append(f"{ch}：{' '.join(got)}" if got else f"{ch}：（还没有冷读记录）")
        sheet = save(f"{a.chapter}.zh.md", quiet(B.cmd_export, bk, unit=chapters[a.chapter], as_="zh"))
        finish(f"{a.chapter}.E.7", template(SKILL / "references/cold-read-prompt.md", None), {
            "书籍定位，写明书的类型和目标读者": positioning(bk), "前文提要": "\n".join(before) or "这是第一章，没有前文。",
            "第 <N> 章": a.chapter, "N": a.chapter, "本章中文稿，每块带块编号": f"在 {sheet}，方括号里是块编号",
            "输出文件路径": bk.root / "reviews" / f"{a.chapter}.coldread.json"})
        return

    if a.card == "E.6c":
        units = bk.pick([a.unit] if a.unit else None)
        left = len(bk.pending()) + sum(x.startswith("候选") for u in bk.units for x in bk.unsettled(u))
        if left:
            B.die(f"全书还有 {left} 条译名没定稿，不能统稿；用 book.py terms {a.book} --pending 列出，定稿后再来")
        ids = quiet(B.cmd_sample, bk, unit=units, kind="final", seed=a.seed).split()
        if not ids:
            B.die("译文和最近的快照相同，没有统稿改动可抽查")
        n = 1 + max([int(m[1]) for f in (bk.root / "reviews").glob("final.spotcheck.*.json")
                     if (m := re.search(r"\.(\d+)\.json$", f.name))], default=0)
        sheet = "".join(quiet(B.cmd_export, bk, unit=[u], as_="pair", since=bk.snapshots(u)[-1][0], ids=mine)
                        for u in units if (mine := [i for i in ids if bk.unit_of[i] == u]))
        src = SKILL / "assets/prompts.md"
        finish(f"final.E.6c.{n}", template(src, "E.6c") + "\n\n" + template(src, "共用"), {
            "对照稿": save(f"final.E.6c.{n}.pair.md", sheet), "抽中块": json.dumps(ids), "次数": n, "书目录": bk.root,
            "哈希": json.dumps({u: bk.unit_hash(u) for u in units}), "审校规则": SKILL / "references/review-rules.md",
            "格式文件": SKILL / "references/formats.md", "守则": bk.root / "本书守则.md", "术语表": bk.root / "glossary.json",
            "补充材料": "\n".join(f"- 另外读：{Path(x).resolve()}" for x in a.extra)})
        return

    if not a.unit:
        p.error(f"{a.card} 需要 --unit")
    u = bk.pick([a.unit])[0]
    tr, found = bk.trans(u)[0], {**bk.findings(u), **bk.spot_findings(u)}
    if a.card != "E.1" and not tr:
        B.die(f"{u} 还没有译文，先做 E.1")
    if a.card in ("E.2", "E.3") and (names := bk.unsettled(u)):
        B.die(f"{u} 还有 {len(names)} 条译名没定稿，不能送审：{'；'.join(names[:5])}{' …' if len(names) > 5 else ''}")
    for x in a.extra:
        if not Path(x).exists():
            B.die(f"{x} 不存在")
    more = [Path(x).resolve() for x in a.extra]
    if a.card in ("E.6", "E.6b"):
        # 抽查只看几块，不必读全书的裁定
        ch = next(c for c, us in bk.chapters if u in us)
        for k, x in enumerate(more):
            if x == (bk.root / "rulings.md").resolve() and (text := rulings_for(x, ch)):
                more[k] = save(f"{ch}.rulings.md", text)
    extra = "".join(f"\n- 另外读：{x}" for x in more)
    fill = {"补充材料": extra.strip("\n"), "单元": u, "书目录": bk.root, "翻译原则": SKILL / "references/principles.md",
            "审校规则": SKILL / "references/review-rules.md", "检查说明": SKILL / "references/checks.md",
            "格式文件": SKILL / "references/formats.md", "守则": bk.root / "本书守则.md", "术语表": bk.root / "glossary.json",
            "术语表版本": bk.gver, "脚本": SKILL / "scripts/book.py"}
    if a.card in ("E.3", "E.4", "E.4b", "E.4c"):
        fill["定位"] = positioning(bk)
    if a.card == "E.1":
        fill["原文稿"] = save(f"{u}.source.md", source_sheet(bk, u))
        style = bk.root / "样板段落.md"
        if style.exists():
            fill["补充材料"] += f"\n- 文风照样板段落：{style}"
    else:
        fill["对照稿"] = save(f"{u}.pair.md", quiet(B.cmd_export, bk, unit=[u], as_="pair"))
    if a.card == "E.3":
        fill["中文稿"] = save(f"{u}.zh.md", quiet(B.cmd_export, bk, unit=[u], as_="zh"))

    def findings(ids, more=None, **also):
        if not ids and not any(also.values()):
            B.die(f"{u} 现在没有要交给 {a.card} 的意见；先用 book.py status 看走到哪一步")
        data = {"findings": [{**found[f], **(more or {}).get(f, {})} for f in ids], **also}
        return save(f"{u}.{a.card}.findings.json", json.dumps(data, ensure_ascii=False, indent=1))

    def log(name, key):
        return {r["fid"]: {key: r.get("reason", "")} for r in bk.review(u, name)}

    got = bk.judge(u)
    again = {r["fid"]: r["verdict"] for r in bk.review(u, "rejudge")}
    if a.card == "E.4":
        fill |= {"意见文件": findings(got["open"]), "核验输出": "verdicts", "追加说明": "文件里已有的结论保留，在后面追加。",
                 "核验任务": "这些是忠实度审校（A）、可读性审校（B）或补查（K）的意见，逐条复核。"}
    elif a.card == "E.4b":
        fill |= {"意见文件": findings(got["doubt"], log("verdicts", "first_reason")), "核验输出": "verdicts2",
                 "追加说明": "文件里已有的结论保留，在后面追加。",
                 "核验任务": "第一位核验者对这些意见拿不准，理由写在 first_reason 里。请重新对照原文，自己下判断。"}
    elif a.card == "E.4c":
        fill |= {"意见文件": findings([f for f in bk.rejudge_needed(u) if f not in again]
                                     + [f for f, why in bk.spot_todo(u).items() if why == "不改，待复判"], log("responses", "refused_because")),
                 "核验输出": "rejudge", "追加说明": "判“成立”表示译者必须修改。文件里已有的结论保留，在后面追加。",
                 "核验任务": "译者不采纳这些意见，理由写在 refused_because 里。请对照原文，判断意见到底成不成立。"}
    elif a.card == "E.5":
        snaps = bk.snapshots(u)
        if not snaps or bk.snapshot(u, snaps[-1][0]) != {i: b.get("zh", "") for i, b in tr.items()}:
            B.die(f"当前译文还没有快照；先跑 book.py snapshot {a.book} --unit {u}")
        resp = {r["fid"]: r["action"] for r in bk.review(u, "responses")}
        todo = [f for f in got["valid"] if f not in resp or (resp[f] == "不改" and again.get(f) == "成立")]
        todo += [f for f, why in bk.spot_todo(u).items() if why != "不改，待复判"]
        ch = next(c for c, us in bk.chapters if u in us)
        marks = [m for m in (bk.coldread(ch) or {}).get("marks", []) if bk.unit_of.get(m["id"]) == u and not m.get("resolution")]
        # 规则（unit-cycle.md 步骤 4）：改过两次又被提出问题的句子由统筹定稿
        drafts = [bk.snapshot(u, n) for n, _ in snaps]
        rul = bk.root / "rulings.md"
        rulings = rul.read_text(encoding="utf-8") if rul.exists() else ""
        hit = {found[f]["id"]: 0 for f in todo} | {m["id"]: 0 for m in marks}
        often = [i for i in hit if i not in rulings and sum(x.get(i) != y.get(i) for x, y in zip(drafts, drafts[1:])) >= 2]
        if often:
            print(f"提醒：{'、'.join(often)} 已改过两次以上，又有新意见。若还是同一句，先由你定稿，写进 rulings.md，"
                  "再派 E.5 时加 --with rulings.md", file=sys.stderr)
        fill |= {"意见文件": findings(todo, log("rejudge", "rejudge_reason"), marks=marks),
                 "冷读记录": f"{bk.root / 'reviews' / f'{u}.marks.json'}：每条冷读标记一项，写 mid、resolution，判为译文问题的加 category、severity，其余的加 reason。"
                         "文件里已有的记录保留，在后面追加。不要改冷读记录本身。" if marks else "（这次没有冷读标记）"}
    elif a.card in ("E.6", "E.6b"):
        kind = "revised" if a.card == "E.6" else "clean"
        if kind == "revised" and a.since is None:
            p.error("E.6 需要 --since N，写这次修订前的快照编号")
        ids = quiet(B.cmd_sample, bk, unit=[u], kind=kind, since=a.since, seed=a.seed).split()
        n = 1 + max([int(m[1]) for f in (bk.root / "reviews").glob(f"{u}.spotcheck.{kind}.*.json")
                     if (m := re.search(r"\.(\d+)\.json$", f.name))], default=0)
        fill |= {"对照稿": save(f"{u}.{a.card}.{n}.pair.md", quiet(B.cmd_export, bk, unit=[u], as_="pair", since=a.since, ids=ids)),
                 "抽中块": json.dumps(ids), "哈希": json.dumps({u: bk.unit_hash(u)}), "次数": n}
    src = SKILL / "assets/prompts.md"
    card = "E.4" if a.card.startswith("E.4") else a.card
    finish(f"{u}.{a.card}", template(src, card) + "\n\n" + template(src, "共用"), fill)


if __name__ == "__main__":
    main()
