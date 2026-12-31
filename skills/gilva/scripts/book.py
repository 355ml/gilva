#!/usr/bin/env python3
"""图书翻译项目的确定性检查。只用标准库；除 snapshot、带 --ids 的 rewaive 和带 --reason 的 minor 外都不写文件。

用法: book.py <命令> <书目录> [选项]
  status    [--unit U]   由文件推出各单元、各章走到哪一步；给单元号时列出卡住的条目
  check     [--unit U]   机械检查，只报未豁免的报警（有报警退出码 1）
  rewaive   --unit U [--ids ID...]   列出译文改动后失效的豁免；看过译文仍然合理的，用 --ids 给出块编号续批
  quotes    [--unit U]   审校和冷读引用的片段能否在对应块里逐字找到（找不到退出码 1）
  baseline  --unit U...  中文字符数／英文词数的基线比值
  sample    --unit U --kind revised|clean [--since N] [--seed N]   抽查用的随机块
  sample    --kind final [--seed N]   统稿改动的抽查块：与各单元最近的快照相比，措辞改动全看，其余抽样
  minor     --unit U [--reason 理由]   上次抽查后的小改动能不能免去再抽查；你对照原文核过的，用 --reason 登记
  snapshot  --unit U     把当前译文另存为下一个 .r<N>.json
  export    --unit U... --as zh|pair [--since N] [--ids ID...]   导出给审校、抽查、冷读的稿子，不带译者备注
  terms     [--term EN]  每个术语在哪些块没用定译，以及首现块和括注出现处
  terms     --pending [--unit U]   还没定稿的译名和还没处理的候选；审校、统稿前要清零（有则退出码 1）
  terms     --gloss [--unit U]     还没定要不要首现括注的词条；统稿前要清零（有则退出码 1）
  terms     --old        守则、裁定、样板段落里还写着旧译名（术语表的 banned）的行，改译名后看一遍
  score     [--unit U]   各单元的罚分（P1 记 25、P2 记 5、P3 记 1，每千英文词），用来比较单元、选漏查复核的对象

记录文件的字段和取值不合 formats.md 时，报出文件、条目和可用值，不往下算。
退出码: 0 正常；1 查出问题；2 用法或文件错误。

例: book.py status ~/books/ledger --unit ch03-r1
"""
import argparse, collections, csv, datetime, difflib, hashlib, html, json, math, random, re, shutil, sys, time
from pathlib import Path

TRANSLATE = {"heading", "paragraph", "quote", "list", "figure_caption", "table_caption", "table", "note"}
KNOWN = TRANSLATE | {"image", "decoration", "anchor", "reference", "formula", "code"}
LOCALES = {
    "zh-CN": ("大陆简体", "style-defaults.md", "译者注"),
    "zh-TW": ("台湾繁体", "style-zh-TW.md", "譯者註"),
}
NOTE_PREFIXES = tuple(f"（{label}：" for _, _, label in LOCALES.values())
# 仅生成检查词的繁体形式，不改写书稿。
TW_CHECK = str.maketrans("许来显几数绝顶约将没无别导由于从虽却仅应须会对换为现译图页",
                         "許來顯幾數絕頂約將沒無別導由於從雖卻僅應須會對換為現譯圖頁")
# 默认限定语词表：principles.md 1.3 列出的词。对应说法宁宽勿窄，减少误报。
LIMITERS = {
    "may": ["可能", "也许", "或许", "可以", "未必", "不一定"], "might": ["可能", "也许", "或许", "未必", "不一定"],
    "probably": ["可能", "大概", "多半", "很可能", "恐怕"], "perhaps": ["也许", "或许", "可能", "大概"],
    "seem": ["似乎", "好像", "看来", "看起来", "看似", "显得"], "likely": ["可能", "多半", "容易", "往往"],
    "some": ["一些", "有些", "某", "部分", "有的", "若干", "几", "有人", "一定"],
    "most": ["大多", "多数", "大部分", "最", "绝大", "至多", "顶多", "充其量"],
    "about": ["大约", "约", "左右", "上下", "大概", "将近", "近", "大致", "差不多", "来"],
}
# about 后面跟着数量才是约数；作“关于”讲的不查
FORMS = {"seem": "seems?|seemed",
         "about": r"about(?=\s+(?:US)?[$£€]?(?:\d|(?:an?\s+)?(?:half|third|quarter|dozen|hundred|thousand|million|billion)\b"
                  r"|(?:an?|another)\s+(?:minute|hour|day|week|fortnight|month|year|decade|century|mile)\b"
                  r"|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)\b))"}
# 词表里的词落在这些说法里时不是限定语，查之前先去掉
NOT_LIMITING = re.compile(r"\bat some point\b|\bmost notably\b|(?:\bnot|n['’]t) nearly\b|(?:\bcould|\bcan)(?:not|n['’]t)? possibly\b"
                          r"|\bso that (?:\w+ ){1,3}might\b", re.I)
TW_NUMBERS = str.maketrans("萬億餘紀", "万亿余纪")
SCALE = {"thousand": 1e3, "million": 1e6, "billion": 1e9, "trillion": 1e12, "万": 1e4, "亿": 1e8, "万亿": 1e12}
# 复审“无问题”的块时优先抽这些；标题和图表题太短，看不出审校有没有漏
BODY = {"paragraph", "quote", "list", "note"}
SEVERITY = {"P1", "P2", "P3"}
VERDICT = {"成立", "不成立", "存疑"}
# 问题分类和它对应的 MQM 维度，与 review-rules.md 的表一致。None 表示不计分
MQM = {**dict.fromkeys("A1 A2 A3 A4 A5".split(), "Accuracy"), **dict.fromkeys("B1 B2 B4".split(), "Terminology"), "B3": None,
       **dict.fromkeys("A6 C1 C2 C3 C4 D1 D2".split(), "Style"), "D3": "Audience appropriateness", "E1": "无对应",
       "F1": "Linguistic conventions", "F2": "Locale conventions"}
CATEGORY = set(MQM)
WEIGHT = {"P1": 25, "P2": 5, "P3": 1}
# 一次最多打印的报警数：再多会被代理的工具输出截断，反而看不到末尾的合计
MAX_ALARMS = 80
# 小改动免抽查的上限（unit-cycle.md 步骤 5）：几块、每块一处改动涉及几个字
MINOR_BLOCKS, MINOR_CHARS = 3, 10
# 这些字词的个数一变，否定、因果、程度或范围就可能跟着变，不算小改动
GUARD = ["不", "没", "无", "未", "非", "否", "别", "勿", "因", "所以", "导致", "造成", "使", "由于", "从而", "如果", "即使", "虽", "但", "却",
         "只", "仅", "都", "全", "所有", "最", "更", "必", "应", "须", "必须", "才", "已", "曾", "将", "会", "能", "被", "多半"]
COUNTER = "个支只位名种件条张场座项份篇句幅群批段"
# 上面的单字落在这些词里时没有否定、因果、程度的意思，数字也不是在计数，比之前先去掉。只收没有歧义的
# “并非常见”“促使用户”不是固定词，用前面的字排除
FIXED = re.compile("(?<![并绝决若除莫])非常|特别|别人|别的|别处|个别|分别|类别|级别|性别|识别|告别|辨别|大使|天使|(?<![促致迫驱])使用|使者|反应|适应|供应|响应|"
                   "能力|能源|能量|功能|性能|社会|机会|协会|大会|会议|委员会|都市|首都|将军|将领|天才|刚才|才华|人才|原因|基因|"
                   "一边|一起|一样|一直|一同|一路|一下|一再|统一|一致|一小群|一大群|一小批|一大批|"
                   # “一支球队”的“一”多半只是冠词；前面有“第”“只”“仅”“唯”或别的数词的照算
                   "(?<![第只仅唯十百千万零两])(?<!只有)(?<!仅有)(?<!唯有)一[" + COUNTER + "]")
NAMES = "步骤1 译名待定稿"
STALE = "步骤5 抽查后译文又改过"
SPOT_LEFT = "步骤5 抽查意见待处理"
# gloss_at_first 写这个表示定过了、不括注；空着或缺这个字段都算还没定
NO_GLOSS = "不要"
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
        fresh = time.time() - path.stat().st_mtime < 120
        die(f"{path} 不是合法的 JSON：{e}" + ("。这个文件两分钟内刚写过，可能是子代理还没写完；等它交回再看" if fresh else ""))


def rows(path):
    """记录文件：约定是数组，也接受外面包了一层对象的写法。"""
    data = load(path, [])
    if isinstance(data, dict):
        data = next((v for v in data.values() if isinstance(v, list)), None)
    if not isinstance(data, list):
        die(f"{path} 应是一个数组，格式见 formats.md")
    return data


def verify(path, items, need, enums=None):
    """逐条查必填字段和取值，一次报全。写错的取值若放过去，会被当成“没有这回事”。"""
    bad = []
    for n, x in enumerate(items, 1):
        if not isinstance(x, dict):
            bad.append(f"第 {n} 条不是对象")
            continue
        name = next((x[k] for k in ("fid", "mid", "id", "section", "en") if x.get(k)), "")
        where = f"第 {n} 条{f'（{name}）' if name else ''}"
        bad += [f"{where}缺字段 {k}" for k in need if x.get(k) is None]
        bad += [f"{where}的 {k} 是 {x[k]!r}，可用值：{'、'.join(sorted(ok))}"
                for k, ok in (enums or {}).items() if x.get(k) is not None and x[k] not in ok]
    if bad:
        more = f"\n  …… 共 {len(bad)} 处" if len(bad) > 10 else ""
        die(f"{path} 不合格式（formats.md）：\n  " + "\n  ".join(bad[:10]) + more)
    return items


def zh_hash(zh):
    return hashlib.sha1(zh.encode()).hexdigest()[:12]


def waiver_hash(zh):
    """豁免用的哈希，不计译者注和外文括注：统稿插括注，不该让批过的豁免失效。"""
    return zh_hash(bare(zh))


def missing_source(t):
    source = t.get("source")
    return t.get("status") == "已定" and not (isinstance(source, str) and source.strip())


class Book:
    def __init__(self, root):
        self.root = Path(root)
        st = load(self.root / "structure.json")
        if st is None:
            die(f"{self.root}/structure.json 不存在；先完成立项（setup.md），格式见 formats.md")
        self.target_locale = st.get("target_locale", "zh-CN")
        if not isinstance(self.target_locale, str) or self.target_locale not in LOCALES:
            die("structure.json 的 target_locale 必须是 zh-CN 或 zh-TW")
        self.locale_name, self.style_file, self.note_label = LOCALES[self.target_locale]
        self.files, self.src = [], {}
        for f in sorted((self.root / "source/sections").glob("*.json")):
            blocks = verify(f, rows(f), ["id", "type"], {"type": KNOWN})
            verify(f, [b for b in blocks if b["type"] not in ("image", "decoration", "anchor")], ["text"])
            self.files.append([b["id"] for b in blocks])
            for b in blocks:
                if b["id"] in self.src:
                    die(f"块编号重复：{b['id']}（{f.name}）")
                self.src[b["id"]] = b
        self.process = st.get("process", "完整")
        if self.process not in ("完整", "精简"):
            die(f"structure.json 的 process 是 {self.process!r}，可用值：完整、精简")
        self.units, self.chapters, self.chapter_ids = {}, [], {}
        self.section_ranges = {}
        for ch in verify(self.root / "structure.json", st.get("chapters") or [], ["chapter", "sections"]):
            names = []
            sections = self.section_ranges.setdefault(ch["chapter"], {})
            for s in verify(self.root / "structure.json", ch["sections"], ["section", "first", "last", "unit"]):
                ids = self.span(s["first"], s["last"])
                # 同一节分给多个单元时，冷读仍只复述一次。
                sections.setdefault(str(s["section"]), []).append((s["first"], s["last"]))
                got = self.units.setdefault(s["unit"], [])
                got += [i for i in ids if i not in got]
                self.chapter_ids.setdefault(ch["chapter"], []).extend(ids)
                if s["unit"] not in names:
                    names.append(s["unit"])
            self.chapters.append((ch["chapter"], names))
        self.unit_of = {i: u for u, ids in self.units.items() for i in ids}
        self.cfg = load(self.root / "check_config.json", {})
        self.limiters = self.cfg.get("limiters", LIMITERS)
        self.work_notes = self.cfg.get("work_notes", WORK_NOTES)
        self.guard = GUARD
        if self.target_locale == "zh-TW":
            with (Path(__file__).resolve().parents[1] / "references/zh-TW.tsv").open(encoding="utf-8") as f:
                self.tw_forms = {row["待核"]: row["正文建議"] for row in csv.DictReader(f, delimiter="\t")}
            self.tw_pattern = re.compile("|".join(map(re.escape, sorted(self.tw_forms, key=len, reverse=True))))

            def both(words):
                return list(dict.fromkeys(words + [w.translate(TW_CHECK) for w in words]))

            self.limiters = {k: both(v) for k, v in self.limiters.items()}
            self.work_notes = both(self.work_notes)
            self.guard = both(GUARD)
        g = load(self.root / "glossary.json", {})
        self.gver = g.get("version")
        self.terms = verify(self.root / "glossary.json", g.get("terms", []), ["en", "zh"], {"status": {"已定", "待定", "存疑"}})
        self.waivers = verify(self.root / "waivers.jsonl", rows(self.root / "waivers.jsonl"), ["id", "check", "snippet"])
        self._unsettled = {}
        self._trans = {}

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
        path = self.root / folder / f"{unit}.json"
        if path not in self._trans:
            data = load(path) or {}
            if not isinstance(data, dict):
                die(f"{path} 应是含 blocks 的对象，格式见 formats.md")
            self._trans[path] = ({b["id"]: b for b in verify(path, data.get("blocks", []), ["id", "zh"])}, data.get("glossary_version"))
        return self._trans[path]

    def unit_hash(self, unit):
        """整个单元译文的哈希，不含译者备注。抽查记录靠它证明抽查的就是现在这一稿。"""
        return self.text_hash(unit, {i: b.get("zh", "") for i, b in self.trans(unit)[0].items()})

    def text_hash(self, unit, zh):
        return zh_hash(json.dumps([[i, zh.get(i, "")] for i in self.need(unit)], ensure_ascii=False))

    def spotted(self, unit):
        """通过了的抽查查的是哪一稿：[(哈希, 抽查记录, 对得上的快照编号或 None)]。"""
        found = []
        for s in (self.spots(unit).get("revised", {}), self.final_spot(unit)):
            h = s.get("hashes", {}).get(unit)
            if h and s.get("passed"):
                found.append((h, s, next((n for n, _ in reversed(self.snapshots(unit))
                                          if self.text_hash(unit, self.snapshot(unit, n)) == h), None)))
        return found

    def minor(self, unit):
        """上次抽查以来的改动 (改动, 不能免抽查的原因)。改动是 [(块编号, 抽查时的译文, 现译文, 意见编号)]。"""
        now, resp = self.trans(unit)[0], {r["fid"]: r["action"] for r in self.review(unit, "responses")}
        best, lost = None, False
        for _, s, n in self.spotted(unit):
            if n is None:
                lost = True
                continue
            old, rows_, why = self.snapshot(unit, n), [], []
            for i in self.need(unit):
                a, b = old.get(i, ""), now.get(i, {}).get("zh", "")
                if a == b:
                    continue
                fs = [f for f in s["findings"] if (f.get("id") or re.sub(r"-[SF]\d+-\d+$", "", f.get("fid", ""))) == i]
                rows_.append((i, a, b, "、".join(f.get("fid", "") for f in fs)))
                why += [f"{i} {x}" for x in self.not_minor(a, b, fs, resp)]
            if len(rows_) > MINOR_BLOCKS:
                why.append(f"改了 {len(rows_)} 块，超过 {MINOR_BLOCKS} 块")
            if best is None or len(why) < len(best[1]):
                best = rows_, why
        if best and best[1] and lost:
            best[1].append("有一次通过的抽查，查的那一稿没存快照，这里比的是更早的一稿，改动会显得偏多")
        if best:
            return best
        if lost:
            return [], ["上次抽查那一稿没存快照，比不了。把抽查后的改动退回去，译文和抽查记录的哈希对得上时 snapshot，再改一遍；或者直接再抽查"]
        return [], ["还没有通过的抽查"]

    def not_minor(self, a, b, fs, resp):
        if any(f["severity"] != "P3" for f in fs):
            yield "对应的意见是 P1 或 P2"
        elif any(resp.get(f.get("fid")) != "已改" for f in fs):
            yield "对应的意见没有“已改”记录"
        yield from self.not_small(a, b)

    def not_small(self, a, b):
        """这处改动为什么不算小改动；一条都没有就是小改动。只看文字，不看改动从哪里来。

        译者注另外比：把注换个位置，正文和注都没有改字。
        """
        notes = ["".join(REMARK.findall(s)) for s in (a, b)]
        yield from self.not_small_text(*(REMARK.sub("", s) for s in (a, b)))
        if notes[0] != notes[1]:
            yield from (f"译者注：{x}" for x in self.not_small_text(*notes))

    def not_small_text(self, a, b):
        n = sum(max(j - i, l - k) for tag, i, j, k, l in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if tag != "equal")
        if n > MINOR_CHARS:
            yield f"改了 {n} 个字，超过 {MINOR_CHARS} 个"
        guard = self.guard + [w for ws in self.limiters.values() for w in ws if len(w) > 1]
        x, y = (FIXED.sub("〇", s.replace("已经", "已").replace("多半", "多")) for s in (a, b))
        # 单字在去掉固定词以后比，多字的词照原文比
        moved = [w for w in dict.fromkeys(guard) if (x.count(w) != y.count(w) if len(w) == 1 else a.count(w) != b.count(w))]
        if moved:
            yield f"动了表示否定、因果、程度或把握的字词：{'、'.join(moved)}"
        # 数词逐个比；阿拉伯数字整个比
        if any(re.findall(p, x) != re.findall(p, y) for p in (r"\d+(?:[.,，]\d+)*", r"[一二两兩三四五六七八九十百千万萬亿億半]")):
            yield "动了数字"
        # “一支”去掉了不比，但“一支”换成“几支”“每支”要拦
        elif any((a.count("一" + c) - b.count("一" + c)) * (len(re.findall(f"(?<!少)[几数多每各]{c}", a)) - len(re.findall(f"(?<!少)[几数多每各]{c}", b))) < 0
                 for c in COUNTER):
            yield "“一”和“几”“多”“每”之类互换"
        # 断句一变，“因为”“如果”管到哪里也会变
        if re.findall("[。；！？：]", a) != re.findall("[。；！？：]", b):
            yield "动了句号、分号、冒号等断句的标点"

    def minor_ok(self, unit):
        """现在这一稿和上次抽查的只差登记过的小改动。改动合不合条件每次重算，不只看有没有登记。"""
        h = self.unit_hash(unit)
        path = self.root / "reviews" / f"{unit}.minor.json"
        done = any(r["hash"] == h for r in verify(path, rows(path), ["hash", "reason"]))
        return done and not self.minor(unit)[1]

    def review(self, unit, name):
        path = self.root / "reviews" / f"{unit}.{name}.json"
        data = rows(path)
        if name in ("A", "B") or name.startswith("recheck."):
            verify(path, data, ["id", "result"], {"result": {"有问题", "无问题", "存疑"}})
            verify(path, [f for r in data for f in r.get("findings", [])], ["fid", "severity"], {"severity": SEVERITY, "category": CATEGORY})
        elif name in ("verdicts", "verdicts2", "rejudge"):
            verify(path, data, ["fid", "verdict"], {"verdict": VERDICT})
        elif name == "responses":
            verify(path, data, ["fid", "action"], {"action": {"已改", "不改"}})
        return data

    def findings(self, unit):
        """{意见编号: 意见}，每条带上所在块的编号。补查（recheck）的意见和审校意见一样要核验、处理。"""
        found = {}
        for data in [self.review(unit, n) for n in ("A", "B", *self.rechecks(unit))]:
            for r in data:
                for f in r.get("findings", []):
                    if f["fid"] in found:
                        die(f"{unit} 的审校记录里意见编号重复：{f['fid']}；每条意见要有自己的编号")
                    found[f["fid"]] = {"id": r["id"], **f}
        return found

    def rechecks(self, unit):
        return sorted(p.name[len(unit) + 1:-5] for p in (self.root / "reviews").glob(f"{unit}.recheck.*.json"))

    def spot_findings(self, unit):
        """各次抽查报出的意见 {意见编号: 意见}。通过了也要逐条处理，不然会留在稿子里。"""
        found = {}
        for p in sorted((self.root / "reviews").glob("*.spotcheck.*.json")):
            m = re.fullmatch(r"(.+)\.spotcheck\.(revised|clean)\.\d+\.json|(final)\.spotcheck\.\d+\.json", p.name)
            if not m or m[1] not in (None, unit):
                continue
            for n, f in enumerate(self.spot(p, m[2] or m[3])["findings"], 1):
                fid = f.get("fid") or ""
                i = f.get("id") or re.sub(r"-[SCF]\d+-\d+$", "", fid)
                if i not in self.unit_of:
                    die(f"{p.name} 第 {n} 条意见的编号 {fid!r} 对不上任何块，应写成 <块编号>-S、C 或 F<次数>-<序号>")
                if self.unit_of[i] == unit:
                    if fid in found:
                        die(f"{unit} 的抽查记录里意见编号重复：{fid}")
                    found[fid] = {"id": i, **f}
        return found

    def spot_todo(self, unit):
        """还没处理完的抽查意见 {意见编号: 原因}。"""
        rul = self.root / "rulings.md"
        rulings = rul.read_text(encoding="utf-8") if rul.exists() else ""
        resp = {r["fid"]: r for r in self.review(unit, "responses")}
        again = {v["fid"]: v["verdict"] for v in self.review(unit, "rejudge")}
        todo = {}
        for fid, f in self.spot_findings(unit).items():
            r, major = resp.get(fid), f["severity"] in ("P1", "P2")
            if fid in rulings or (r and r["action"] == "已改"):
                continue
            if not r:
                todo[fid] = "没有处理记录"
            elif not r.get("reason"):
                todo[fid] = "不改，但没写理由"
            elif again.get(fid) == "成立":
                todo[fid] = "复判意见成立，须修改"
            elif major and again.get(fid) != "不成立":
                todo[fid] = "不改，待复判"
        return todo

    def judge(self, unit):
        """按核验结论给意见分组：open 待核验，doubt 待二次核验，split 两次存疑待裁定，valid 成立。"""
        # 精简流程只有 A 审校，意见不经核验，直接由译者回查
        short = self.process == "精简"
        v1, v2 = ({v["fid"]: v["verdict"] for v in self.review(unit, n)} for n in ("verdicts", "verdicts2"))
        out = {"open": [], "doubt": [], "split": [], "valid": []}
        for fid in self.findings(unit):
            v = "成立" if short else v1.get(fid)
            if v is None:
                out["open"].append(fid)
            elif v == "存疑" and fid not in v2:
                out["doubt"].append(fid)
            elif v == "存疑" and v2[fid] == "存疑":
                out["split"].append(fid)
            elif (v2[fid] if v == "存疑" else v) == "成立":
                out["valid"].append(fid)
        return out

    def rejudge_needed(self, unit):
        """译者不采纳、按规则要复判的意见。"""
        valid, found = self.judge(unit)["valid"], self.findings(unit)
        resp = {r["fid"]: r for r in self.review(unit, "responses")}
        refused = [f for f in valid if resp.get(f, {}).get("action") == "不改"]
        every = valid and self.process != "精简" and len(refused) / len(valid) >= 0.3
        return [f for f in refused if every or found[f]["severity"] in ("P1", "P2")]

    def elsewhere(self, mid, chapter):
        """这条冷读标记的块在别的章里。"""
        i = re.sub(r"-R-\d+$", "", mid)
        return i in self.unit_of and i not in self.chapter_ids.get(chapter, [])

    def coldread(self, chapter):
        path = self.root / "reviews" / f"{chapter}.coldread.json"
        data = load(path)
        if data is None:
            return None
        if not isinstance(data, dict):
            die(f"{path} 应是含 marks 和 summaries 的对象，格式见 formats.md")
        enums = {"severity": SEVERITY, "category": CATEGORY, "resolution": {"译文问题", "原文本身就难", "冷读误读"}}
        # 各单元的回查结论分开写，几个译者并行时不会互相覆盖；也认直接填在冷读记录里的
        done = {}
        for u in dict(self.chapters).get(chapter, []):
            f = self.root / "reviews" / f"{u}.marks.json"
            # 一个单元可以装几章，别的章的标记留给那一章
            done.update({m["mid"]: m for m in verify(f, rows(f), ["mid", "resolution"], enums) if not self.elsewhere(m["mid"], chapter)})
        marks = [{**m, **done.pop(m.get("mid"), {})} for m in data.get("marks", [])]
        if late := [x for x in done if re.search(r"-T\d+-\d+$", x)]:
            die(f"{'、'.join(late)} 是全书连读的标记，结论直接写进 reviews/final.readthrough.<n>.json 里对应的那一条，不写进 marks.json")
        if done:
            die(f"{chapter} 的冷读记录里没有这些标记，却有回查结论：{'、'.join(done)}")
        data["marks"] = verify(path, marks, ["mid", "id", "type"], {"type": {"读不懂", "读着绊", "像是错了", "不知是什么"}, **enums})
        verify(path, [m for m in marks if m.get("resolution") == "译文问题"], ["category", "severity"])
        verify(path, data.get("summaries", []), ["section", "reader_summary"])
        return data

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
        """每类抽查的最后一次记录。旧项目把各次记录追加在同一个 spotcheck.json 里，也认，标上 old。"""
        last = {s.get("kind"): {**s, "old": True} for s in self.review(unit, "spotcheck")}
        found = []
        for p in (self.root / "reviews").glob(f"{unit}.spotcheck.*.json"):
            m = re.fullmatch(re.escape(unit) + r"\.spotcheck\.(revised|clean)\.(\d+)\.json", p.name)
            if not m:
                die(f"{p.name} 的文件名不对，应为 {unit}.spotcheck.revised.<n>.json 或 .clean.<n>.json")
            found.append((int(m[2]), m[1], p))
        for _, kind, p in sorted(found):
            last[kind] = self.spot(p, kind)
            if kind == "revised" and unit not in last[kind]["hashes"]:
                die(f"{p.name} 的 hashes 里没有 {unit}")
        return last

    def spot(self, path, kind):
        s = load(path)
        if not isinstance(s, dict):
            die(f"{path.name} 应是单个对象，格式见 formats.md")
        verify(path, [s], ["kind", "sampled", "findings", "passed"] + (["hashes"] if kind != "clean" else []), {"kind": {kind}})
        fs = [f for f in verify(path, s["findings"], ["severity"], {"severity": SEVERITY}) if f.get("introduced", True)]
        p1, p2 = (sum(f["severity"] == x for f in fs) for x in ("P1", "P2"))
        if s["passed"] is True and (p1 or p2 > (1 if kind == "clean" else 2)):
            die(f"{path.name} 写着通过，但列了 {p1} 条 P1、{p2} 条 P2，超过通过标准（unit-cycle.md 步骤 5）")
        if s["passed"] not in (True, False):
            die(f"{path.name} 的 passed 应是 true 或 false")
        return s

    def gloss(self, t):
        """这个词条首现处要加的括注；不要括注或还没定的返回空串。"""
        g = (t.get("gloss_at_first") or "").strip()
        return "" if g == NO_GLOSS else g

    def undecided(self, ids=None):
        """要不要首现括注还没定的词条；给了 ids，只看原文在这些块里出现的。"""
        out = [t for t in self.terms if not (t.get("gloss_at_first") or "").strip()]
        if ids is None:
            return out
        text = "\n".join(term_text(self.src[i].get("text", "")) for i in ids).lower()
        return [t for t in out if (en := t["en"].lower()) in text and re.search(rf"(?<!\w){re.escape(en)}(?!\w)", text)]

    def order(self):
        """全书阅读顺序里要译的块。"""
        return list(dict.fromkeys(i for _, us in self.chapters for u in us for i in self.units[u] if self.src[i]["type"] in TRANSLATE))

    def places(self, zh, text):
        """译名在一段译文里单独出现的位置。落在更长的译名里、或只是书名一部分的不算。"""
        if zh not in text:
            return []
        longer = [t["zh"] for t in self.terms if zh in t["zh"] and t["zh"] != zh and t["zh"] in text]
        spans = [m.span() for z in longer for m in re.finditer(re.escape(z), text)]
        if "《" not in zh:
            spans += [m.span() for m in re.finditer("《[^《》]*》", text) if m[0] != f"《{zh}》"]
        return [m.start() for m in re.finditer(re.escape(zh), text) if not any(a <= m.start() and m.end() <= b for a, b in spans)]

    def first_use(self, t, zh, order):
        """首现括注该插的 (块编号, 位置)。zh 是 {块编号: 译文}。

        取正文段落、引文、列表里第一次单独出现、又不在括号里的地方。最早那次落在括号或图表题里、正文那次又在 NEAR 块以外的，
        仍用最早那次，免得读者先见到陌生名字、隔很久才见到原文。标题里的总往后顺延，除非正文里没有。原注不算。
        几个词条共用一个译名的，只认原文里有这个英文词的块，不然会插成别的词的原文。别的词条不这样限制：
        原文常写缩写和变体（ARM、asset-backed bonds），一限制，括注会落到读者早已见过这个词之后。
        """
        shared = any(x is not t and x["zh"] == t["zh"] and x["en"].lower() != t["en"].lower() for x in self.terms)
        spare = None
        for n, i in enumerate(order):
            if spare and spare[2] is not None and n - spare[2] > NEAR:
                break
            b, text = self.src[i], zh.get(i, "")
            if b["type"] == "note" or t["zh"] not in text or (shared and not english(t["en"], b["text"])):
                continue
            inside = [m.span() for m in PAREN.finditer(text)]
            for at in self.places(t["zh"], text):
                if b["type"] in BODY and not any(x <= at < y for x, y in inside):
                    return i, at
                if spare is None or (spare[2] is None and b["type"] != "heading"):
                    spare = (i, at, None if b["type"] == "heading" else n)
        return spare[:2] if spare else (None, None)

    @staticmethod
    def after_quote(text, at, zh):
        """译名外面正好套着一层引号的，括注放在引号外。返回插入位置。"""
        end = at + len(zh)
        return end + 1 if at and text[at - 1] + text[end:end + 1] in ("“”", "‘’", "「」", "『』") else end

    @staticmethod
    def gloss_forms(t, g):
        """译名带括注的几种写法。"""
        return [t["zh"] + q + g for q in ("", "”", "’", "」", "』")]

    def pending(self):
        """两种地区使用同一标准，已定但没有依据的词条也要补查。"""
        return [t for t in self.terms if t.get("status") in ("待定", "存疑") or missing_source(t)]

    def candidates(self, unit):
        """译者交了、统筹还没处理的术语候选：不在术语表里，也没标“不收”。"""
        path = self.root / "notes" / f"{unit}.term_candidates.jsonl"
        known = {(t["en"].lower(), t.get("domain", "")) for t in self.terms}
        names = {en for en, _ in known}
        out = []
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines() if path.exists() else [], 1):
            if not line.strip():
                continue
            try:
                c = json.loads(line)
                en = c["en"]
            except (ValueError, KeyError, TypeError):
                die(f"{path.name} 第 {n} 行不是合格的术语条目，格式见 formats.md")
            if c.get("status") == "不收":
                if not c.get("reason"):
                    die(f"{path.name} 第 {n} 行（{en}）标了“不收”，但没写 reason")
                continue
            # 老候选没写领域时沿用按英文匹配的办法。新领域必须另定译名。
            domain = c.get("domain")
            if en.lower() not in names or (domain and (en.lower(), domain) not in known):
                out.append(c)
        return out

    def unsettled(self, unit):
        """本单元还没定稿的译名：原文里出现的待定、存疑词条，加上译者交了、统筹还没处理的候选。"""
        if unit in self._unsettled:
            return self._unsettled[unit]
        out = self._unsettled[unit] = []
        ids = set(self.units[unit])
        text = "\n".join(term_text(self.src[i]["text"]) for i in self.need(unit)).lower()
        for t in self.pending():
            en = t["en"].lower()
            # 先查子串再用正则：待定的词条上千时，逐条跑正则太慢
            if t.get("first_occurrence") in ids or (en in text and re.search(rf"(?<!\w){re.escape(en)}", text)):
                reason = "缺出处" if missing_source(t) else t["status"]
                out.append(f"译名{reason}：{t['en']} → {t['zh']}")
        out += [f"候选还没处理：{c['en']} → {c.get('zh', '')}" for c in self.candidates(unit)]
        return out

    def final_spot(self, unit):
        """查过本单元的最后一次统稿改动抽查。统稿抽查可以分单元派，最后一份未必查了这个单元。"""
        found = [(int(m[1]), p) for p in (self.root / "reviews").glob("final.spotcheck.*.json")
                 if (m := re.fullmatch(r"final\.spotcheck\.(\d+)\.json", p.name))]
        for _, p in sorted(found, reverse=True):
            s = self.spot(p, "final")
            if unit in s["hashes"]:
                return s
        return {}


# 全角括号，里面可以再套一层
PAREN = re.compile(r"（[^（）]*(?:（[^（）]*）[^（）]*)*）")
# 首现括注最多往后顺延几块
NEAR = 5
# 查短词时认得的词尾。长词不限词尾：ergodicity 的写法多，heuristic 也算见到 heuristically
TAIL = r"(?:s|es|ed|d|ing|ly|['’]s|s['’])?(?!\w)"


# 只认词外成对的强调标记。下划线是正则的词字符，不能把标识符里的下划线也当作分隔符。
EMPHASIS = re.compile(
    r"(?P<code>`+).*?(?P=code)(?!`)"  # 跳过行内代码
    r"|(?<![\w\\])(?P<mark>_{1,3}|\*{1,3})(?![_*\s])(?P<body>.+?)(?<![_*\s\\])(?P=mark)(?!\w)",
    re.S,
)


def term_text(text, *, keep_offsets=False):
    """仅在术语匹配时忽略强调标记。需要返回原文位置时，用等宽空格占位。"""
    if "_" not in text and "*" not in text:
        return text

    def unwrap(m):
        if m["code"]:
            return m[0]
        pad = " " * len(m["mark"]) if keep_offsets else ""
        return pad + m["body"] + pad

    return EMPHASIS.sub(unwrap, text)


def loose(en):
    """buy side 也认 buy-side，撇号直的弯的都认。"""
    return re.sub(r"['’]", "['’]", re.sub(r"(?:\\ |\\-)+", lambda m: r"[\s-]+", re.escape(en)))


def english(en, text, longer=()):
    """英文词在原文里单独出现的位置。只有几个字母的要整个词对上，免得 art 配到 article；落在更长的词条里的不算。"""
    return _english(en, term_text(text, keep_offsets=True), longer)


def _english(en, text, longer):
    """在已处理强调标记的文本里匹配，全书扫描时每块只处理一次。"""
    rx = rf"(?<!\w){loose(en)}{TAIL if len(en) <= 7 else ''}"
    spans = [m.span() for x in longer for m in re.finditer(rf"(?<!\w){loose(x)}", text, re.I)]
    # 大写开头的是专名，不认小写的普通词：Universa 不该配到 universal
    return [m.start() for m in re.finditer(rx, text, re.I) if (m[0][0].isupper() or not en[0].isupper()) and not any(a <= m.start() and m.start() + len(en) <= b for a, b in spans)]


# 美元符号也用来写金额：成对的 $ 里侧不留空白、后面不跟数字，才当公式
MATH = re.compile(r"https?://[^\s)）]+|\$(?!\s)[^$]+(?<!\s)\$(?!\d)|:(?:eqref|numref|citet|citep|ref):`[^`]+`|⟦[^⟧\n]+⟧")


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
    ok = {(w["id"], w["snippet"], w.get("zh_hash")) for w in book.waivers if w["check"] == "缺译"}
    bad = [(i, why) for i, why in untranslated(book, unit) if not {(i, why, h(zh.get(i, {}).get("zh", ""))) for h in (waiver_hash, zh_hash)} & ok]
    if bad:
        return "步骤1 翻译不全", [f"{i} {why}" for i, why in bad]
    short = book.process == "精简"
    names = book.unsettled(unit)
    # 还没审校的，先定译名；审校过才冒出来的，不遮住后面的进度，但不算完成
    if names and not any(book.review(unit, x) for x in "AB"):
        return NAMES, names
    need, missing = set(book.need(unit)), []
    for layer in "A" if short else "AB":
        recs = book.review(unit, layer)
        missing += [f"{i} 缺 {layer} 审校结论" for i in sorted(need - {r["id"] for r in recs})]
        missing += [f"{r['id']} {layer} 审校标了{r['result']}，但没有写意见" for r in recs
                    if r["result"] != "无问题" and not r.get("findings")]
    findings = book.findings(unit)
    if missing:
        return "步骤2 待审校", missing
    rul = book.root / "rulings.md"
    rulings = rul.read_text(encoding="utf-8") if rul.exists() else ""
    resp = {r["fid"]: r for r in book.review(unit, "responses")}
    again = {v["fid"]: v["verdict"] for v in book.review(unit, "rejudge")}
    got = book.judge(unit)
    valid = got["valid"]
    todo = [f"{f} 待核验" for f in got["open"]] + [f"{f} 待第二次核验" for f in got["doubt"]]
    todo += [f"{f} 两次存疑，待统筹裁定（裁定写进 rulings.md，注明 fid）" for f in got["split"] if f not in rulings]
    if todo:
        return "步骤3 待核验", todo
    todo = [f"{f} 没有处理记录" for f in valid if f not in resp]
    refused = [f for f in valid if f in resp and resp[f]["action"] == "不改"]
    todo += [f"{f} 不改，但没写理由" for f in refused if not resp[f].get("reason")]
    todo += [f"{f} 复判意见成立，须修改" for f in refused if again.get(f) == "成立"]
    now = book.trans(unit)[0]
    before = [{b["id"]: b.get("zh") for b in load(p)["blocks"]} for _, p in book.snapshots(unit)]
    owner = {f: x["id"] for f, x in findings.items()}
    for f in valid:
        if resp.get(f, {}).get("action") == "已改":
            quote = findings[f].get("zh_quote")
            still = f"；审校引的“{quote}”仍在译文里" if quote and quote in now.get(owner[f], {}).get("zh", "") else ""
            if not before:
                todo.append(f"{f} 写着已改，但没有修订前快照可比对{still}")
            elif all(s.get(owner[f]) == now.get(owner[f], {}).get("zh") for s in before):
                todo.append(f"{f} 写着已改，但 {owner[f]} 的译文与快照相同{still}")
    revise = bool(todo)
    todo += [f"{f} 不改，待复判" for f in book.rejudge_needed(unit) if again.get(f) in (None, "存疑") and f not in rulings]
    if todo:
        return "步骤4 待修订" if revise else "步骤4 待复判", todo
    spots = book.spots(unit)
    todo = [f"{label}{'未通过' if k in spots else '未做'}" for k, label in
            (("revised", "修订后抽查"), ("clean", "“无问题”块复审")) if not (short and k == "clean") and not spots.get(k, {}).get("passed")]
    left = [f"抽查意见 {f}（{book.spot_findings(unit)[f]['severity']}）{why}" for f, why in book.spot_todo(unit).items()]
    clean = [f["severity"] for f in spots.get("clean", {}).get("findings", []) if f.get("introduced", True)]
    if clean and not short and spots["clean"]["passed"] and not book.rechecks(unit):
        left.append("“无问题”块复审查出了问题，还没派补查（E.9）")
    if todo:
        return "步骤5 待抽查", todo + left
    if left:
        return SPOT_LEFT, left
    if not spots["revised"].get("old"):
        seen = book.spotted(unit)
        if book.unit_hash(unit) not in [h for h, _, _ in seen] and not book.minor_ok(unit):
            n = max((n for _, _, n in seen if n is not None), default="<上次抽查那一稿的快照>")
            tip = f"译文和抽查时的不一致：改动再抽查一次（--since {n}）"
            if not book.minor(unit)[1]:
                tip += "；改动很小，也可以对照原文核过，用 minor 登记"
            return STALE, [tip]
    if names:
        return NAMES, names
    return "单元完成", []


def only_p3(book, unit):
    s = book.spots(unit)["revised"]
    return bool(s.get("findings")) and all(f["severity"] == "P3" for f in s["findings"])


def chapter_progress(book, ch, units):
    stages = {u: progress(book, u)[0] for u in units}
    cr = book.coldread(ch)
    # 冷读回查本来就要改译文，改后到抽查前，仍要看得到还没回查的标记
    # 抽查通过、只剩 P3 的，改完可以先冷读，留到冷读回查后一起抽查
    if any(s != "单元完成" and not (cr and s in (STALE, SPOT_LEFT)) and not (s == STALE and only_p3(book, u)) for u, s in stages.items()):
        return "单元未完成", []
    if not cr or not cr.get("summaries"):
        return "待冷读", [f"{u} 有零星改动，留到冷读回查后一起抽查" for u, s in stages.items() if s == STALE]
    todo = []
    resp = {r["fid"]: r for u in units for r in book.review(u, "responses")}
    for m in cr.get("marks", []):
        if not m.get("resolution"):
            todo.append(f"{m['mid']} 未回查")
        elif m["resolution"] == "译文问题" and m.get("severity") in ("P1", "P2") and resp.get(m["mid"], {}).get("action") != "已改":
            todo.append(f"{m['mid']} 判为译文问题（{m['severity']}），没有“已改”记录")
    expected = book.section_ranges[ch]
    counts = collections.Counter(str(s["section"]) for s in cr["summaries"])
    todo.extend(f"缺少复述：{section}" for section in expected if section not in counts)
    for section, count in counts.items():
        if section not in expected:
            todo.append(f"多余复述：{section}")
        if count > 1:
            todo.append(f"重复复述：{section}")
    for s in cr["summaries"]:
        if not isinstance(s["reader_summary"], str) or not s["reader_summary"].strip():
            todo.append(f"复述为空：{s['section']}")
        elif s.get("matches_notes") is None:
            todo.append(f"{s['section']} 复述未与 chapter_notes 对照")
        elif s["matches_notes"] is False and not s.get("resolution"):
            todo.append(f"{s['section']} 复述对不上，待回查（回查后在该条写 resolution）")
    todo += [f"{u} {'改动待抽查' if s == STALE else '抽查意见待处理'}" for u, s in stages.items() if s != "单元完成"]
    return ("待回查", todo) if todo else ("完成", [])


def cmd_status(book, a):
    if not a.unit:
        print(f"目标地区：{book.locale_name}（{book.target_locale}）")
    if book.pending():
        print(f"术语表还有 {len(book.pending())} 条译名没定稿：不能统稿，全书不算完成（terms --pending 列出）")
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
            stale = f"；术语表版本 {old}，当前 {book.gver}" if s != "单元完成" and old is not None and book.gver is not None and old != book.gver else ""
            if s == "单元完成" and book.spots(u)["revised"].get("old"):
                stale += "；抽查记录是旧格式，查不出抽查后有没有再改"
            print(f"  {u}: {s}{f'（{len(t)} 项）' if t else ''}{stale}")
    return 1 if lost else 0


def words(en):
    return len(re.findall(r"[A-Za-z][A-Za-z'’-]*", prose(en)))


# 译者注，里面可以再套一层括号；括号里只有外文的括注，如“（John Polkinghorne）”
REMARK = re.compile(r"（(?:译者注|譯者註)：[^（）]*(?:（[^（）]*）[^（）]*)*）")
FOREIGN = re.compile(r"（[^（）\u4e00-\u9fff]*[A-Za-z][^（）\u4e00-\u9fff]*）")


def bare(zh):
    """去掉译者注和外文括注。这些是译者加的，不该算进译文长短。"""
    return FOREIGN.sub("", REMARK.sub("", zh))


def ratio(en, zh):
    return len(re.findall(r"[一-鿿]", prose(bare(zh)))) / words(en)


def notes_in(b, text):
    """注号序列：优先取 html 里的 <sup>，译文取 <sup> 或 Unicode 上标。"""
    found = re.findall(r"<sup[^>]*>(?:<[^>]+>)*\s*(\d+)", b.get("html", "") or "") or re.findall(r"<sup[^>]*>(?:<[^>]+>)*\s*(\d+)", text)
    sup = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")
    return found or [m.translate(sup) for m in re.findall(r"[⁰¹²³⁴⁵⁶⁷⁸⁹]+", text)]


def hanzi(n):
    """只有一位有效数字的整数写成汉字：10000 → 万，500 → 五百。别的返回原样。"""
    m = re.fullmatch(r"([1-9])(0{1,5})", n)
    if not m:
        return n
    unit = ["十", "百", "千", "万", "十万"][len(m[2]) - 1]
    return unit if m[1] == "1" else "一二三四五六七八九"[int(m[1]) - 1] + unit


def rewritten(en, n, zh):
    """数字 n 不在译文里，是不是只换了写法。n 的每一处都要对得上。

    认得的：1960s 写成“20世纪60年代”，2000s 写成“21世纪”，30,000 写成“3万”，more than $20 billion 写成“200多亿”，
    $200 to $400 billion 写成“2000亿～4000亿”，1-in-10,000 写成“万分之一”。
    """
    zh = zh.translate(TW_NUMBERS)
    over = re.search(r"\b(?:more than|over|above|upwards? of|exceed\w*|at least|plus)\b", en, re.I)
    big = [float(x) * SCALE[k] for x, k in re.findall(rf"(\d+(?:\.\d+)?)\s*{'[多余]?' if over else ''}(万亿|亿|万)", zh)]
    unit = "(thousand|million|billion|trillion)\\b"
    odds = [m.span(k) for m in re.finditer(r"(?<![\d.,])(1)[\s-]in[\s-](\d+)(?!\.?\d)", en) if f"{hanzi(m[2])}分之一" in zh for k in (1, 2)]
    for m in re.finditer(rf"(?<![\d.]){re.escape(n)}(?!\.?\d)(['’]?s\b)?(?:[\s-]+{unit}|(?=\s*(?:to|-|–|—)\s*\$?\d[\d.]*\s+{unit}))?", en):
        if (m.start(), m.start() + len(n)) in odds:
            continue
        if m[1] and n == "2000":
            if not re.search(r"21\s*世纪", zh):
                return False
        elif m[1]:
            d = re.fullmatch(r"(\d\d)([1-9])0", n)
            if not (d and re.search(rf"{int(d[1]) + 1}\s*世纪", zh) and re.search(rf"(?<!\d){d[2]}0\s*年代", zh)):
                return False
        elif not any(math.isclose(float(n) * SCALE.get(m[2] or m[3], 1), x) for x in big):
            return False
    return True


def taiwan_alarms(book, i, zh):
    covered = set()
    for m in book.tw_pattern.finditer(zh):
        covered.update(range(*m.span()))
        word = m[0]
        context = zh[max(0, m.start() - 8):m.end() + 8]
        yield i, "地区用字", f"{context}：核对「{word}」是否用「{book.tw_forms[word]}」"
    # 常见残字只提示，尤其是一简对多繁的字，不能自动替换。
    for m in re.finditer("[这们说话书读国时会个为发过还没进实让问学应译页图写简体开关间条点电网车门风买卖听见从来几对样经长数万亿质约线观现机动总认无业产带标记检验录钟头边达转师场规类与种软词语爱乐]", zh):
        if m.start() in covered:
            continue
        yield i, "简体残字", f"{zh[max(0, m.start() - 8):m.end() + 8]}：核对「{m[0]}」"
    if re.search("[“”]|‘[^’\n]+’", zh):
        yield i, "引号", "横排引号用「」和『』，原样引文除外"


def alarms(book, unit):
    for i, why in untranslated(book, unit):
        yield i, "缺译", why
    tr, _ = book.trans(unit)
    old, _ = book.trans(unit, "translations_old")
    limiters = book.limiters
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
        plain = re.sub(r"</?(?:em|i|b|strong)\b[^>]*>", "", plain)
        plain, flat = re.sub(r"(?<=\d),(?=\d{3})", "", plain), re.sub(r"(?<=\d)[,，](?=\d{3})", "", zh)
        have = re.findall(r"\d+(?:\.\d+)?", flat)
        for n in dict.fromkeys(re.findall(r"\d+(?:\.\d+)?", plain)):
            if n not in have and not rewritten(plain, n, flat):
                yield i, "数字", n
        if book.target_locale == "zh-TW":
            yield from taiwan_alarms(book, i, re.sub(r"`[^`]*`|<[^>]*>", " ", prose(zh)))
        for x in dict.fromkeys(re.findall(r"(?<![\d,，.])\d[,，]\d{3}(?![\d,，])", prose(zh))):
            if book.target_locale == "zh-CN":
                yield i, "数字分节", f"{x}：四位数不分节"
            elif "，" in x:
                yield i, "数字分节", f"{x}：千分位用半角逗号"
        hedged = NOT_LIMITING.sub(" ", en)
        for w, says in limiters.items():
            # 大写的 May 是月份
            if re.search(rf"\b(?:{FORMS.get(w, re.escape(w))})\b", hedged, 0 if w == "may" else re.I) and not any(s in zh for s in says):
                yield i, "限定语", w
        for t in book.terms:
            for x in t.get("banned", []):
                if x in zh and re.search(rf"\b{re.escape(t['en'])}", en, re.I):
                    yield i, "术语", f"{t['en']} 用了禁用译法“{x}”，应为“{t['zh']}”"
        for x in book.work_notes:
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
    waived = {(w["id"], w["check"], w["snippet"], w.get("zh_hash")) for w in book.waivers}
    before = {k[:3] for k in waived}
    n, kinds = 0, collections.Counter()

    def show(check, **row):
        nonlocal n
        n += 1
        kinds[check] += 1
        if n <= MAX_ALARMS:
            print(json.dumps({**row, "check": check}, ensure_ascii=False))

    units = [u for u in book.pick(a.unit) if (book.root / "translations" / f"{u}.json").exists()]
    for u in units:
        tr, _ = book.trans(u)
        for i, check, snippet in alarms(book, u):
            text = tr.get(i, {}).get("zh", "")
            h = waiver_hash(text)
            # 旧书的豁免记的是连注一起算的哈希，也认
            if not {(i, check, snippet, h), (i, check, snippet, zh_hash(text))} & waived:
                show(check, unit=u, id=i, snippet=snippet, zh_hash=h, **({"stale": True} if (i, check, snippet) in before else {}))
    for ch, names in book.chapters:
        if set(names) <= set(units):
            mine = set(book.chapter_ids[ch])
            en = sum(book.src[i]["text"].count(";") for u in names for i in book.need(u) if i in mine)
            zh = sum(REMARK.sub("", b.get("zh", "")).count("；") for u in names for i, b in book.trans(u)[0].items() if i in mine)
            if zh > en:
                show("分号", chapter=ch, snippet=f"中文 {zh} 个，原文 {en} 个")
    if not a.unit:
        # 译文里保留的外文，撇号直的弯的混着用；只报少的那种
        curl = {"'": [], "’": []}
        for u in units:
            for i, b in book.trans(u)[0].items():
                if i in book.src and book.src[i]["type"] in TRANSLATE and not b.get("keep_original"):
                    for q in set(re.findall(r"(?<=[A-Za-z])['’](?=[A-Za-z])", re.sub(r"`[^`]*`|<[^>]*>", "", prose(b.get("zh", ""))))):
                        curl[q].append(i)
        few = min(curl, key=lambda q: len(curl[q]))
        if all(curl.values()):
            show("撇号", snippet=f"外文里的撇号两种写法混用，用“{few}”的较少：{'、'.join(curl[few])}")
        for t in book.terms:
            if missing_source(t):
                show("术语出处", term=t["en"], snippet="状态已定但出处为空")
    if n > MAX_ALARMS:
        print(f"只列了前 {MAX_ALARMS} 条，其余用 --unit 分单元看。各项合计：{dict(kinds)}", file=sys.stderr)
    print(f"检查 {len(units)} 个单元，未豁免报警 {n} 条", file=sys.stderr)
    return 1 if n else 0


def changes(a, b, around=4):
    """两稿之间改了哪几处，每处带几个字的前后文。"""
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    return "；".join(f"“{a[max(0, i - around):j + around]}”→“{b[max(0, k - around):l + around]}”" for _, i, j, k, l in ops)


def cmd_rewaive(book, a):
    """译文一改，豁免就按哈希失效。同一块、同一检查、同一片段的，看过现在的译文后可以照原理由续批。"""
    known = {(w["id"], w["check"], w["snippet"]): w for w in book.waivers}
    waived = {(*k, w.get("zh_hash")) for w in book.waivers for k in [(w["id"], w["check"], w["snippet"])]}
    stale, old = [], {}
    for u in book.pick(a.unit):
        tr = book.trans(u)[0]
        for i, check, snippet in alarms(book, u):
            zh = tr.get(i, {}).get("zh", "")
            if (i, check, snippet) in known and not {(i, check, snippet, h(zh)) for h in (waiver_hash, zh_hash)} & waived:
                was = known[i, check, snippet]
                stale.append(({**was, "zh_hash": waiver_hash(zh), "date": datetime.date.today().isoformat()}, zh))
                drafts = [book.snapshot(u, n).get(i, "") for n, _ in reversed(book.snapshots(u))]
                old[i, check, snippet] = next((x for x in drafts if was.get("zh_hash") in (waiver_hash(x), zh_hash(x))), None)
    ids = {w["id"] for w, _ in stale}
    for i in a.ids or []:
        if i not in ids:
            die(f"{i} 没有失效的豁免；现有：{', '.join(sorted(ids)) or '无'}")
    if a.ids:
        new = [w for w, _ in stale if w["id"] in a.ids]
        path = book.root / "waivers.jsonl"
        text = path.read_text(encoding="utf-8")
        path.write_text(text + ("" if not text or text.endswith("\n") else "\n")
                        + "".join(json.dumps(w, ensure_ascii=False) + "\n" for w in new), encoding="utf-8")
        print(f"续批 {len(new)} 条")
        return 0
    for w, zh in stale:
        was = old.get((w["id"], w["check"], w["snippet"]))
        diff = f"\n  批豁免以后改了：{changes(was, zh)}" if was else ""
        print(f"{w['id']} {w['check']} {w['snippet']}\n  原理由：{w.get('reason', '')}{diff}\n  现译文：{zh}")
    print(f"失效的豁免 {len(stale)} 条", file=sys.stderr)
    return 0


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
        for name in ("A", "B", *book.rechecks(u)):
            for r in book.review(u, name):
                for f in r.get("findings", []):
                    # 漏译没有对应的译文片段，允许留空
                    zh = f.get("zh_quote")
                    test(f["fid"], r["id"], None if f.get("category") == "A4" and not zh else zh or "", f.get("en_quote") or None)
    for ch, names in book.chapters:
        if set(names) & set(units):
            for m in (book.coldread(ch) or {}).get("marks", []):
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
                zh += len(re.findall(r"[一-鿿]", prose(bare(b["zh"]))))
    if not en:
        die("这些单元里没有 40 个英文词以上的已译段落，算不出基线")
    print(f"{zh / en:.2f}")
    return 0


def tell_hashes(book, units):
    h = json.dumps({u: book.unit_hash(u) for u in units})
    print(f"译文哈希，照抄进抽查记录的 hashes：{h}", file=sys.stderr)


def final_changes(book, units, seed=None):
    """统稿改动 (改过的块, 其中动了措辞的, 要抽查的块)，按全书次序。"""
    changed, big = [], set()
    for u in units:
        snaps = book.snapshots(u)
        if not snaps:
            die(f"{u} 没有快照，看不出统稿改了哪些块；统稿动手前要先 snapshot；只抽已译的单元，加 --unit")
        before, now = book.snapshot(u, snaps[-1][0]), book.trans(u)[0]
        for i in book.need(u):
            old, new = before.get(i, ""), now.get(i, {}).get("zh", "")
            if old != new:
                changed.append(i)
                # 只加了外文括注的不算动措辞；括注对不对由 terms 查
                if any(book.not_small(FOREIGN.sub("", old), FOREIGN.sub("", new))):
                    big.add(i)
    small = [i for i in changed if i not in big]
    n = min(len(small), max(10, math.ceil(len(small) * 0.05)))
    picked = big | set(random.Random(seed).sample(small, n))
    print(f"统稿改过 {len(changed)} 块：动了措辞的 {len(big)} 块全看，只加外文括注或改动很小的 {len(small)} 块抽 {n} 块", file=sys.stderr)
    return changed, big, [i for i in changed if i in picked]


def sample_final(book, a):
    units = book.pick(a.unit)
    print(*final_changes(book, units, a.seed)[2], sep="\n")
    tell_hashes(book, units)
    return 0


def cmd_sample(book, a):
    if a.kind == "final":
        return sample_final(book, a)
    u = book.pick(a.unit)[0]
    if a.kind == "revised":
        tell_hashes(book, [u])
    ids = book.need(u)
    if a.kind == "clean":
        flagged = {r["id"] for n in "AB" for r in book.review(u, n) if r.get("result") != "无问题"}
        n, pool = max(3, math.ceil(len(ids) * 0.05)), [i for i in ids if i not in flagged]
        # 先抽正文；正文不够数才用标题、图表题补足
        body = [i for i in pool if book.src[i]["type"] in BODY]
        if len(body) >= n:
            pool = body
        else:
            print(*sorted(body + random.Random(a.seed).sample([i for i in pool if i not in body], min(n, len(pool)) - len(body))), sep="\n")
            return 0
    else:
        # 先抽改过的块，不够再用其余块补足
        changed = []
        before = book.snapshot(u, a.since)
        if before:
            changed = [i for i in ids if book.trans(u)[0].get(i, {}).get("zh") != before.get(i)]
        # 改动不足 10 块的全看
        n, pool = max(5, math.ceil(len(ids) * 0.10), min(10, len(changed))), ids
        rnd = random.Random(a.seed)
        # 只加了外文括注的排在后面，不占动过措辞的块的名额
        now = book.trans(u)[0]
        light = [i for i in changed if FOREIGN.sub("", before.get(i, "")) == FOREIGN.sub("", now.get(i, {}).get("zh", ""))]
        heavy = [i for i in changed if i not in light]
        first = rnd.sample(heavy, min(n, len(heavy)))
        first += rnd.sample(light, min(n - len(first), len(light)))
        rest = [i for i in ids if i not in first]
        print(*sorted(first + rnd.sample(rest, min(n - len(first), len(rest)))), sep="\n")
        return 0
    print(*sorted(random.Random(a.seed).sample(pool, min(n, len(pool)))), sep="\n")
    return 0


def cmd_minor(book, a):
    bad = 0
    for u in book.pick(a.unit):
        changes, why = book.minor(u)
        if not changes and not why:
            print(f"{u}：抽查后没有再改")
            continue
        for i, old, new, fid in changes:
            print(f"[{i}] {f'照 {fid} 改' if fid else '不是照抽查意见改的'}\n原文：{book.src[i]['text']}\n抽查时：{old}\n现译文：{new}\n")
        if why:
            bad = 1
            print(f"{u}：要再抽查", *(f"  - {w}" for w in why), sep="\n")
        elif not a.reason:
            print(f"{u}：可以免去再抽查。逐条对照原文核过，再加 --reason 登记")
        elif book.minor_ok(u):
            print(f"{u}：已登记过")
        else:
            path = book.root / "reviews" / f"{u}.minor.json"
            path.write_text(json.dumps(rows(path) + [{"hash": book.unit_hash(u), "ids": [c[0] for c in changes], "reason": a.reason,
                                                      "date": datetime.date.today().isoformat()}], ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{u}：已登记 {len(changes)} 块")
    return bad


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


def italics(b):
    """原文里排成斜体的片段。只看 text 就看不出作者强调了哪个词。"""
    found = [re.sub(r"<[^>]+>", "", m).strip() for m in re.findall(r"<(?:i|em)\b[^>]*>(.*?)</(?:i|em)>", b.get("html") or "", re.S)]
    return [html.unescape(" ".join(x.split())) for x in found if re.search(r"\w", x)]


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
            if a.ids and i not in a.ids:
                continue
            if b["type"] in ("anchor", "image", "decoration"):
                # 给只看中文的人一个记号，免得以为块编号跳了是漏了一段
                if a.as_ == "zh" and b["type"] != "anchor":
                    print(f"（此处有{'图' if b['type'] == 'image' else '分隔符'}）\n")
                continue
            pre, todo = b.get("prefix", ""), b["type"] in TRANSLATE
            zh = tr.get(i, {}).get("zh", "") if todo else b["text"]
            if a.as_ == "zh":
                print(f"[{i}]\n{pre}{zh}\n")
            elif not todo:
                print(f"[{i}] {b['type']}，不译\n{b['text']}\n")
            else:
                marks = f"原文斜体：{'｜'.join(x)}\n" if (x := italics(b)) else ""
                old = "" if before is None else "修订前：和译文相同，这次没改\n" if before.get(i, "") == zh else f"修订前：{before.get(i, '')}\n"
                print(f"[{i}] {b['type']}\n原文：{b['text']}\n{marks}{old}译文：{zh}\n")
    return 0


def old_names(book):
    """译名改了以后，抄在守则、裁定里的旧译名不会跟着变，审校和译者照着读会改回去。只列出来，由统筹判断。"""
    n = 0
    for name in ("本书守则.md", "rulings.md", "decisions.md", "样板段落.md"):
        path = book.root / name
        for k, line in enumerate(path.read_text(encoding="utf-8").splitlines() if path.exists() else [], 1):
            for t in book.terms:
                for x in t.get("banned", []):
                    # 同一行也写着定译的，多半是在说“不用旧译名”；落在更长的译名里的是别的词
                    rest = line
                    for z in sorted({y["zh"] for y in book.terms if x in y["zh"] and y["zh"] != x}, key=len, reverse=True):
                        rest = rest.replace(z, "")
                    if x and x in rest and t["zh"] not in line:
                        n += 1
                        print(f"{name}:{k} “{x}”，{t['en']} 现在译“{t['zh']}”：{line.strip()[:80]}")
    print(f"可能还写着旧译名的 {n} 处", file=sys.stderr)
    return 0


def cmd_terms(book, a):
    if a.pending:
        rows = [f"{t['en']} → {t['zh']}（{'缺出处' if missing_source(t) else t['status']}）{t.get('source') or ''}" for t in book.pending()] if not a.unit else []
        for u in book.pick(a.unit):
            # 不给单元号时，术语表的条目上面已经列过，这里只补候选
            rows += [f"{u} {x}" for x in book.unsettled(u) if a.unit or x.startswith("候选")]
        print(*rows, sep="\n") if rows else None
        print(f"没定稿的译名 {len(rows)} 条", file=sys.stderr)
        return 1 if rows else 0
    if a.gloss:
        # 只列没定的，好逐条填；给了单元号，只列原文在这些单元里出现的
        todo = book.undecided([i for u in book.pick(a.unit) for i in book.need(u)] if a.unit else None)
        print(*(f"{t['en']} → {t['zh']}（{t.get('domain', '')}）" for t in todo), sep="\n") if todo else None
        print(f"没定要不要首现括注的词条 {len(todo)} 条：照守则的标准，要的写括注，不要的写“{NO_GLOSS}”", file=sys.stderr)
        return 1 if todo else 0
    if not a.term and (blank := book.undecided()):
        print(f"{len(blank)} 条没定要不要首现括注（空着不算“不要”），用 terms --gloss 列出", file=sys.stderr)
    if a.old:
        return old_names(book)
    order = book.order()
    zh = {i: b for u in book.units for i, b in book.trans(u)[0].items()}
    source = {i: term_text(book.src[i]["text"]) for i in order if i in zh}
    text = {i: b.get("zh", "") for i, b in zh.items()}
    n = 0
    for t in book.terms:
        if a.term and t["en"].lower() != a.term.lower():
            continue
        # “agent”落在“principal-agent problem”里的，归那一条管
        longer = [x["en"] for x in book.terms if t["en"].lower() in x["en"].lower() and x["en"].lower() != t["en"].lower()]
        hits = [i for i, s in source.items() if _english(t["en"], s, longer)]
        # 同一个词在几个领域各有译名时，用了其中任何一个都算用了定译；用得对不对由审校按语境规则判断
        ok_zh = [x["zh"] for x in book.terms if x["en"].lower() == t["en"].lower()]
        miss = [i for i in hits if not any(z in zh[i].get("zh", "") for z in ok_zh) and not zh[i].get("keep_original")]
        print(f"{t['en']} → {t['zh']}：原文出现 {len(hits)} 块，没用定译 {len(miss)} 块")
        if miss:
            n += 1
            print(f"  没用定译：{', '.join(miss)}")
        if g := book.gloss(t):
            first, _ = book.first_use(t, text, order)
            at = [i for i in order for x in book.gloss_forms(t, g) for _ in range(text.get(i, "").count(x))]
            if first is None:
                print("  译文里还没出现，暂不查括注")
                continue
            ok = at == [first]
            n += not ok
            print(f"  首现 {first}；括注“{g}”出现在 {at or '无'}{'' if ok else ' ← 应只在首现处'}")
    return 1 if n else 0


def cmd_score(book, a):
    """只数站得住的问题：核验成立的审校意见，加上冷读回查判为译文问题的标记。抽查和补查的记录不数。"""
    short = book.process == "精简"
    marks = collections.defaultdict(list)
    for ch, _ in book.chapters:
        for m in (book.coldread(ch) or {}).get("marks", []):
            if m.get("resolution") == "译文问题":
                marks[book.unit_of.get(m["id"])].append(m)
    scored = []
    for u in book.pick(a.unit):
        if not (book.root / "translations" / f"{u}.json").exists():
            continue
        got, found = book.judge(u), book.findings(u)
        extra = {f["fid"] for n in book.rechecks(u) for r in book.review(u, n) for f in r.get("findings", [])}
        got = {k: [f for f in v if f not in extra] for k, v in got.items()}
        found = {k: v for k, v in found.items() if k not in extra}
        valid = got["valid"]
        if short:
            # 精简流程没有核验：只数译者认了的，和复判成立的
            resp = {r["fid"]: r["action"] for r in book.review(u, "responses")}
            again = {v["fid"]: v["verdict"] for v in book.review(u, "rejudge")}
            valid = [f for f in valid if resp.get(f) == "已改" or again.get(f) == "成立"]
        items = [x for x in [found[f] for f in valid] + marks[u] if MQM.get(x.get("category"), "未分类")]
        sev = collections.Counter(x["severity"] for x in items)
        dims = collections.Counter(MQM.get(x.get("category"), "未分类") for x in items)
        n = sum(words(book.src[i]["text"]) for i in book.need(u))
        pending = len(got["open"] + got["doubt"] + got["split"]) if not short else len(found) - len(resp)
        scored.append((sum(WEIGHT[s] * c for s, c in sev.items()) / n * 1000 if n else 0.0, u))
        print(f"{u}: 罚分 {scored[-1][0]:.1f}（P1 {sev['P1']}，P2 {sev['P2']}，P3 {sev['P3']}；英文 {n} 词）"
              + (f"；{'，'.join(f'{k} {v}' for k, v in dims.most_common())}" if dims else "")
              + (f"；另有 {pending} 条意见还没有结论，罚分偏低" if pending > 0 else ""))
    if not a.unit and len(scored) > 1:
        vals = sorted(s for s, _ in scored)
        mid = (vals[(len(vals) - 1) // 2] + vals[len(vals) // 2]) / 2
        high = [u for s, u in scored if mid and s > 2 * mid]
        low = [u for _, u in sorted(scored)[:max(3, math.ceil(len(scored) * 0.10))]]
        print(f"全书 {len(scored)} 个单元，罚分中位数 {mid:.1f}")
        print(f"高于中位数两倍：{', '.join(high) or '无'}")
        print(f"漏查复核取样（罚分最低的 10%，不少于 3 个）：{', '.join(low)}")
    return 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["status", "check", "rewaive", "quotes", "baseline", "sample", "minor", "snapshot", "export", "terms", "score"])
    p.add_argument("book")
    p.add_argument("--unit", nargs="+")
    p.add_argument("--kind", choices=["revised", "clean", "final"])
    p.add_argument("--as", dest="as_", choices=["zh", "pair"])
    p.add_argument("--since", type=int, metavar="N", help="与快照 r<N> 比较；sample 默认取最早的快照")
    p.add_argument("--ids", nargs="+")
    p.add_argument("--seed", type=int)
    p.add_argument("--term")
    p.add_argument("--pending", action="store_true")
    p.add_argument("--gloss", action="store_true", help="terms：列出还没定要不要首现括注的词条")
    p.add_argument("--old", action="store_true", help="terms：列出守则、裁定里还写着旧译名的行")
    p.add_argument("--reason", help="minor：你对照原文核过的结论，写了才登记")
    a = p.parse_args()
    if a.command in ("rewaive", "baseline", "sample", "minor", "snapshot", "export") and not a.unit and a.kind != "final":
        p.error(f"{a.command} 需要 --unit")
    if a.command == "sample" and not a.kind:
        p.error("sample 需要 --kind revised、clean 或 final")
    if a.command == "export" and not a.as_:
        p.error("export 需要 --as zh 或 pair")
    sys.exit(globals()[f"cmd_{a.command}"](Book(a.book), a))


if __name__ == "__main__":
    main()
