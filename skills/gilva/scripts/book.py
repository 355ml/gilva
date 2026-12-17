#!/usr/bin/env python3
"""图书翻译项目的确定性检查。只用标准库；除 snapshot 外都不写文件。

用法: book.py <命令> <书目录> [选项]
  status    [--unit U]   由文件推出各单元、各章走到哪一步；给单元号时列出卡住的条目
  check     [--unit U]   机械检查，只报未豁免的报警（有报警退出码 1）
  quotes    [--unit U]   审校和冷读引用的片段能否在对应块里逐字找到（找不到退出码 1）
  baseline  --unit U...  中文字符数／英文词数的基线比值
  sample    --unit U --kind revised|clean [--since N] [--seed N]   抽查用的随机块
  snapshot  --unit U     把当前译文另存为下一个 .r<N>.json
  export    --unit U... --as zh|pair [--since N] [--ids ID...]   导出给审校、抽查、冷读的稿子，不带译者备注
  terms     [--term EN]  每个术语在哪些块没用定译，以及首现块和括注出现处

退出码: 0 正常；1 查出问题；2 用法或文件错误。
"""
import argparse, hashlib, json, math, random, re, shutil, sys
from pathlib import Path

TRANSLATE = {"heading", "paragraph", "quote", "list", "figure_caption", "table_caption", "table", "note"}
KNOWN = TRANSLATE | {"image", "decoration", "anchor", "reference", "formula", "code"}
# 默认限定语词表：principles.md 1.3 列出的词。对应说法宁宽勿窄，减少误报。
LIMITERS = {
    "may": ["可能", "也许", "或许", "可以", "未必", "不一定"], "might": ["可能", "也许", "或许", "未必", "不一定"],
    "probably": ["可能", "大概", "多半", "很可能", "恐怕"], "perhaps": ["也许", "或许", "可能", "大概"],
    "seem": ["似乎", "好像", "看来", "看起来", "看似", "显得"], "likely": ["可能", "多半", "容易", "往往"],
    "some": ["一些", "有些", "某", "部分", "有的", "若干", "几", "有人", "一定"],
    "most": ["大多", "多数", "大部分", "最", "绝大", "至多", "顶多", "充其量"],
    "about": ["大约", "约", "左右", "上下", "关于", "大概", "将近", "有关", "对", "谈", "讲"],
}
FORMS = {"seem": "seems?|seemed"}
WORK_NOTES = ["待核对", "底本", "待查", "待替换为现成译本", "原图跨页"]


def die(msg):
    print(f"错误：{msg}", file=sys.stderr)
    sys.exit(2)


def load(path, default=None):
    if not path.exists():
        return default
    text = path.read_text(encoding="utf-8")
    try:
        if path.suffix == ".jsonl":
            return [json.loads(l) for l in text.splitlines() if l.strip()]
        return json.loads(text)
    except json.JSONDecodeError as e:
        die(f"{path} 不是合法的 JSON：{e}")


def rows(path):
    """记录文件：约定是数组，也接受外面包了一层对象的写法。"""
    data = load(path, [])
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return data


def zh_hash(zh):
    return hashlib.sha1(zh.encode()).hexdigest()[:12]


class Book:
    def __init__(self, root):
        self.root = Path(root)
        st = load(self.root / "structure.json")
        if st is None:
            die(f"{self.root}/structure.json 不存在；先完成立项（setup.md），格式见 formats.md")
        self.files, self.src = [], {}
        for f in sorted((self.root / "source/sections").glob("*.json")):
            blocks = rows(f)
            self.files.append([b["id"] for b in blocks])
            for b in blocks:
                if b["id"] in self.src:
                    die(f"块编号重复：{b['id']}（{f.name}）")
                if b.get("type") not in KNOWN:
                    die(f"{b['id']} 的 type 是 {b.get('type')!r}，可用值：{', '.join(sorted(KNOWN))}")
                self.src[b["id"]] = b
        self.process = st.get("process", "完整")
        if self.process not in ("完整", "精简"):
            die(f"structure.json 的 process 是 {self.process!r}，可用值：完整、精简")
        self.units, self.chapters = {}, []
        for ch in st["chapters"]:
            names = []
            for s in ch["sections"]:
                ids = self.span(s["first"], s["last"])
                got = self.units.setdefault(s["unit"], [])
                got += [i for i in ids if i not in got]
                if s["unit"] not in names:
                    names.append(s["unit"])
            self.chapters.append((ch["chapter"], names))
        self.unit_of = {i: u for u, ids in self.units.items() for i in ids}
        self.cfg = load(self.root / "check_config.json", {})
        g = load(self.root / "glossary.json", {})
        self.gver, self.terms = g.get("version"), g.get("terms", [])

    def span(self, first, last):
        for ids in self.files:
            if first in ids and last in ids and ids.index(first) <= ids.index(last):
                return ids[ids.index(first): ids.index(last) + 1]
        die(f"structure.json 的 {first}—{last} 在 source/sections 的同一个文件里找不到，或首尾颠倒")

    def need(self, unit):
        return [i for i in self.units[unit] if self.src[i]["type"] in TRANSLATE]

    def pick(self, units):
        for u in units or []:
            if u not in self.units:
                die(f"没有单元 {u}；现有：{', '.join(self.units)}")
        return units or list(self.units)

    def trans(self, unit, folder="translations"):
        data = load(self.root / folder / f"{unit}.json") or {}
        return {b["id"]: b for b in data.get("blocks", [])}, data.get("glossary_version")

    def review(self, unit, name):
        return rows(self.root / "reviews" / f"{unit}.{name}.json")

    def snapshots(self, unit):
        found = []
        for p in (self.root / "translations").glob(f"{unit}.r*.json"):
            m = re.fullmatch(re.escape(unit) + r"\.r(\d+)\.json", p.name)
            if m:
                found.append((int(m[1]), p))
        return sorted(found)

    def snapshot(self, unit, n=None):
        """第 n 次快照的 {块编号: 译文}；不给 n 取最早的一次。"""
        snaps = dict(self.snapshots(unit))
        if n is None and not snaps:
            return {}
        if n is not None and n not in snaps:
            die(f"{unit} 没有快照 r{n}；现有：{', '.join(f'r{k}' for k in snaps) or '无'}")
        return {b["id"]: b.get("zh", "") for b in load(snaps[n if n is not None else min(snaps)])["blocks"]}

    def spots(self, unit):
        """每类抽查的最后一次记录。旧项目把各次记录追加在同一个 spotcheck.json 里，也认。"""
        last = {s.get("kind"): s for s in self.review(unit, "spotcheck")}
        found = []
        for p in (self.root / "reviews").glob(f"{unit}.spotcheck.*.json"):
            m = re.fullmatch(re.escape(unit) + r"\.spotcheck\.(revised|clean)\.(\d+)\.json", p.name)
            if not m:
                die(f"{p.name} 的文件名不对，应为 {unit}.spotcheck.revised.<n>.json 或 .clean.<n>.json")
            found.append((int(m[2]), m[1], p))
        for _, kind, p in sorted(found):
            last[kind] = load(p)
            if not isinstance(last[kind], dict):
                die(f"{p.name} 应是单个对象，格式见 formats.md")
        return last


MATH = re.compile(r"https?://[^\s)）]+|\$[^$]+\$|:(?:eqref|numref|citet|citep|ref):`[^`]+`")


def prose(text):
    """去掉行内公式、交叉引用标记和网址，只留文字，供计数和语言判断用。"""
    return MATH.sub(" ", text)


def untranslated(book, unit):
    tr, _ = book.trans(unit)
    bad = []
    for i in book.need(unit):
        b, en = tr.get(i), book.src[i]["text"].strip()
        zh = (b or {}).get("zh", "").strip()
        if b and b.get("keep_original"):
            continue
        han, latin = len(re.findall(r"[一-鿿]", prose(zh))), len(re.findall(r"[A-Za-z]", prose(zh)))
        if not zh:
            bad.append((i, "空译文或缺块"))
        elif "TODO" in zh or zh.startswith("概要"):
            bad.append((i, "含 TODO 或概要"))
        elif zh == en and re.search(r"[A-Za-z]", en):
            bad.append((i, "与原文相同"))
        elif latin > han * 2 and latin > 10:
            bad.append((i, "以拉丁字母为主"))
    return bad


def progress(book, unit):
    """返回 (阶段, 卡住的条目)。阶段按 unit-cycle.md 的步骤顺序判断。"""
    if not (book.root / "translations" / f"{unit}.json").exists():
        return "步骤1 待翻译", []
    zh = book.trans(unit)[0]
    ok = {(w["id"], w["snippet"], w.get("zh_hash")) for w in rows(book.root / "waivers.jsonl") if w["check"] == "缺译"}
    bad = [(i, why) for i, why in untranslated(book, unit) if (i, why, zh_hash(zh.get(i, {}).get("zh", ""))) not in ok]
    if bad:
        return "步骤1 翻译不全", [f"{i} {why}" for i, why in bad]
    # 精简流程只有 A 审校，意见不经核验，直接由译者回查
    short = book.process == "精简"
    need, findings, missing = set(book.need(unit)), {}, []
    for layer in "A" if short else "AB":
        recs = book.review(unit, layer)
        missing += [f"{i} 缺 {layer} 审校结论" for i in sorted(need - {r["id"] for r in recs})]
        for r in recs:
            if r.get("result") != "无问题" and not r.get("findings"):
                missing.append(f"{r['id']} {layer} 审校标了{r.get('result')}，但没有写意见")
            for f in r.get("findings", []):
                findings[f["fid"]] = f
    if missing:
        return "步骤2 待审校", missing
    v1, v2, again = ({v["fid"]: v["verdict"] for v in book.review(unit, n)} for n in ("verdicts", "verdicts2", "rejudge"))
    rul = book.root / "rulings.md"
    rulings = rul.read_text(encoding="utf-8") if rul.exists() else ""
    resp = {r["fid"]: r for r in book.review(unit, "responses")}
    todo, valid = [], []
    for fid in findings:
        v = "成立" if short else v1.get(fid)
        if v is None:
            todo.append(f"{fid} 待核验")
        elif v == "存疑" and fid not in v2:
            todo.append(f"{fid} 待第二次核验")
        elif v == "存疑" and v2[fid] == "存疑":
            if fid not in rulings:
                todo.append(f"{fid} 两次存疑，待统筹裁定（裁定写进 rulings.md，注明 fid）")
        elif (v2[fid] if v == "存疑" else v) == "成立":
            valid.append(fid)
    if todo:
        return "步骤3 待核验", todo
    todo = [f"{f} 没有处理记录" for f in valid if f not in resp]
    refused = [f for f in valid if f in resp and resp[f]["action"] == "不改"]
    todo += [f"{f} 不改，但没写理由" for f in refused if not resp[f].get("reason")]
    todo += [f"{f} 复判意见成立，须修改" for f in refused if again.get(f) == "成立"]
    now = book.trans(unit)[0]
    before = [{b["id"]: b.get("zh") for b in load(p)["blocks"]} for _, p in book.snapshots(unit)]
    owner = {f["fid"]: r["id"] for layer in "AB" for r in book.review(unit, layer) for f in r.get("findings", [])}
    for f in valid:
        if resp.get(f, {}).get("action") == "已改":
            quote = findings[f].get("zh_quote")
            still = f"；审校引的“{quote}”仍在译文里" if quote and quote in now.get(owner[f], {}).get("zh", "") else ""
            if not before:
                todo.append(f"{f} 写着已改，但没有修订前快照可比对{still}")
            elif all(s.get(owner[f]) == now.get(owner[f], {}).get("zh") for s in before):
                todo.append(f"{f} 写着已改，但 {owner[f]} 的译文与快照相同{still}")
    revise = bool(todo)
    every = valid and not short and len(refused) / len(valid) >= 0.3
    todo += [f"{f} 不改，待复判" for f in refused
            if again.get(f) in (None, "存疑") and f not in rulings and (every or findings[f]["severity"] in ("P1", "P2"))]
    if todo:
        return "步骤4 待修订" if revise else "步骤4 待复判", todo
    spots = book.spots(unit)
    todo = [f"{label}{'未通过' if k in spots else '未做'}" for k, label in
            (("revised", "修订后抽查"), ("clean", "“无问题”块复审")) if not (short and k == "clean") and not spots.get(k, {}).get("passed")]
    return ("步骤5 待抽查", todo) if todo else ("单元完成", [])


def chapter_progress(book, ch, units):
    if any(progress(book, u)[0] != "单元完成" for u in units):
        return "单元未完成", []
    cr = load(book.root / "reviews" / f"{ch}.coldread.json")
    if not cr or not cr.get("summaries"):
        return "待冷读", []
    todo = []
    resp = {r["fid"]: r for u in units for r in book.review(u, "responses")}
    for m in cr.get("marks", []):
        if not m.get("resolution"):
            todo.append(f"{m['mid']} 未回查")
        elif m["resolution"] == "译文问题" and m.get("severity") in ("P1", "P2") and resp.get(m["mid"], {}).get("action") != "已改":
            todo.append(f"{m['mid']} 判为译文问题（{m['severity']}），没有“已改”记录")
    for s in cr["summaries"]:
        if s.get("matches_notes") is None:
            todo.append(f"{s['section']} 复述未与 chapter_notes 对照")
        elif s["matches_notes"] is False and not s.get("resolution"):
            todo.append(f"{s['section']} 复述对不上，待回查（回查后在该条写 resolution）")
    return ("待回查", todo) if todo else ("完成", [])


def cmd_status(book, a):
    lost = [i for i, b in book.src.items() if b["type"] in TRANSLATE and i not in book.unit_of]
    if lost:
        print(f"未分配给任何单元的块 {len(lost)} 个：{', '.join(lost[:10])}{' …' if len(lost) > 10 else ''}")
    if a.unit:
        for u in book.pick(a.unit):
            stage, todo = progress(book, u)
            print(f"{u}: {stage}", *(f"  - {t}" for t in todo), sep="\n")
        return 1 if lost else 0
    for ch, units in book.chapters:
        stage, todo = chapter_progress(book, ch, units)
        print(f"{ch}: {stage}", *(f"  - {t}" for t in todo), sep="\n")
        for u in units:
            s, t = progress(book, u)
            old = book.trans(u)[1]
            stale = f"；术语表版本 {old}，当前 {book.gver}" if old is not None and book.gver is not None and old != book.gver else ""
            print(f"  {u}: {s}{f'（{len(t)} 项）' if t else ''}{stale}")
    return 1 if lost else 0


def words(en):
    return len(re.findall(r"[A-Za-z][A-Za-z'’-]*", prose(en)))


def ratio(en, zh):
    return len(re.findall(r"[一-鿿]", prose(zh))) / words(en)


def notes_in(b, text):
    """注号序列：优先取 html 里的 <sup>，译文取 <sup> 或 Unicode 上标。"""
    found = re.findall(r"<sup[^>]*>(?:<[^>]+>)*\s*(\d+)", b.get("html", "") or "") or re.findall(r"<sup[^>]*>(?:<[^>]+>)*\s*(\d+)", text)
    sup = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
    return found or [m.translate(sup) for m in re.findall(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", text)]


def alarms(book, unit):
    for i, why in untranslated(book, unit):
        yield i, "缺译", why
    tr, _ = book.trans(unit)
    old, _ = book.trans(unit, "translations_old")
    limiters = book.cfg.get("limiters", LIMITERS)
    base = book.cfg.get("length_baseline", 1.6)
    for i in tr.keys() - set(book.units[unit]):
        yield i, "缺译", "译文里有本单元不存在的块编号"
    for i in book.need(unit):
        b, en = tr.get(i, {}), book.src[i]["text"]
        zh = b.get("zh", "")
        if not zh or b.get("keep_original"):
            continue
        a_, b_ = notes_in(book.src[i], en), notes_in(b, zh)
        if a_ != b_:
            yield i, "注号", f"原文 {a_}，译文 {b_}"
        # 中文会调语序，所以只比对有哪些、各几次，不比先后
        fa, fb = sorted(MATH.findall(en)), sorted(MATH.findall(zh))
        if fa != fb:
            lost, extra = [x for x in fa if fa.count(x) > fb.count(x)], [x for x in fb if fb.count(x) > fa.count(x)]
            yield i, "公式", f"原文多出 {list(dict.fromkeys(lost))}，译文多出 {list(dict.fromkeys(extra))}"
        plain = re.sub(r"<sup.*?</sup>|[⁰¹²³⁴⁵⁶⁷⁸⁹]+", "", en)
        have = re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d)[,，](?=\d{3})", "", zh))
        for n in dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(?<=\d),(?=\d{3})", "", plain))):
            if n not in have:
                yield i, "数字", n
        for w, says in limiters.items():
            # 大写的 May 是月份
            if re.search(rf"\b(?:{FORMS.get(w, re.escape(w))})\b", en, 0 if w == "may" else re.I) and not any(s in zh for s in says):
                yield i, "限定语", w
        for t in book.terms:
            for x in t.get("banned", []):
                if x in zh and re.search(rf"\b{re.escape(t['en'])}", en, re.I):
                    yield i, "术语", f"{t['en']} 用了禁用译法“{x}”，应为“{t['zh']}”"
        for x in book.cfg.get("work_notes", WORK_NOTES):
            if x in zh:
                yield i, "工作备注", x
        for x in ("**", "#", "&") + (() if "html" in b else ("<",)):
            if x in re.sub(r"</?(?:sup|sub|em|i|b|strong)\b[^>]*>", "", zh) and x not in en:
                yield i, "格式标记", x
        ozh = old.get(i, {}).get("zh", "")
        if ozh:
            if ratio("a", zh) < 0.75 * ratio("a", ozh):
                yield i, "长度", "短于旧稿的 75%"
        elif words(en) >= 40 and abs(ratio(en, zh) / base - 1) > 0.3:
            yield i, "长度", f"比值 {ratio(en, zh):.2f}，基线 {base}"


def cmd_check(book, a):
    waived = {(w["id"], w["check"], w["snippet"], w.get("zh_hash")) for w in rows(book.root / "waivers.jsonl")}
    n = 0
    units = [u for u in book.pick(a.unit) if (book.root / "translations" / f"{u}.json").exists()]
    for u in units:
        tr, _ = book.trans(u)
        for i, check, snippet in alarms(book, u):
            h = zh_hash(tr.get(i, {}).get("zh", ""))
            if (i, check, snippet, h) not in waived:
                n += 1
                print(json.dumps({"unit": u, "id": i, "check": check, "snippet": snippet, "zh_hash": h}, ensure_ascii=False))
    for ch, names in book.chapters:
        if set(names) <= set(units):
            en = sum(book.src[i]["text"].count(";") for u in names for i in book.need(u))
            zh = sum(b.get("zh", "").count("；") for u in names for b in book.trans(u)[0].values())
            if zh > en:
                n += 1
                print(json.dumps({"chapter": ch, "check": "分号", "snippet": f"中文 {zh} 个，原文 {en} 个"}, ensure_ascii=False))
    if not a.unit:
        for t in book.terms:
            if t.get("status") == "已定" and not t.get("source"):
                n += 1
                print(json.dumps({"term": t["en"], "check": "术语出处", "snippet": "状态已定但出处为空"}, ensure_ascii=False))
    print(f"检查 {len(units)} 个单元，未豁免报警 {n} 条", file=sys.stderr)
    return 1 if n else 0


def cmd_quotes(book, a):
    bad = total = 0

    def test(where, i, zh=None, en=None):
        nonlocal bad, total
        unit = book.unit_of.get(i)
        texts = [book.trans(unit)[0]] if unit else []
        # 修订后引文可能已被改掉，所以也在快照里找
        texts += [{b["id"]: b for b in load(p)["blocks"]} for _, p in book.snapshots(unit)] if unit else []
        for lang, q, ok in (("中文", zh, any(zh and zh in t.get(i, {}).get("zh", "") for t in texts)),
                            ("原文", en, bool(en) and en in book.src.get(i, {}).get("text", ""))):
            if q is not None:
                total += 1
                if not ok:
                    bad += 1
                    print(f"{where} {i} {lang}片段找不到：{q!r}")

    units = book.pick(a.unit)
    for u in units:
        for name in "AB":
            for r in book.review(u, name):
                for f in r.get("findings", []):
                    # 漏译没有对应的译文片段，允许留空
                    zh = f.get("zh_quote")
                    test(f["fid"], r["id"], None if f.get("category") == "A4" and not zh else zh or "", f.get("en_quote") or None)
    for ch, names in book.chapters:
        if set(names) & set(units):
            for m in (load(book.root / "reviews" / f"{ch}.coldread.json") or {}).get("marks", []):
                test(m["mid"], m["id"], m.get("zh_quote") or "")
    print(f"核对片段 {total} 条，找不到 {bad} 条", file=sys.stderr)
    return 1 if bad else 0


def cmd_baseline(book, a):
    en = zh = 0
    for u in book.pick(a.unit):
        tr, _ = book.trans(u)
        for i in book.need(u):
            b = tr.get(i, {})
            if words(book.src[i]["text"]) >= 40 and b.get("zh") and not b.get("keep_original"):
                en += words(book.src[i]["text"])
                zh += len(re.findall(r"[一-鿿]", prose(b["zh"])))
    if not en:
        die("这些单元里没有 40 个英文词以上的已译段落，算不出基线")
    print(f"{zh / en:.2f}")
    return 0


def cmd_sample(book, a):
    u = book.pick(a.unit)[0]
    ids = book.need(u)
    if a.kind == "clean":
        flagged = {r["id"] for n in "AB" for r in book.review(u, n) if r.get("result") != "无问题"}
        n, pool = max(3, math.ceil(len(ids) * 0.05)), [i for i in ids if i not in flagged]
    else:
        # 先抽改过的块，不够再用其余块补足
        changed = []
        before = book.snapshot(u, a.since)
        if before:
            changed = [i for i in ids if book.trans(u)[0].get(i, {}).get("zh") != before.get(i)]
        # 改动不足 10 块的全看
        n, pool = max(5, math.ceil(len(ids) * 0.10), min(10, len(changed))), ids
        rnd = random.Random(a.seed)
        first = rnd.sample(changed, min(n, len(changed)))
        rest = [i for i in ids if i not in first]
        print(*sorted(first + rnd.sample(rest, min(n - len(first), len(rest)))), sep="\n")
        return 0
    print(*sorted(random.Random(a.seed).sample(pool, min(n, len(pool)))), sep="\n")
    return 0


def cmd_snapshot(book, a):
    for u in book.pick(a.unit):
        src = book.root / "translations" / f"{u}.json"
        if not src.exists():
            die(f"{src} 不存在，没有可存的译文")
        snaps = book.snapshots(u)
        if snaps and snaps[-1][1].read_bytes() == src.read_bytes():
            print(f"{snaps[-1][1].name} 与当前译文相同，不重复保存")
            continue
        dst = src.with_name(f"{u}.r{(snaps[-1][0] if snaps else 0) + 1}.json")
        shutil.copy2(src, dst)
        print(dst.name)
    return 0


def cmd_export(book, a):
    """zh：只有中文，公式和代码按原位给出；pair：原文、（修订前、）译文逐块并排。都不带 note。"""
    units = book.pick(a.unit)
    ids = [i for u in units for i in book.units[u]]
    for i in a.ids or []:
        if i not in ids:
            die(f"{i} 不在 {', '.join(units)} 里")
    for u in units:
        tr, before = book.trans(u)[0], book.snapshot(u, a.since) if a.since is not None else None
        for i in book.units[u]:
            b = book.src[i]
            if b["type"] in ("anchor", "image", "decoration") or (a.ids and i not in a.ids):
                continue
            pre, todo = b.get("prefix", ""), b["type"] in TRANSLATE
            zh = tr.get(i, {}).get("zh", "") if todo else b["text"]
            if a.as_ == "zh":
                print(f"[{i}]\n{pre}{zh}\n")
            elif not todo:
                print(f"[{i}] {b['type']}，不译\n{b['text']}\n")
            else:
                old = f"修订前：{before.get(i, '')}\n" if before is not None else ""
                print(f"[{i}] {b['type']}\n原文：{b['text']}\n{old}译文：{zh}\n")
    return 0


def cmd_terms(book, a):
    order = [i for _, us in book.chapters for u in us for i in book.units[u] if book.src[i]["type"] in TRANSLATE]
    zh = {i: b for u in book.units for i, b in book.trans(u)[0].items()}
    n = 0
    for t in book.terms:
        if a.term and t["en"].lower() != a.term.lower():
            continue
        hits = [i for i in order if i in zh and re.search(rf"\b{re.escape(t['en'])}", book.src[i]["text"], re.I)]
        miss = [i for i in hits if t["zh"] not in zh[i].get("zh", "") and not zh[i].get("keep_original")]
        print(f"{t['en']} → {t['zh']}：原文出现 {len(hits)} 块，没用定译 {len(miss)} 块")
        if miss:
            n += 1
            print(f"  没用定译：{', '.join(miss)}")
        if t.get("gloss_at_first"):
            first = next((i for i in order if book.src[i]["type"] != "note" and t["zh"] in zh.get(i, {}).get("zh", "")), None)
            at = [i for i in order if t["zh"] + t["gloss_at_first"] in zh.get(i, {}).get("zh", "")]
            if first is None:
                print("  译文里还没出现，暂不查括注")
                continue
            ok = at == [first]
            n += not ok
            print(f"  首现 {first}；括注“{t['gloss_at_first']}”出现在 {at or '无'}{'' if ok else ' ← 应只在首现处'}")
    return 1 if n else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["status", "check", "quotes", "baseline", "sample", "snapshot", "export", "terms"])
    p.add_argument("book")
    p.add_argument("--unit", nargs="+")
    p.add_argument("--kind", choices=["revised", "clean"])
    p.add_argument("--as", dest="as_", choices=["zh", "pair"])
    p.add_argument("--since", type=int, metavar="N", help="与快照 r<N> 比较；sample 默认取最早的快照")
    p.add_argument("--ids", nargs="+")
    p.add_argument("--seed", type=int)
    p.add_argument("--term")
    a = p.parse_args()
    if a.command in ("baseline", "sample", "snapshot", "export") and not a.unit:
        p.error(f"{a.command} 需要 --unit")
    if a.command == "sample" and not a.kind:
        p.error("sample 需要 --kind revised 或 clean")
    if a.command == "export" and not a.as_:
        p.error("export 需要 --as zh 或 pair")
    sys.exit(globals()[f"cmd_{a.command}"](Book(a.book), a))


if __name__ == "__main__":
    main()
