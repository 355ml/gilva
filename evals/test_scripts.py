#!/usr/bin/env python3
"""脚本的回归测试，不调用模型。用法: python3 evals/test_scripts.py"""
import json, shutil, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE.parent / "skills/gilva"
sys.dont_write_bytecode = True


def run(script, *args):
    r = subprocess.run([sys.executable, "-B", SKILL / "scripts" / script, *map(str, args)], capture_output=True, text=True)
    assert "Traceback" not in r.stderr, r.stderr
    return r


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name) / "书"
        subprocess.run([sys.executable, HERE / "make_fixture.py", self.d], check=True)

    def read(self, p):
        return json.loads((self.d / p).read_text(encoding="utf-8"))

    def write(self, p, data):
        (self.d / p).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    def status(self, *a):
        return run("book.py", "status", self.d, *a)

    def locale(self, target="zh-TW"):
        st = self.read("structure.json")
        st["target_locale"] = target
        self.write("structure.json", st)

    def split_ch01(self):
        st = self.read("structure.json")
        st["chapters"][0]["sections"] = [
            {"section": "0", "first": "ch01-b0001", "last": "ch01-b0002", "unit": "ch01-r1"},
            {"section": "1", "first": "ch01-b0003", "last": "ch01-b0004", "unit": "ch01-r1"}]
        self.write("structure.json", st)

    def set_zh(self, i, zh, unit="ch01-r1"):
        t = self.read(f"translations/{unit}.json")
        next(b for b in t["blocks"] if b["id"] == i)["zh"] = zh
        self.write(f"translations/{unit}.json", t)

    def finish_ch01(self):
        """把第一章一路做到“单元完成”。"""
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.set_zh("ch01-b0003", "账册显示，四年里，购买白面包的家庭比例从12%上升到18%。有些历史学家把这称为口味的革命。充其量，它只是人们愿意向文书承认的内容变了。")
        self.set_zh("ch01-b0004", "我想说的是，账册是注意力的一种形式。它数什么，什么就看得见；它漏掉的，它并不否认，却让我们得以忘记。")
        self.write("reviews/ch01-r1.responses.json", [{"fid": f"ch01-b000{x}", "action": "已改"} for x in ("3-A-1", "3-A-2", "4-A-1")])
        self.spot("revised", 1)
        self.write("reviews/ch01-r1.spotcheck.clean.1.json", {"kind": "clean", "sampled": ["ch01-b0001"], "findings": [], "passed": True})

    def spot(self, kind, n, **more):
        name = "final" if kind == "final" else "ch01-r1"
        h = json.loads(run("book.py", "sample", self.d, "--unit", "ch01-r1", "--kind", "revised").stderr.split("：", 1)[1])
        self.write(f"reviews/{name}.spotcheck.{kind + '.' if kind != 'final' else ''}{n}.json",
                   {"kind": kind, "sampled": ["ch01-b0003"], "hashes": h, "findings": [], "passed": True, **more})


class Locale(Base):
    def test_legacy_and_invalid(self):
        before = self.read("structure.json")
        self.assertIn("大陆简体（zh-CN）", self.status().stdout)
        self.assertEqual(before, self.read("structure.json"))
        self.locale()
        self.assertIn("台湾繁体（zh-TW）", self.status().stdout)
        for value in ("zh-HK", "", None, []):
            self.locale(value)
            r = self.status()
            self.assertEqual(r.returncode, 2)
            self.assertIn("target_locale", r.stderr)

    def alarms(self, text):
        self.set_zh("ch01-b0002", text)
        out = run("book.py", "check", self.d, "--unit", "ch01-r1").stdout
        return [row for row in map(json.loads, out.splitlines()) if row.get("id") == "ch01-b0002"]

    def test_tw_alarms(self):
        text = "1871年，或許大概有1,500人。"
        self.assertIn("数字分节", {w["check"] for w in self.alarms(text)})
        self.locale()
        self.assertFalse(self.alarms(text + "吃過麵才回床上看一群人。"))
        warnings = self.alarms(text + "“纔喫牀羣麪” 这套软件、軟件，待核對。")
        self.assertTrue({"地区用字", "简体残字", "引号", "工作备注"} <= {w["check"] for w in warnings})
        for a, b in zip("纔喫牀羣麪", "才吃床群麵"):
            self.assertTrue(any(f"「{a}」是否用「{b}」" in w["snippet"] for w in warnings))

    def test_tw_original_quote_waiver(self):
        self.locale()
        text = "1871年，他或許讀過，大概引自「喫飯」。"
        w, = self.alarms(text)
        self.write("waivers.jsonl", dict(w, reason="保留原文"))
        self.assertFalse(self.alarms(text))
        self.assertTrue(self.alarms("他說，" + text)[0]["stale"])

    def test_same_evidence_gate(self):
        g = self.read("glossary.json")
        g["terms"][0]["source"] = " "
        self.write("glossary.json", g)
        for locale in ("zh-CN", "zh-TW"):
            self.locale(locale)
            self.assertIn("缺出处", run("book.py", "terms", self.d, "--pending").stdout)
            r = run("prompt.py", self.d, "--card", "E.2", "--unit", "ch01-r1")
            self.assertEqual(r.returncode, 2)
            self.assertIn("译名缺出处", r.stderr)

    def test_new_domain_requires_review(self):
        self.locale()
        self.write("notes/ch01-r1.term_candidates.jsonl", {"en": "ledger", "domain": "计算机", "zh": "帳本"})
        self.assertIn("候选还没处理", run("book.py", "terms", self.d, "--pending", "--unit", "ch01-r1").stdout)

    def test_tw_context_and_exceptions(self):
        self.locale()
        text = "1871年，他大概也許讀過「品質」和「質量」，用了 `軟件`。"
        self.assertFalse(self.alarms(text))
        found = self.alarms(text + "裏面有軟件。")
        self.assertEqual([w["check"] for w in found], ["地区用字", "地区用字"])
        self.assertIn("裡", found[0]["snippet"])
        self.assertIn("軟體", found[1]["snippet"])

    def test_tw_baseline_ignores_notes(self):
        self.locale()
        def baseline():
            r = run("book.py", "baseline", self.d, "--unit", "ch01-r1")
            self.assertEqual(r.returncode, 0, r.stderr)
            return r.stdout
        src = self.read("source/sections/ch01.json")
        src[1]["text"] = "A sample of English prose. " * 10
        self.write("source/sections/ch01.json", src)
        text = "這是臺灣繁體中文的測試。" * 7
        self.set_zh("ch01-b0002", text)
        before = baseline()
        self.set_zh("ch01-b0002", text + "（譯者註：補充說明（附例）。）")
        self.assertEqual(before, baseline())

    def test_tw_numbers(self):
        src = self.read("source/sections/ch01.json")
        src[1]["text"] = "In the 1960s sales reached 30,000."
        self.write("source/sections/ch01.json", src)
        self.locale()
        self.assertFalse(self.alarms("20世紀60年代，銷量達到3萬。"))


class Status(Base):
    def test_fixture_problems(self):
        out = self.status("--unit", "ch01-r1").stdout
        for s in ("ch01-b0003-A-1 写着已改", "ch01-b0004-A-1 写着已改", "ch01-b0003-A-2 不改，待复判"):
            self.assertIn(s, out)
        self.assertIn("ch02-r1: 步骤1 待翻译", self.status().stdout)

    def test_complete(self):
        self.finish_ch01()
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_edit_after_spotcheck(self):
        self.finish_ch01()
        self.set_zh("ch01-b0002", "1871年，哈罗米尔斯镇议会开始数面包。")
        self.assertIn("抽查后译文又改过", self.status("--unit", "ch01-r1").stdout)
        self.spot("revised", 2)
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_same_term_in_two_domains(self):
        g = self.read("glossary.json")
        g["terms"][0]["domain"] = "会计学"
        g["terms"].append({"en": "ledger", "zh": "枕木", "domain": "铁路工程", "status": "待定"})
        self.write("glossary.json", g)
        out = run("book.py", "terms", self.d).stdout
        self.assertIn("ledger → 枕木：原文出现 2 块，没用定译 1 块", out)
        self.assertIn("没用定译：ch01-b0004", out)

    def add_term(self, **more):
        g = self.read("glossary.json")
        g["terms"].append({"en": "council", "zh": "镇议会", "status": "待定", **more})
        self.write("glossary.json", g)

    def test_pending_term_blocks_review(self):
        for f in (self.d / "reviews").glob("ch01-r1.*"):
            f.unlink()
        self.assertIn("待审校", self.status("--unit", "ch01-r1").stdout)
        for s in ("待定", "存疑"):
            self.add_term(status=s)
            out = self.status("--unit", "ch01-r1").stdout
            self.assertIn("译名待定稿", out)
            self.assertIn(f"译名{s}：council → 镇议会", out)
        for card in ("E.2", "E.3"):
            r = run("prompt.py", self.d, "--card", card, "--unit", "ch01-r1")
            self.assertEqual(r.returncode, 2)
            self.assertIn("不能送审", r.stderr)

    def test_pending_term_after_review(self):
        """审校过才冒出来的：看得见后面的进度，但不算完成，也不能统稿。"""
        self.add_term()
        self.assertIn("待修订", self.status("--unit", "ch01-r1").stdout)
        self.finish_ch01()
        self.assertIn("译名待定稿", self.status("--unit", "ch01-r1").stdout)
        self.assertIn("不能统稿", self.status().stdout)
        self.assertIn("不能统稿", run("prompt.py", self.d, "--card", "E.6c", "--unit", "ch01-r1").stderr)
        r = run("book.py", "terms", self.d, "--pending")
        self.assertEqual((r.returncode, "council" in r.stdout), (1, True))

    def test_pending_term_elsewhere_does_not_block(self):
        self.finish_ch01()
        self.add_term(en="zeppelin", zh="飞艇")
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_candidates_must_be_handled(self):
        self.finish_ch01()
        p = self.d / "notes/ch01-r1.term_candidates.jsonl"
        c = {"en": "clerk", "zh": "文书", "status": "待定"}
        p.write_text(json.dumps(c, ensure_ascii=False) + "\n", encoding="utf-8")
        self.assertIn("候选还没处理：clerk", self.status("--unit", "ch01-r1").stdout)
        self.assertIn("不能统稿", run("prompt.py", self.d, "--card", "E.6c", "--unit", "ch01-r1").stderr)
        c["status"] = "不收"
        p.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
        self.assertIn("没写 reason", self.status("--unit", "ch01-r1").stderr)
        p.write_text(json.dumps({**c, "reason": "普通词"}, ensure_ascii=False), encoding="utf-8")
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)
        self.assertEqual(run("book.py", "terms", self.d, "--pending").returncode, 0)

    def test_final_spotcheck_restores(self):
        self.finish_ch01()
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.set_zh("ch01-b0001", "1. 样样都要数的小镇")
        r = run("book.py", "sample", self.d, "--kind", "final", "--unit", "ch01-r1")
        self.assertEqual(r.stdout.split(), ["ch01-b0001"])
        self.spot("final", 1)
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_note_change_is_not_text_change(self):
        self.finish_ch01()
        t = self.read("translations/ch01-r1.json")
        t["blocks"][0]["note"] = "备注"
        self.write("translations/ch01-r1.json", t)
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_coldread_requires_one_summary_per_section(self):
        self.split_ch01()
        self.finish_ch01()
        for sections, problems in [
            (["1"], ["缺少复述：0"]),
            (["1", "1"], ["缺少复述：0", "重复复述：1"]),
            (["0", "1", "2"], ["多余复述：2"]),
            (["0", "1"], []),
        ]:
            with self.subTest(sections=sections):
                summaries = [{"section": s, "reader_summary": "复述", "matches_notes": True} for s in sections]
                self.write("reviews/ch01.coldread.json", {"marks": [], "summaries": summaries})
                out = self.status().stdout
                self.assertIn("ch01: 待回查" if problems else "ch01: 完成", out)
                for problem in problems:
                    self.assertIn(problem, out)

    def test_blank_summary_cannot_complete_chapter(self):
        self.finish_ch01()
        self.write("reviews/ch01.coldread.json", {"marks": [], "summaries": [
            {"section": "1", "reader_summary": "  ", "matches_notes": True}]})
        self.assertIn("复述为空：1", self.status().stdout)

    def test_marks_visible_while_coldread_edits_pending(self):
        self.finish_ch01()
        self.write("reviews/ch01.coldread.json", {"chapter": "ch01", "marks": [
            {"mid": "ch01-b0002-R-1", "id": "ch01-b0002", "zh_quote": "1871年", "type": "读着绊", "note": ""}],
            "summaries": [{"section": "1", "reader_summary": "……", "matches_notes": True}]})
        self.set_zh("ch01-b0001", "1. 样样都要数的小镇")
        out = self.status().stdout
        self.assertIn("ch01-b0002-R-1 未回查", out)
        self.assertIn("ch01-r1 改动待抽查", out)


class BadRecords(Base):
    """写错的记录要报出文件和条目，不能当成没有这回事。"""

    def bad(self, path, change, *expect):
        data = self.read(path)
        self.write(path, change(data) or data)
        r = self.status()
        self.assertEqual(r.returncode, 2, r.stdout)
        for s in (Path(path).name, *expect):
            self.assertIn(s, r.stderr)

    def test_verdict(self):
        self.bad("reviews/ch01-r1.verdicts.json", lambda d: d[0].update(verdict="属实"), "属实", "成立", "ch01-b0003-A-1")

    def test_action(self):
        self.bad("reviews/ch01-r1.responses.json", lambda d: d[0].update(action="已修改"), "已修改", "不改")

    def test_severity(self):
        self.bad("reviews/ch01-r1.A.json", lambda d: d[2]["findings"][0].update(severity="高"), "高", "P1")

    def test_missing_fid(self):
        self.bad("reviews/ch01-r1.A.json", lambda d: d[2]["findings"][0].pop("fid") and None, "缺字段 fid")

    def test_duplicate_fid(self):
        data = self.read("reviews/ch01-r1.A.json")
        data[2]["findings"][1]["fid"] = data[2]["findings"][0]["fid"]
        self.write("reviews/ch01-r1.A.json", data)
        self.assertIn("编号重复", self.status().stderr)

    def test_structure(self):
        self.bad("structure.json", lambda d: d["chapters"][0]["sections"][0].pop("unit") and None, "缺字段 unit")

    def test_source_text(self):
        self.bad("source/sections/ch01.json", lambda d: d[1].pop("text") and None, "缺字段 text", "ch01-b0002")

    def test_object_instead_of_list(self):
        self.bad("reviews/ch01-r1.verdicts.json", lambda d: d[0], "应是一个数组")

    def test_spotcheck_without_hash(self):
        self.finish_ch01()
        self.bad("reviews/ch01-r1.spotcheck.revised.1.json", lambda d: d.pop("hashes") and None, "缺字段 hashes")

    def test_spotcheck_passed_with_p1(self):
        self.finish_ch01()
        self.bad("reviews/ch01-r1.spotcheck.revised.1.json",
                 lambda d: d["findings"].append({"severity": "P1", "introduced": True}), "超过通过标准")

    def test_unknown_category(self):
        self.bad("reviews/ch01-r1.A.json", lambda d: d[2]["findings"][0].update(category="A7"), "A7", "A6")


class Score(Base):
    def score(self, *a):
        r = run("book.py", "score", self.d, *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def set_category(self, n, **change):
        data = self.read("reviews/ch01-r1.A.json")
        [f for r in data for f in r["findings"]][n].update(change)
        self.write("reviews/ch01-r1.A.json", data)

    def test_fixture(self):
        # 成立的意见是 1 条 P1、2 条 P2，原文 113 词：(25 + 5 + 5) / 113 * 1000
        out = self.score()
        self.assertIn("ch01-r1: 罚分 309.7（P1 1，P2 2，P3 0；英文 113 词）", out)
        self.assertIn("Accuracy 2，Terminology 1", out)
        self.assertNotIn("ch02-r1", out)

    def test_new_categories_count(self):
        for n, (c, s) in enumerate((("A6", "P1"), ("B4", "P2"), ("F2", "P2"))):
            self.set_category(n, category=c, severity=s)
        self.assertEqual(self.status().returncode, 0)
        out = self.score()
        for s in ("Style 1", "Terminology 1", "Locale conventions 1"):
            self.assertIn(s, out)

    def test_suggestion_and_rejected_not_counted(self):
        self.set_category(2, category="B3", severity="P3")
        out = self.score()
        self.assertIn("P1 1，P2 1，P3 0", out)
        self.assertNotIn("Terminology", out)

    def test_coldread_mark_counts(self):
        self.write("reviews/ch01.coldread.json", {"chapter": "ch01", "marks": [
            {"mid": "ch01-b0002-R-1", "id": "ch01-b0002", "zh_quote": "数面包", "type": "读着绊", "note": "长定语：……",
             "resolution": "译文问题", "category": "D3", "severity": "P3"},
            {"mid": "ch01-b0002-R-2", "id": "ch01-b0002", "zh_quote": "数面包", "type": "读不懂", "note": "……", "resolution": "冷读误读"}],
            "summaries": [{"section": "1", "reader_summary": "……"}]})
        out = self.score()
        self.assertIn("P1 1，P2 2，P3 1", out)
        self.assertIn("Audience appropriateness 1", out)

    def test_pending_is_flagged(self):
        v = self.read("reviews/ch01-r1.verdicts.json")
        self.write("reviews/ch01-r1.verdicts.json", v[1:])
        self.assertIn("另有 1 条意见还没有结论", self.score())

    def test_short_process_counts_accepted_only(self):
        st = self.read("structure.json")
        self.write("structure.json", {**st, "process": "精简"})
        # 没有核验：译者改了的两条算数，驳回而未复判的 A-2 不算
        self.assertIn("P1 1，P2 1，P3 0", self.score())

    def test_picks_low_units(self):
        self.write("translations/ch02-r1.json", {"unit": "ch02-r1", "blocks": [
            {"id": b["id"], "zh": "译文"} for b in self.read("source/sections/ch02.json")]})
        out = self.score()
        self.assertIn("ch02-r1: 罚分 0.0", out)
        self.assertIn("高于中位数两倍：无", out)
        self.assertRegex(out, r"漏查复核取样.*ch02-r1, ch01-r1")
        self.assertNotIn("漏查复核", self.score("--unit", "ch01-r1"))


class Prompts(Base):
    def prompt(self, *a):
        r = run("prompt.py", self.d, *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return Path(r.stdout.strip()).read_text(encoding="utf-8")

    def test_locale_cards(self):
        self.locale("zh-CN")
        self.assertIn("style-defaults.md", self.prompt("--card", "E.1", "--unit", "ch02-r1"))
        self.locale()
        for args in (["E.1", "--unit", "ch02-r1"], ["E.2", "--unit", "ch01-r1"],
                     ["E.7", "--chapter", "ch01"], ["E.10"], ["E.11"]):
            text = self.prompt("--card", *args)
            self.assertIn("台湾繁体（zh-TW）", text)
            self.assertNotIn("style-defaults.md", text)
            if args[0] in ("E.7", "E.11"):
                for hidden in ("style-zh-TW.md", "glossary.json", "structure.json", "The Town That Counted Everything"):
                    self.assertNotIn(hidden, text)
            else:
                self.assertIn("style-zh-TW.md", text)
        g = self.read("glossary.json")
        g["terms"][0]["status"] = "待定"
        self.write("glossary.json", g)
        card = self.prompt("--card", "E.16")
        self.assertIn("style-zh-TW.md", card)
        self.assertNotIn("用大陆媒体", card)

    def test_no_placeholder_left(self):
        import re
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.write("reviews/ch01-r1.responses.json", self.read("reviews/ch01-r1.responses.json")[1:2])
        for a in (["E.1", "--unit", "ch02-r1"], ["E.2", "--unit", "ch01-r1"], ["E.3", "--unit", "ch01-r1"], ["E.4c", "--unit", "ch01-r1"],
                  ["E.5", "--unit", "ch01-r1"], ["E.6", "--unit", "ch01-r1", "--since", "1"], ["E.6b", "--unit", "ch01-r1"], ["E.7", "--chapter", "ch01"],
                  ["E.8", "--unit", "ch01-r1"], ["E.9", "--unit", "ch01-r1", "--about", "指代"], ["E.10", "--chapter", "ch01"], ["E.11"]):
            left = set(re.findall(r"<[^<>\n]+>", self.prompt("--card", *a))) - {"<块编号>", "<序号>"}
            self.assertFalse(left, (a, left))

    def test_coldread_lists_sections_including_untitled_intro(self):
        self.split_ch01()
        text = self.prompt("--card", "E.7", "--chapter", "ch01")
        self.assertIn("0：ch01-b0001—ch01-b0002", text)
        self.assertIn("1：ch01-b0003—ch01-b0004", text)
        for hidden in ("ch02-b0001", "The Town That Counted Everything", "structure.json", "chapter_notes"):
            self.assertNotIn(hidden, text)

    def test_coldread_is_isolated(self):
        text = self.prompt("--card", "E.7", "--chapter", "ch01")
        sheet = (self.d / "work/ch01.zh.md").read_text(encoding="utf-8")
        for s in ("glossary", "translations", "source/", "principles"):
            self.assertNotIn(s, text)
        self.assertNotIn("council", sheet)

    def test_reviewer_sees_no_notes(self):
        t = self.read("translations/ch01-r1.json")
        t["blocks"][1]["note"] = "译者的秘密理由"
        self.write("translations/ch01-r1.json", t)
        self.prompt("--card", "E.2", "--unit", "ch01-r1")
        self.assertNotIn("秘密理由", (self.d / "work/ch01-r1.pair.md").read_text(encoding="utf-8"))

    def test_rejudge_picks_refused(self):
        self.prompt("--card", "E.4c", "--unit", "ch01-r1")
        got = self.read("work/ch01-r1.E.4c.findings.json")["findings"]
        self.assertEqual([(f["fid"], f["refused_because"]) for f in got], [("ch01-b0003-A-2", "中文读来更顺")])

    def test_revise_needs_snapshot(self):
        self.assertIn("还没有快照", run("prompt.py", self.d, "--card", "E.5", "--unit", "ch01-r1").stderr)

    def test_source_sheet_has_context(self):
        self.prompt("--card", "E.1", "--unit", "ch02-r1")
        s = (self.d / "work/ch02-r1.source.md").read_text(encoding="utf-8")
        self.assertIn("账本是注意力的一种形式", s.split("# 本单元")[0])


class TermCard(Base):
    """E.16：收齐待定词条和候选，不重复交。"""

    def test_collects_once(self):
        g = self.read("glossary.json")
        g["terms"][0]["status"] = "待定"
        self.write("glossary.json", g)
        (self.d / "notes").mkdir(exist_ok=True)
        (self.d / "notes/ch01-r1.term_candidates.jsonl").write_text(
            json.dumps({"en": "white bread", "zh": "白面包", "domain": "食品", "status": "待定"}, ensure_ascii=False) + "\n", encoding="utf-8")
        r = run("prompt.py", self.d, "--card", "E.16")
        self.assertEqual(r.returncode, 0, r.stderr)
        text = Path(r.stdout.strip()).read_text(encoding="utf-8")
        self.assertIn("reviews/terms.1.json", text)
        rows = (self.d / "work/terms.1.md").read_text(encoding="utf-8")
        self.assertIn("white bread ｜ 现译：白面包 ｜ 食品 ｜ ch01-", rows)
        self.assertIn(g["terms"][0]["en"], rows)
        self.assertIn("没有要查的译名", run("prompt.py", self.d, "--card", "E.16").stderr)


class SpotFindings(Base):
    """抽查通过了，报出的意见也要处理完才算完成。"""

    F = {"category": "D2", "en_quote": "", "zh_quote": "口味", "problem": "……", "direction": "……"}

    def respond(self, *rows):
        self.write("reviews/ch01-r1.responses.json", self.read("reviews/ch01-r1.responses.json") + list(rows))

    def stage(self):
        return self.status("--unit", "ch01-r1").stdout

    def test_p2_must_be_handled(self):
        self.finish_ch01()
        fid = "ch01-b0003-S1-1"
        self.spot("revised", 1, findings=[{**self.F, "fid": fid, "severity": "P2", "introduced": True}])
        self.assertIn(f"抽查意见 {fid}（P2）没有处理记录", self.stage())
        # 再抽查一次，前一次的意见也不能就此消失
        self.spot("revised", 2)
        self.assertIn(fid, self.stage())
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        run("prompt.py", self.d, "--card", "E.5", "--unit", "ch01-r1")
        self.assertEqual([f["fid"] for f in self.read("work/ch01-r1.E.5.findings.json")["findings"]], [fid])
        self.respond({"fid": fid, "action": "不改", "reason": "……"})
        self.assertIn("不改，待复判", self.stage())
        run("prompt.py", self.d, "--card", "E.4c", "--unit", "ch01-r1")
        self.assertEqual([f["fid"] for f in self.read("work/ch01-r1.E.4c.findings.json")["findings"]], [fid])
        self.write("reviews/ch01-r1.rejudge.json", [{"fid": fid, "verdict": "不成立", "reason": "……"}])
        self.assertIn("单元完成", self.stage())

    def test_p3_needs_reason(self):
        self.finish_ch01()
        self.spot("final", 1, findings=[{**self.F, "fid": "ch01-b0003-F1-1", "severity": "P3", "introduced": False}])
        self.assertIn("抽查意见 ch01-b0003-F1-1（P3）", self.stage())
        self.respond({"fid": "ch01-b0003-F1-1", "action": "不改", "reason": ""})
        self.assertIn("没写理由", self.stage())
        self.write("reviews/ch01-r1.responses.json", self.read("reviews/ch01-r1.responses.json")[:-1])
        self.respond({"fid": "ch01-b0003-F1-1", "action": "不改", "reason": "原文如此"})
        self.assertIn("单元完成", self.stage())

    def test_bad_fid(self):
        self.finish_ch01()
        self.spot("revised", 1, findings=[{**self.F, "severity": "P3"}])
        self.assertIn("对不上任何块", self.status().stderr)

    def test_clean_finding_needs_recheck(self):
        self.finish_ch01()
        fid = "ch01-b0001-C1-1"
        self.write("reviews/ch01-r1.spotcheck.clean.1.json", {"kind": "clean", "sampled": ["ch01-b0001"], "passed": True,
                                                             "findings": [{**self.F, "fid": fid, "severity": "P3"}]})
        self.respond({"fid": fid, "action": "不改", "reason": "……"})
        self.assertIn("还没派补查", self.stage())
        self.write("reviews/ch01-r1.recheck.1.json", [{"id": "ch01-b0002", "result": "有问题", "findings": [
            {**self.F, "fid": "ch01-b0002-K1-1", "severity": "P3", "zh_quote": "数面包"}]}])
        self.assertIn("ch01-b0002-K1-1 待核验", self.stage())
        self.assertNotIn("P3 1", run("book.py", "score", self.d).stdout)
        self.write("reviews/ch01-r1.recheck.1.json", [{"id": "ch01-b0002", "result": "无问题", "findings": []}])
        self.assertIn("单元完成", self.stage())

    def test_marks_kept_per_unit(self):
        self.finish_ch01()
        mark = {"mid": "ch01-b0002-R-1", "id": "ch01-b0002", "zh_quote": "1871年", "type": "读着绊", "note": ""}
        self.write("reviews/ch01.coldread.json", {"chapter": "ch01", "marks": [mark],
                                                  "summaries": [{"section": "1", "reader_summary": "……", "matches_notes": True}]})
        self.assertIn("未回查", self.status().stdout)
        self.write("reviews/ch01-r1.marks.json", [{"mid": mark["mid"], "resolution": "冷读误读", "reason": "……"}])
        self.assertIn("ch01: 完成", self.status().stdout)
        self.write("reviews/ch01-r1.marks.json", [{"mid": "ch01-b0002-R-9", "resolution": "冷读误读"}])
        self.assertIn("ch01-b0002-R-9", self.status().stderr)

    def test_clean_sample_prefers_body(self):
        for name in "AB":
            self.write(f"reviews/ch01-r1.{name}.json", [{"id": f"ch01-b000{n}", "result": "无问题", "findings": []} for n in range(1, 5)])
        for seed in range(8):
            out = run("book.py", "sample", self.d, "--unit", "ch01-r1", "--kind", "clean", "--seed", seed).stdout.split()
            self.assertEqual(out, ["ch01-b0002", "ch01-b0003", "ch01-b0004"])

    def test_final_card(self):
        self.finish_ch01()
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.set_zh("ch01-b0001", "1. 样样都要数的小镇")
        self.assertIn("--unit", run("prompt.py", self.d, "--card", "E.6c").stderr)
        r = run("prompt.py", self.d, "--card", "E.6c", "--unit", "ch01-r1")
        text = Path(r.stdout.strip()).read_text(encoding="utf-8")
        self.assertIn('"sampled": ["ch01-b0001"]', text)
        self.assertIn("reviews/final.spotcheck.1.json", text)
        self.assertIn("修订前：1. 什么都要数的小镇", (self.d / "work/final.E.6c.1.pair.md").read_text(encoding="utf-8"))

    def test_final_sample_sees_every_rewording(self):
        self.finish_ch01()
        t = self.read("translations/ch01-r1.json")
        src = self.read("source/sections/ch01.json")
        st = self.read("structure.json")
        # 加二十块，一半重写，一半只加外文括注
        new = [f"ch01-b1{n:03}" for n in range(20)]
        src += [{**next(b for b in src if b["type"] == "paragraph"), "id": i} for i in new]
        t["blocks"] += [{"id": i, "zh": "塔兰特是镇上的文书。"} for i in new]
        self.write("source/sections/ch01.json", src)
        self.write("translations/ch01-r1.json", t)
        text = json.dumps(st, ensure_ascii=False).replace('"last": "ch01-b0004"', '"last": "ch01-b1019"')
        self.write("structure.json", json.loads(text))
        self.assertIn("ch01-b1019", text)
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        for n, i in enumerate(new):
            self.set_zh(i, "塔兰特（Edwin Tarrant）是镇上的文书。" if n % 2 else "镇上管文书的那个人，名字就叫塔兰特。")
        r = run("book.py", "sample", self.d, "--kind", "final", "--unit", "ch01-r1")
        self.assertTrue(set(new[::2]) <= set(r.stdout.split()), r.stdout)
        self.assertIn("动了措辞的 10 块全看", r.stderr)

    def test_final_spotchecks_split_by_unit(self):
        """第二份统稿抽查只查了别的单元，不能让这个单元的抽查作废。"""
        self.finish_ch01()
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.set_zh("ch01-b0001", "1. 样样都要数的小镇")
        self.spot("final", 1)
        self.spot("final", 2, hashes={"ch02-r1": "0" * 12})
        self.assertIn("单元完成", self.status("--unit", "ch01-r1").stdout)

    def test_recheck_numbers_do_not_collide(self):
        a = ("prompt.py", self.d, "--unit", "ch01-r1", "--card")
        self.write("reviews/ch01-r1.recheck.1.json", [])
        first = run(*a, "E.9", "--about", "“这”找不到所指").stdout.strip()
        second = run(*a, "E.8").stdout.strip()
        self.assertIn("ch01-r1.recheck.2.json", Path(first).read_text(encoding="utf-8"))
        self.assertIn("“这”找不到所指", Path(first).read_text(encoding="utf-8"))
        self.assertIn("ch01-r1.recheck.3.json", Path(second).read_text(encoding="utf-8"))
        self.assertIn("--about", run(*a, "E.9").stderr)

    def test_readthrough_is_isolated(self):
        r = run("prompt.py", self.d, "--card", "E.11", "--chapter", "ch01")
        text = Path(r.stdout.strip()).read_text(encoding="utf-8")
        for s in ("glossary", "translations", "source/", "principles", "coldread.json"):
            self.assertNotIn(s, text)
        self.assertIn("final.readthrough.1.json", text)
        self.assertEqual(run("prompt.py", self.d, "--card", "E.11", "--with", self.d / "rulings.md").returncode, 2)

    def test_reminds_after_two_rewrites(self):
        for zh in ("第一稿。账本", "第二稿。账本", "第三稿。账本"):
            self.set_zh("ch01-b0004", zh)
            run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.write("reviews/ch01-r1.responses.json", [])
        self.assertIn("ch01-b0004 已改过两次", run("prompt.py", self.d, "--card", "E.5", "--unit", "ch01-r1").stderr)
        (self.d / "rulings.md").write_text("ch01-b0004-A-1 定稿", encoding="utf-8")
        self.assertNotIn("已改过两次", run("prompt.py", self.d, "--card", "E.5", "--unit", "ch01-r1").stderr)


class Minor(Base):
    """小改动免再抽查：条件由脚本把关。"""

    FID = "ch01-b0004-S1-1"

    def ready(self, new, severity="P3", action="已改"):
        self.finish_ch01()
        self.spot("revised", 1, findings=[{"category": "A2", "fid": self.FID, "severity": severity, "problem": "……", "introduced": True}])
        self.write("reviews/ch01-r1.responses.json", self.read("reviews/ch01-r1.responses.json") + [{"fid": self.FID, "action": action, "reason": "……"}])
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        old = next(b["zh"] for b in self.read("translations/ch01-r1.json")["blocks"] if b["id"] == "ch01-b0004")
        self.set_zh("ch01-b0004", new(old))

    def minor(self, *a):
        return run("book.py", "minor", self.d, "--unit", "ch01-r1", *a)

    def stage(self):
        return self.status("--unit", "ch01-r1").stdout

    def test_small_edit_passes_only_when_logged(self):
        self.ready(lambda z: z.replace("它数什么", "账册数什么"))
        self.assertIn("用 minor 登记", self.stage())
        self.assertIn("可以免去再抽查", self.minor().stdout)
        self.assertIn("抽查后译文又改过", self.stage())
        self.assertIn("已登记 1 块", self.minor("--reason", "对照原文核过，只点明所指").stdout)
        self.assertIn("单元完成", self.stage())
        # 登记以后又改，原来的登记不再管用
        self.set_zh("ch01-b0002", "1871年，哈罗米尔斯镇议会开始数面包。")
        self.assertIn("抽查后译文又改过", self.stage())
        self.assertIn("改了 57 个字", self.minor("--reason", "……").stdout)

    def test_small_edit_needs_no_finding(self):
        """你自己发现、随手改的小处，和照意见改的同样对待。"""
        self.ready(lambda z: z)
        self.set_zh("ch01-b0002", next(b["zh"] for b in self.read("translations/ch01-r1.json")["blocks"] if b["id"] == "ch01-b0002").replace("数面包", "清点面包"))
        self.assertIn("可以免去再抽查", self.minor().stdout)

    def test_two_far_apart_edits_count_by_characters(self):
        self.ready(lambda z: z.replace("我想说的是", "我要说的是").replace("得以忘记", "得以遗忘"))
        self.assertIn("可以免去再抽查", self.minor().stdout)

    def test_sentence_break_is_refused(self):
        self.ready(lambda z: z.replace("；它漏掉的", "。它漏掉的"))
        self.assertIn("断句的标点", self.minor().stdout)

    def test_meaning_words_are_refused(self):
        for new, why in ((lambda z: z.replace("它并不否认", "它并否认"), "不"), (lambda z: z.replace("一种形式", "三种形式"), "动了数字"),
                         (lambda z: z.replace("却让", "让"), "却"), (lambda z: "全部重写" + z[12:], "")):
            with self.subTest(why=why):
                self.setUp()
                self.ready(new)
                r = self.minor("--reason", "……")
                self.assertEqual(r.returncode, 1)
                self.assertIn(why, r.stdout.split("要再抽查")[1])
                self.assertFalse((self.d / "reviews/ch01-r1.minor.json").exists())

    def test_fixed_words_are_not_numbers_or_negation(self):
        """“一边”“非常”里的字不是数字和否定；真的数字、否定照样拦。"""
        sys.path.insert(0, str(SKILL / "scripts"))
        import book
        b = book.Book(self.d)
        small = lambda x, y: not list(b.not_small(x, y))
        for x, y in (("他一边笑，一边走", "他笑着走"), ("方式非常特别", "方式很具体"), ("对一支球队不离不弃", "对球队不离不弃"), ("一个少数群体", "一小群人")):
            self.assertTrue(small(x, y), (x, y))
        for x, y in (("只有一支球队", "只有球队"), ("第一个进球", "第二个进球"), ("二十一个人", "二十个人"), ("并非常见", "很常见"), ("促使用户走", "帮助用户走"), ("一支球队", "几支球队"), ("一个人", "每个人"), ("促使他走", "帮助他走"),
                     ("一个人也没来", "三个人也没来")):
            self.assertFalse(small(x, y), (x, y))

    def test_spotcheck_prompt_saves_snapshot(self):
        self.finish_ch01()
        before = len(list((self.d / "translations").glob("ch01-r1.r*.json")))
        for _ in range(2):
            self.assertEqual(run("prompt.py", self.d, "--card", "E.6", "--unit", "ch01-r1", "--since", "1").returncode, 0)
        self.assertEqual(len(list((self.d / "translations").glob("ch01-r1.r*.json"))), before + 1)
        sheet = max((self.d / "work").glob("ch01-r1.E.6*.pair.md"), key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8")
        self.assertIn("和译文相同，这次没改", sheet)

    def test_says_when_last_checked_draft_has_no_snapshot(self):
        self.ready(lambda z: z)
        self.set_zh("ch01-b0002", "全句重写，抽查的就是这一稿。")
        self.spot("final", 1)
        self.set_zh("ch01-b0002", "全句重写，抽查过的就是这一稿。")
        self.assertIn("比的是更早的一稿", self.minor().stdout)

    def test_only_p3(self):
        self.ready(lambda z: z.replace("它数什么", "账册数什么"), severity="P2")
        self.assertIn("P1 或 P2", self.minor().stdout)

    def test_forged_record_is_ignored(self):
        self.ready(lambda z: z.replace("它并不否认", "它并否认"))
        h = json.loads(run("book.py", "sample", self.d, "--unit", "ch01-r1", "--kind", "revised").stderr.split("：", 1)[1])["ch01-r1"]
        self.write("reviews/ch01-r1.minor.json", [{"hash": h, "reason": "……"}])
        self.assertIn("抽查后译文又改过", self.stage())

    def test_cold_read_before_last_spotcheck(self):
        self.ready(lambda z: z + "这一句是新加的，不算小改动。")
        out = self.status().stdout
        self.assertIn("ch01: 待冷读", out)
        self.assertIn("一起抽查", out)
        self.assertIn("--since 2", self.stage())

    def test_no_cold_read_with_p2(self):
        self.ready(lambda z: z + "新加一句。", severity="P2")
        self.assertIn("ch01: 单元未完成", self.status().stdout)


class Rulings(Base):
    def test_spotcheck_gets_own_chapter_only(self):
        (self.d / "rulings.md").write_text("# 裁定\n\n- 通用一条\n- 第 1 章冷读裁定：\n  - 本章细则\n- 第 2—3 章定稿：别章\n  - 别章细则\n"
                                           "- ch02-b0001 某词（全书）：都这么译\n", encoding="utf-8")
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        a = ("prompt.py", self.d, "--unit", "ch01-r1", "--with", self.d / "rulings.md", "--card")
        text = Path(run(*a, "E.6", "--since", 1).stdout.strip()).read_text(encoding="utf-8")
        self.assertIn("work/ch01.rulings.md", text)
        got = (self.d / "work/ch01.rulings.md").read_text(encoding="utf-8")
        for x in ("通用一条", "本章细则", "都这么译"):
            self.assertIn(x, got)
        self.assertNotIn("别章", got.split("\n", 1)[1])
        self.assertNotIn("ch01.rulings.md", Path(run(*a, "E.2").stdout.strip()).read_text(encoding="utf-8"))


class Alarms(Base):
    """只换了写法的不报，真错的仍要报。"""

    def alarms(self, en, zh):
        src = self.read("source/sections/ch01.json")
        src[1]["text"] = en
        self.write("source/sections/ch01.json", src)
        self.set_zh("ch01-b0002", zh)
        out = run("book.py", "check", self.d, "--unit", "ch01-r1").stdout
        return [(x["check"], x["snippet"]) for x in map(json.loads, out.splitlines()) if x.get("id") == "ch01-b0002"]

    def test_numbers(self):
        for en, zh in (("In the 1960s it fell.", "20世纪60年代下降了。"), ("By the 1870s and 1880s", "到19世纪70年代和80年代"),
                       ("30,000 men", "3万人"), ("160 million people", "1.6亿人"), ("1.6 million people", "160万人"),
                       ("some 2,500 men", "约2500名某部士兵"), ("$1.2 billion", "12亿美元")):
            self.assertEqual(self.alarms(en, zh), [], en)
        for en, zh, n in (("In the 1960s it fell.", "20世纪50年代下降了。", "1960"), ("In the 1960s it fell.", "19世纪60年代下降了。", "1960"),
                          ("30,000 men", "30万人", "30000"), ("160 million people", "16亿人", "160"),
                          ("In 1960 and the 1960s", "20世纪60年代", "1960")):
            self.assertEqual(self.alarms(en, zh), [("数字", n)], en)

    def test_four_digits(self):
        self.assertEqual(self.alarms("2,500 men", "2,500人"), [("数字分节", "2,500：四位数不分节")])
        self.assertEqual(self.alarms("12,500 men", "12,500人"), [])

    def test_dollars_are_not_formulas(self):
        self.assertEqual(self.alarms("from $5 to $10 a day", "从每天5美元到10美元"), [])
        self.assertEqual([c for c, _ in self.alarms("the value $x$ holds", "这个值 $y$ 成立")], ["公式"])

    def test_about(self):
        self.assertEqual(self.alarms("a book about power", "一部论权力的书"), [])
        for en in ("about 40 men", "about half the men", "about a year"):
            self.assertIn(("限定语", "about"), self.alarms(en, "40人，一半，一年"), en)
        self.assertEqual(self.alarms("about 40 men", "约40人"), [])

    def test_rewaive(self):
        self.assertEqual(self.alarms("She may go.", "她去。"), [("限定语", "may")])
        h = json.loads(next(l for l in run("book.py", "check", self.d, "--unit", "ch01-r1").stdout.splitlines() if "ch01-b0002" in l))["zh_hash"]
        w = {"id": "ch01-b0002", "check": "限定语", "snippet": "may", "verdict": "合理", "reason": "语气已在句中", "date": "2026-01-01", "zh_hash": h}
        (self.d / "waivers.jsonl").write_text(json.dumps(w, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.alarms("She may go.", "她去。"), [])
        self.assertEqual(self.alarms("She may go.", "她要去。"), [("限定语", "may")])
        self.assertIn('"stale": true', run("book.py", "check", self.d, "--unit", "ch01-r1").stdout)
        r = run("book.py", "rewaive", self.d, "--unit", "ch01-r1")
        self.assertIn("语气已在句中", r.stdout)
        self.assertIn("她要去。", r.stdout)
        self.assertEqual(len((self.d / "waivers.jsonl").read_text(encoding="utf-8").splitlines()), 1)
        run("book.py", "rewaive", self.d, "--unit", "ch01-r1", "--ids", "ch01-b0002")
        self.assertEqual(self.alarms("She may go.", "她要去。"), [])
        self.assertEqual(run("book.py", "rewaive", self.d, "--unit", "ch01-r1", "--ids", "ch01-b0002").returncode, 2)


class Readback(Base):
    def setUp(self):
        super().setUp()
        self.write("translations/ch02-r1.json", {"unit": "ch02-r1", "blocks": [
            {"id": b["id"], "zh": f"第二章第{n}块的译文，写得足够长，好用来定位。"} for n, b in enumerate(self.read("source/sections/ch02.json"))]})
        self.zh = [b["zh"] for u in ("ch01-r1", "ch02-r1") for b in self.read(f"translations/{u}.json")["blocks"]]

    def check(self, name, text):
        f = self.d / name
        if name.endswith(".docx"):
            w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
            with zipfile.ZipFile(f, "w") as z:
                z.writestr("word/document.xml", f"<w:document {w}>" + "".join(f"<w:p><w:r><w:t>{s}</w:t></w:r></w:p>" for s in text) + "</w:document>")
        elif name.endswith(".epub"):
            with zipfile.ZipFile(f, "w") as z:
                z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="O/c.opf"/></rootfiles></container>')
                z.writestr("O/c.opf", '<package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="a" href="a.xhtml"/></manifest><spine><itemref idref="a"/></spine></package>')
                z.writestr("O/a.xhtml", "<html><head><title>书名</title></head><body>" + "".join(f"<p>{s}</p>" for s in text) + "</body></html>")
        else:
            f.write_text("\n\n".join(text), encoding="utf-8")
        return run("readback.py", self.d, f)

    def test_good(self):
        for name in ("a.md", "a.docx", "a.epub"):
            r = self.check(name, self.zh)
            self.assertEqual(r.returncode, 0, name + r.stdout)

    def test_missing_moved_marks(self):
        self.assertIn("找不到 1 块：ch02-b0003", self.check("a.epub", self.zh[:6] + self.zh[7:]).stdout)
        swapped = self.zh[:5] + [self.zh[6], self.zh[5]] + self.zh[7:]
        self.assertIn("次序不对", self.check("a.docx", swapped).stdout)
        self.assertIn("残留的字面标记", self.check("a.epub", self.zh + ["**重点**"]).stdout)


class Edits(Readback):
    """用户改过的稿子：比对出改动，归类后统计。"""

    def edits(self, *a):
        return run("edits.py", self.d, *a)

    def test_compare_and_stats(self):
        zh = list(self.zh)
        first = self.read("translations/ch02-r1.json")["blocks"]
        zh[5] = "用户把这一块整个重写了。"
        zh[7], zh[8] = "连着改的第一块，", "和第二块并成了一段。"
        merged = zh[:7] + [zh[7] + zh[8]] + zh[9:] + ["用户在末尾另加的一段话。"]
        (self.d / "改.md").write_text("\n\n".join(merged), encoding="utf-8")
        out = self.edits(self.d / "改.md", "--version", "v1").stdout
        self.assertIn("改过 2 处，新记下 2 条", out)
        self.assertIn("另加的文字 1 处", out)
        rows = [json.loads(l) for l in (self.d / "user_edits.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual([len(x["ids"]) for x in rows], [1, 2])
        self.assertEqual((rows[0]["after"], rows[0]["version"]), ("用户把这一块整个重写了。", "v1"))
        # 同一份稿子再比一次，不重复记
        self.assertIn("新记下 0 条", self.edits(self.d / "改.md").stdout)
        # 没归类时统计退出 1
        r = self.edits()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("还没归类 2 条", r.stdout)
        rows[0].update(kind="译文问题", category="A5", severity="P1")
        rows[1].update(kind="用户偏好")
        (self.d / "user_edits.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in rows), encoding="utf-8")
        r = self.edits()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("译文问题 1 条", r.stdout)
        self.assertIn("落在审校没提过成立意见的块上：1 条", r.stdout)
        self.assertIn("Accuracy 1", r.stdout)

    def test_bad_record(self):
        (self.d / "user_edits.jsonl").write_text(json.dumps({"ids": ["ch02-b0001"], "before": "a", "after": "b", "kind": "译文问题"}) + "\n", encoding="utf-8")
        r = self.edits()
        self.assertEqual(r.returncode, 2)
        self.assertIn("要填 category 和 severity", r.stderr)
        (self.d / "user_edits.jsonl").write_text(json.dumps({"ids": ["ch02-b0001"], "before": "a", "after": "b", "kind": "不喜欢"}) + "\n", encoding="utf-8")
        self.assertIn("可用值", self.edits().stderr)

    def test_unchanged(self):
        (self.d / "原样.md").write_text("\n\n".join(self.zh), encoding="utf-8")
        self.assertIn("改过 0 处", self.edits(self.d / "原样.md").stdout)
        self.assertIn("还没有记录", self.edits().stdout)


class Pairwise(Base):
    """evals/pairwise/pair.py：两种译法配对出题，判完按答案揭晓。"""

    def tool(self, *args):
        r = subprocess.run([sys.executable, "-B", HERE / "pairwise" / "pair.py", *map(str, args)], capture_output=True, text=True)
        assert "Traceback" not in r.stderr, r.stderr
        return r

    def setUp(self):
        super().setUp()
        self.b = self.d.parent / "带改动"
        shutil.copytree(self.d, self.b)
        f = self.b / "translations/ch01-r1.json"
        t = json.loads(f.read_text(encoding="utf-8"))
        self.changed = []
        for blk in t["blocks"]:
            if len(blk.get("zh", "")) > 20 and len(self.changed) < 2:
                blk["zh"] = "改过的译法：" + blk["zh"]
                self.changed.append(blk["id"])
        f.write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
        self.out = self.d.parent / "题"

    def test_make_hides_sides_and_score_reveals(self):
        r = self.tool("make", "--a", self.d, "--b", self.b, "--out", self.out, "--min-words", 1, "--unit", "ch01-r1")
        self.assertEqual(r.returncode, 0, r.stderr)
        key = json.loads((self.out / "key.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(k["id"] for k in key), sorted(self.changed))
        sheet = (self.out / "sheet.md").read_text(encoding="utf-8")
        self.assertNotIn("带改动", sheet)
        self.assertNotIn(str(self.d), sheet)
        self.assertIn("改过的译法", sheet)
        self.assertEqual(self.tool("score", self.out).returncode, 1)
        (self.out / "answers.json").write_text(json.dumps({str(k["q"]): k["b"] for k in key}, ensure_ascii=False), encoding="utf-8")
        r = self.tool("score", self.out)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn(f"b 胜 {len(key)}，负 0", r.stdout)
        self.assertIn("达到采用条件", r.stdout)
        other = self.out / "另一份.json"
        other.write_text(json.dumps({str(k["q"]): "平" if k["q"] == 1 else k["b"] for k in key}, ensure_ascii=False), encoding="utf-8")
        self.assertIn(f"一致 {len(key) - 1} 题", self.tool("agree", self.out / "answers.json", other).stdout)

    def test_losses_and_bad_answers(self):
        self.tool("make", "--a", self.d, "--b", self.b, "--out", self.out, "--min-words", 1, "--unit", "ch01-r1")
        key = json.loads((self.out / "key.json").read_text(encoding="utf-8"))
        flip = {"左": "右", "右": "左"}
        (self.out / "answers.json").write_text(json.dumps({str(k["q"]): flip[k["b"]] for k in key}, ensure_ascii=False), encoding="utf-8")
        self.assertIn("没有达到采用条件", self.tool("score", self.out).stdout)
        (self.out / "answers.json").write_text(json.dumps({"1": "都好"}, ensure_ascii=False), encoding="utf-8")
        r = self.tool("score", self.out)
        self.assertEqual(r.returncode, 2)
        self.assertIn("认不出", r.stderr)
        self.assertEqual(self.tool("make", "--a", self.d, "--b", self.d, "--out", self.out, "--min-words", 1, "--unit", "ch01-r1").returncode, 2)


class Regression(Base):
    """evals/regression 的两个脚本：把错误植入样本，再拿审校记录和答案表比对。"""
    SEEDS = [
        dict(sid="s1", id="ch01-b0002", type="丢限定语", category="A4", severity="P2", en="may have hoped",
             zh_clean="也许是想抓住", zh_seeded="是想抓住", what="丢了 may"),
        dict(sid="s2", id="ch01-b0002", type="改数字", category="A1", severity="P1", en="In 1871",
             zh_clean="1871年", zh_seeded="1817年", what="年份写错"),
        dict(sid="s3", id="ch01-b0004", type="译反", category="A5", severity="P1", en="it lets us forget",
             zh_clean="却让我们得以忘记", zh_seeded="也不让我们忘记", zh_mark="不让我们忘记", what="意思译反"),
    ]

    def tool(self, name, *args):
        r = subprocess.run([sys.executable, "-B", HERE / "regression" / name, *map(str, args)], capture_output=True, text=True)
        assert "Traceback" not in r.stderr, r.stderr
        return r

    def seeded(self, seeds=None):
        self.write("seeds.json", {"seeds": seeds or self.SEEDS})
        self.out = self.d.parent / "副本"
        return self.tool("seed.py", self.d, self.d / "seeds.json", self.out)

    def test_fluent_errors(self):
        root = HERE / "regression"
        book = root / "books/fluent-errors"
        known = root / "known/fluent-errors.json"
        def blocks(path):
            data = json.loads((path / "translations/ch01-r1.json").read_text(encoding="utf-8"))
            return {b["id"]: b["zh"] for b in data["blocks"]}

        clean = blocks(book)
        self.assertEqual(len(clean), 36)
        changed = set()
        for name in ("amber", "cedar"):
            seeds = root / "seeds" / f"fluent-errors-{name}.json"
            copy = self.d.parent / name
            r = self.tool("seed.py", book, seeds, copy)
            self.assertEqual(r.returncode, 0, r.stderr)
            text = blocks(copy)
            self.assertEqual(text.keys(), clean.keys())
            ids = {i for i in clean if text[i] != clean[i]}
            self.assertEqual(len(ids), 12)
            self.assertFalse(changed & ids)
            changed.update(ids)
            # 同一段里的“二位”是原译已有的问题，不能算查出了逐客语气的变化。
            self.write(copy / "reviews/ch01-r1.A.json", [
                dict(id="ch01-b0010", result="有问题", findings=[
                    dict(fid="ch01-b0010-A-1", category="A3", severity="P2",
                         en_quote="our table", zh_quote="二位", problem="人数未说明", direction="删去人数")])])
            r = self.tool("measure.py", book, seeds, copy, "--known", known, "--out", self.d / "result.json")
            self.assertEqual(r.returncode, 0, r.stderr)
            result = self.read("result.json")["runs"][0]
            rec = result["检出率"]
            self.assertEqual({k: v["n"] for k, v in rec["按类型"].items()},
                             {"人物关系": 4, "逻辑关系": 4, "言外之意": 4})
            self.assertEqual(rec["全部"]["hit"], 0)
            self.assertEqual(result["误报"]["已知真问题"], 1)

    def test_seed_copy_hides_answers(self):
        t = self.read("translations/ch01-r1.json")
        t["blocks"][1]["note"] = "译者备注"
        self.write("translations/ch01-r1.json", t)
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        r = self.seeded()
        self.assertEqual(r.returncode, 0, r.stderr)
        zh = {b["id"]: b for b in json.loads((self.out / "translations/ch01-r1.json").read_text(encoding="utf-8"))["blocks"]}
        self.assertIn("1817年", zh["ch01-b0002"]["zh"])
        self.assertIn("是想抓住", zh["ch01-b0002"]["zh"])
        self.assertNotIn("note", zh["ch01-b0002"])
        left = sorted(p.name for p in self.out.rglob("*") if p.is_file())
        self.assertNotIn("seeds.json", left)
        self.assertFalse([n for n in left if ".r1." in n or n.endswith((".A.json", ".B.json", "verdicts.json"))], left)
        self.assertEqual(run("book.py", "status", self.out, "--unit", "ch01-r1").stdout.split("\n")[0], "ch01-r1: 步骤2 待审校")

    def test_seed_rejects_bad_list(self):
        for change, expect in ((dict(zh_clean="没有这几个字"), "出现 0 次"), (dict(en="not in the source"), "原文片段"),
                               (dict(zh_clean="，"), "应正好 1 次")):
            r = self.seeded([{**self.SEEDS[0], **change}])
            self.assertEqual(r.returncode, 2)
            self.assertIn(expect, r.stderr)

    def test_measure(self):
        self.seeded()
        ok = lambda i: {"id": i, "result": "无问题", "findings": []}
        F = lambda fid, c, s, en, zh: dict(fid=fid, category=c, severity=s, en_quote=en, zh_quote=zh, problem="……", direction="……")
        rev = lambda name, data: (self.out / "reviews" / name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        rev("ch01-r1.A.json", [
            {"id": "ch01-b0001", "result": "有问题", "findings": [F("ch01-b0001-A-1", "A5", "P2", "", "什么都要数")]},
            {"id": "ch01-b0002", "result": "有问题", "findings": [F("ch01-b0002-A-1", "A4", "P2", "may have hoped", "是想抓住一个不老实的面包师"),
                                                               F("ch01-b0002-A-2", "A5", "P1", "In 1871", "")]},
            {"id": "ch01-b0003", "result": "有问题", "findings": [F("ch01-b0003-A-1", "A3", "P1", "", "增加了6%")]}, ok("ch01-b0004")])
        rev("ch01-r1.verdicts.json", [{"fid": "ch01-b0001-A-1", "verdict": "不成立"}, {"fid": "ch01-b0002-A-1", "verdict": "成立"},
                                      {"fid": "ch01-b0002-A-2", "verdict": "不成立"}, {"fid": "ch01-b0003-A-1", "verdict": "成立"}])
        self.write("known.json", [{"id": "ch01-b0003", "zh": "增加了6%", "what": "夹具里本来就有的增译"}])
        r = self.tool("measure.py", self.d, self.d / "seeds.json", self.out, "--known", self.d / "known.json", "--out", self.d / "result.json")
        self.assertEqual(r.returncode, 0, r.stderr)
        got = self.read("result.json")["runs"][0]
        rec = got["检出率"]
        self.assertEqual((rec["全部"]["hit"], rec["全部"]["n"]), (2, 3))
        self.assertEqual(rec["经核验后仍成立"]["hit"], 1)
        self.assertEqual([x["sid"] for x in got["没检出"]], ["s3"])
        self.assertEqual((got["类别归对"]["hit"], got["类别归对"]["n"]), (1, 2))
        self.assertEqual((got["误报"]["审校"], got["误报"]["已知真问题"]), (1, 1))
        self.assertEqual([x["fid"] for x in got["待判定"]], ["ch01-b0001-A-1"])
        self.assertEqual((got["核验"]["误杀"]["hit"], got["核验"]["误杀"]["n"]), (1, 2))
        self.assertEqual((got["核验"]["拦截"]["hit"], got["核验"]["拦截"]["n"]), (1, 1))
        # 报在别处的也能算命中：给 s3 加 also，原来的误报就成了 s3 的命中
        seeds = [dict(x) for x in self.SEEDS]
        seeds[2]["also"] = [{"id": "ch01-b0001", "zh": "什么都要数"}]
        self.write("seeds.json", {"seeds": seeds})
        self.tool("measure.py", self.d, self.d / "seeds.json", self.out, "--out", self.d / "result2.json")
        again = self.read("result2.json")["runs"][0]
        self.assertEqual((again["检出率"]["全部"]["hit"], again["误报"]["审校"]), (3, 1))
        # 机械检查：改了年份和丢了 may 会报警，译反的那句不会
        self.assertEqual({x["sid"]: x["check"] for x in got["植入明细"]}, {"s1": True, "s2": True, "s3": False})


class Annotate(Base):
    """首现括注和译者注。"""
    def terms(self, **gloss):
        g = self.read("glossary.json")
        for t in g["terms"]:
            t["gloss_at_first"] = gloss.get(t["en"].split()[0], "不要")
        self.write("glossary.json", g)

    def notes(self, *rows):
        (self.d / "annotations.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")

    def zh(self, i):
        return next(b["zh"] for b in self.read("translations/ch01-r1.json")["blocks"] if b["id"] == i)

    def test_blank_gloss_is_undecided(self):
        r = run("book.py", "terms", self.d, "--gloss")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ledger", r.stdout)
        self.assertNotIn("legibility", r.stdout)
        self.assertIn("没定要不要", run("book.py", "terms", self.d).stderr)
        self.terms()
        self.assertEqual(run("book.py", "terms", self.d, "--gloss").returncode, 0)
        r = run("book.py", "terms", self.d)
        self.assertNotIn("没定要不要", r.stderr)
        self.assertNotIn("括注“不要”", r.stdout)

    def test_tw_gloss_note_and_readback(self):
        self.locale()
        self.write("glossary.json", {"version": 3, "terms": [
            {"en": "ledger", "zh": "帳冊", "gloss_at_first": "（ledger）"},
            {"en": "attention", "zh": "注意力", "gloss_at_first": "（attention）"}]})
        self.set_zh("ch01-b0002", "他說：「帳冊」寫得明白。")
        self.set_zh("ch01-b0003", "我問：「你說的『注意力』指什麼？」")
        self.notes({"id": "ch01-b0002", "after": "明白", "note": "說明（補充）"})
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.assertEqual(run("annotate.py", self.d, "--write").returncode, 0)
        self.assertEqual(self.zh("ch01-b0002"), "他說：「帳冊」（ledger）寫得明白（譯者註：說明（補充））。")
        self.assertIn("『注意力』（attention）", self.zh("ch01-b0003"))
        self.assertIn("改了 0 块", run("annotate.py", self.d, "--write").stderr)
        sys.path.insert(0, str(SKILL / "scripts"))
        import book
        self.assertEqual(book.bare(self.zh("ch01-b0002")), "他說：「帳冊」寫得明白。")
        st = self.read("structure.json")
        st["chapters"] = st["chapters"][:1]
        self.write("structure.json", st)
        self.write("source/sections/ch02.json", [])
        path = self.d / "tw.md"
        path.write_text("\n\n".join(b["zh"] for b in self.read("translations/ch01-r1.json")["blocks"]), encoding="utf-8")
        r = run("readback.py", self.d, path)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_gloss_goes_to_first_use_and_can_be_rerun(self):
        self.terms(Edwin="（Edwin Tarrant）")
        self.set_zh("ch01-b0004", "埃德温·塔兰特（Edwin Tarrant）的账册。")
        self.assertEqual(run("annotate.py", self.d, "--write").returncode, 2)
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        before = self.zh("ch01-b0002")
        run("annotate.py", self.d)
        self.assertEqual(self.zh("ch01-b0002"), before)
        self.assertEqual(run("annotate.py", self.d, "--write").returncode, 0)
        self.assertIn("埃德温·塔兰特（Edwin Tarrant），", self.zh("ch01-b0002"))
        self.assertEqual(self.zh("ch01-b0004"), "埃德温·塔兰特的账册。")
        self.assertIn("改了 0 块", run("annotate.py", self.d, "--write").stderr)
        self.assertNotIn("← 应只在首现处", run("book.py", "terms", self.d, "--term", "Edwin Tarrant").stdout)

    def test_part_of_a_title_or_longer_name_is_not_first_use(self):
        self.terms(ledger="（ledger）")
        self.set_zh("ch01-b0002", "他读过《论账册》。")
        self.set_zh("ch01-b0003", "账册到处都是。")
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        run("annotate.py", self.d, "--write")
        self.assertEqual(self.zh("ch01-b0002"), "他读过《论账册》。")
        self.assertEqual(self.zh("ch01-b0003"), "账册（ledger）到处都是。")

    def test_notes(self):
        self.terms(Edwin="（Edwin Tarrant）")
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.notes({"id": "ch01-b0002", "after": "只有一场感冒。", "note": "英语里“抓住”和“得病”是同一个词（catch）"},
                   {"id": "ch01-b0001", "after": "小镇", "insert": "（约3公里）"})
        run("annotate.py", self.d, "--write")
        self.assertTrue(self.zh("ch01-b0002").endswith("只有一场感冒（译者注：英语里“抓住”和“得病”是同一个词（catch））。"))
        self.assertTrue(self.zh("ch01-b0001").endswith("小镇（约3公里）"))
        self.assertIn("改了 0 块", run("annotate.py", self.d, "--write").stderr)

    def test_bad_notes_write_nothing(self):
        self.terms(Edwin="（Edwin Tarrant）")
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        before = self.zh("ch01-b0002")
        for row, why in (({"after": "译文里没有这句", "note": "……"}, "出现 0 次"), ({"after": "，", "note": "……"}, "正好一次"),
                         ({"after": "埃德温·塔兰特", "note": "镇上的文书"}, "合成一条")):
            self.notes({"id": "ch01-b0002", **row})
            r = run("annotate.py", self.d, "--write")
            self.assertEqual(r.returncode, 1)
            self.assertIn(why, r.stdout)
            self.assertEqual(self.zh("ch01-b0002"), before)

    def test_length_ignores_annotations(self):
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        old = [x for x in run("book.py", "check", self.d, "--unit", "ch01-r1").stdout.split("\n") if "长度" in x or "分号" in x]
        self.set_zh("ch01-b0003", self.zh("ch01-b0003") + "（译者注：" + "这是一条很长很长的说明；" * 20 + "）")
        new = [x for x in run("book.py", "check", self.d, "--unit", "ch01-r1").stdout.split("\n") if "长度" in x or "分号" in x]
        self.assertEqual(old, new)


class FinalSplit(Base):
    def test_parts_carry_their_own_hashes(self):
        self.write("translations/ch02-r1.json", {"unit": "ch02-r1", "blocks": [
            {"id": b["id"], "zh": f"第{n}块"} for n, b in enumerate(self.read("source/sections/ch02.json"))]})
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1", "ch02-r1")
        self.set_zh("ch01-b0002", "这一块在统稿的时候从头到尾重新写过一遍。")
        self.set_zh("ch02-b0002", "另一章的这一块也在统稿时整个重新写过了。", unit="ch02-r1")
        code = "import sys; sys.path.insert(0, %r); import prompt; prompt.FINAL = 1; prompt.main()" % str(SKILL / "scripts")
        r = subprocess.run([sys.executable, "-B", "-c", code, str(self.d), "--card", "E.6c", "--unit", "ch01-r1", "ch02-r1"], capture_output=True, text=True)
        files = r.stdout.split()
        self.assertEqual(len(files), 2, r.stderr)
        for n, (f, unit, other) in enumerate(zip(files, ("ch01", "ch02"), ("ch02", "ch01")), 1):
            text = Path(f).read_text(encoding="utf-8")
            self.assertIn(f"final.spotcheck.{n}.json", text)
            self.assertIn(f'"{unit}-r1": "', text)
            self.assertNotIn(f"{other}-", text)
        one = run("prompt.py", self.d, "--card", "E.6c", "--unit", "ch01-r1", "ch02-r1").stdout.split()
        self.assertEqual(len(one), 1)

    def test_other_cards_take_one_unit(self):
        self.assertEqual(run("prompt.py", self.d, "--card", "E.2", "--unit", "ch01-r1", "ch02-r1").returncode, 2)


class ManyChapters(Base):
    """一个单元装两章。"""
    def setUp(self):
        super().setUp()
        st = self.read("structure.json")
        st["chapters"][1]["sections"][0]["unit"] = "ch01-r1"
        self.write("structure.json", st)
        t = self.read("translations/ch01-r1.json")
        t["blocks"] += [{"id": b["id"], "zh": f"第二章第{n}块的译文。"} for n, b in enumerate(self.read("source/sections/ch02.json"))]
        self.write("translations/ch01-r1.json", t)

    def test_coldread_takes_one_chapter(self):
        r = run("prompt.py", self.d, "--card", "E.7", "--chapter", "ch02")
        self.assertEqual(r.returncode, 0, r.stderr)
        sheet = (self.d / "work/ch02.zh.md").read_text(encoding="utf-8")
        self.assertIn("[ch02-b0001]", sheet)
        self.assertNotIn("[ch01-", sheet)

    def test_marks_of_the_other_chapter(self):
        for ch in ("ch01", "ch02"):
            i = f"{ch}-b0002"
            self.write(f"reviews/{ch}.coldread.json", {"marks": [{"mid": f"{i}-R-1", "id": i, "zh_quote": "", "type": "读着绊", "note": ""}],
                                                      "summaries": [{"section": "1", "reader_summary": "……"}]})
        self.write("reviews/ch01-r1.marks.json", [{"mid": f"{c}-b0002-R-1", "resolution": "冷读误读"} for c in ("ch01", "ch02")])
        self.assertNotIn("却有回查结论", self.status().stderr)
        self.write("reviews/ch01-r1.marks.json", [{"mid": "ch01-b0009-R-1", "resolution": "冷读误读"}])
        self.assertIn("却有回查结论", self.status().stderr)


class FourthBook(Base):
    """第四本书记下的问题。"""
    terms, notes, zh = Annotate.terms, Annotate.notes, Annotate.zh

    def src(self, i, **more):
        f = f"source/sections/{i[:4]}.json"
        data = self.read(f)
        next(b for b in data if b["id"] == i).update(more)
        self.write(f, data)

    def add(self, *terms):
        g = self.read("glossary.json")
        g["terms"] += [{"banned": [], "core": False, "status": "已定", "source": "……", "gloss_at_first": "不要", **t} for t in terms]
        self.write("glossary.json", g)

    def annotate(self):
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        r = run("annotate.py", self.d, "--write")
        self.assertIn("改了 0 块", run("annotate.py", self.d, "--write").stderr + ("改了 0 块" if r.returncode else ""))
        return r

    def test_gloss_skips_heading_and_brackets(self):
        self.terms(ledger="（ledger）")
        self.set_zh("ch01-b0001", "账册小镇")
        self.set_zh("ch01-b0002", "他们数面包（记在账册里）。账册很厚。")
        self.annotate()
        self.assertEqual(self.zh("ch01-b0001"), "账册小镇")
        self.assertEqual(self.zh("ch01-b0002"), "他们数面包（记在账册里）。账册（ledger）很厚。")

    def test_gloss_goes_outside_quotes(self):
        self.terms(ledger="（ledger）")
        self.set_zh("ch01-b0002", "所谓“账册”不过如此。")
        self.annotate()
        self.assertEqual(self.zh("ch01-b0002"), "所谓“账册”（ledger）不过如此。")
        self.assertNotIn("← 应只在首现处", run("book.py", "terms", self.d, "--term", "ledger").stdout)

    def test_shared_translation_follows_the_english(self):
        self.terms()
        self.add({"en": "clerk", "zh": "书记", "gloss_at_first": "（clerk）"}, {"en": "scribe", "zh": "书记"})
        self.src("ch01-b0002", text="The scribe counted.")
        self.set_zh("ch01-b0002", "书记在数。")
        self.set_zh("ch01-b0003", "书记承认了。")
        self.annotate()
        self.assertEqual(self.zh("ch01-b0002"), "书记在数。")
        self.assertEqual(self.zh("ch01-b0003"), "书记（clerk）承认了。")

    def test_same_note_twice_is_refused(self):
        self.terms(Edwin="（译者注：Edwin Tarrant，镇上的文书）")
        self.notes({"id": "ch01-b0002", "after": "只有一场感冒", "note": "Edwin Tarrant是文书"})
        self.assertIn("会插两遍", self.annotate().stdout)

    def test_waiver_survives_annotation(self):
        self.src("ch01-b0002", text="In 1871 and 1999 the council began to count.")
        one = lambda: [json.loads(x) for x in run("book.py", "check", self.d, "--unit", "ch01-r1").stdout.splitlines() if "1999" in x]
        a = one()[0]
        (self.d / "waivers.jsonl").write_text(json.dumps({k: a[k] for k in ("id", "check", "snippet", "zh_hash")} | {"reason": "合并了"}, ensure_ascii=False) + "\n", encoding="utf-8")
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        old = self.zh("ch01-b0002")
        self.set_zh("ch01-b0002", old.replace("塔兰特", "塔兰特（Edwin Tarrant）") + "（译者注：说明）")
        self.assertEqual(one(), [])
        self.set_zh("ch01-b0002", old.replace("不老实", "不诚实"))
        self.assertTrue(one()[0]["stale"])
        self.assertIn("批豁免以后改了", run("book.py", "rewaive", self.d, "--unit", "ch01-r1").stdout)

    def test_moving_a_note_is_a_small_edit(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import book
        b, n = book.Book(self.d), "（译者注：古代以色列每五十年一次的圣年，要释放奴隶）"
        self.assertEqual(list(b.not_small(f"在禧年免除债务{n}。", f"在禧年{n}免除债务。")), [])
        self.assertTrue(list(b.not_small(f"在禧年{n}免除债务。", f"在禧年{n.replace('要释放奴隶', '不释放奴隶')}免除债务。")))

    def test_short_words_match_whole(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import book
        self.assertEqual(book.english("art", "The article on arts."), [15])
        self.assertEqual(book.english("Universa", "a universal claim"), [])
        self.assertEqual(book.english("agent", "The principal-agent problem", ["principal-agent problem"]), [])
        self.assertTrue(book.english("heuristic", "heuristically"))

    def test_markdown_term_boundaries(self):
        sys.path.insert(0, str(SKILL / "scripts"))
        import book
        s = 'The _Crania_, __Crania__ and *Crania*.'
        self.assertEqual(book.english("Crania", s), [5, 16, 30])
        self.assertEqual(book.english("Globigerina mud", "_Globigerina_ mud"), [1])
        self.assertEqual(book.english("agent", "principal-_agent_ problem", ["principal-agent problem"]), [])
        self.assertEqual(book.english("art", "fine_art art_work _article_ _art"), [])
        self.assertEqual(book.english("fine_art", "_fine_art_"), [1])
        self.assertEqual(book.english("init", "`__init__` and _init_"), [16])
        self.assertEqual(book.english("art", r"\_art\_"), [])

    def test_emphasized_terms_in_unit_checks(self):
        self.locale()
        self.src("ch01-b0002", text="A _Crania_.")
        self.src("ch01-b0003", text="A _Crania_ and another _Crania_.")
        self.src("ch01-b0004", text="A fossil_Crania.")
        self.set_zh("ch01-b0002", "一隻髑髏貝。")
        self.add({"en": "Crania", "zh": "髑髏貝", "status": "待定", "gloss_at_first": ""})
        r = run("book.py", "terms", self.d, "--term", "Crania")
        self.assertIn("原文出现 2 块，没用定译 1 块", r.stdout)
        self.assertIn("ch01-b0003", r.stdout)
        for flag in ("--pending", "--gloss"):
            self.assertIn("Crania", run("book.py", "terms", self.d, flag, "--unit", "ch01-r1").stdout)
        r = run("prompt.py", self.d, "--card", "E.16", "--unit", "ch01-r1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("ch01-b0002", (self.d / "work/terms.1.md").read_text(encoding="utf-8"))

    def test_italics_and_temp_dir_in_prompt(self):
        self.src("ch01-b0004", html="<p>A ledger is a form of <i>attention</i>.</p>")
        out = run("prompt.py", self.d, "--card", "E.2", "--unit", "ch01-r1").stdout.strip()
        self.assertIn("work/tmp/ch01-r1.E.2", Path(out).read_text(encoding="utf-8"))
        self.assertTrue((self.d / "work/tmp/ch01-r1.E.2").is_dir())
        self.assertIn("原文斜体：attention", (self.d / "work/ch01-r1.pair.md").read_text(encoding="utf-8"))

    def test_middle_chapter_is_not_the_beginning(self):
        self.write("structure.json", {"chapters": self.read("structure.json")["chapters"][1:]})
        text = lambda *a: Path(run("prompt.py", self.d, "--card", "E.7", "--chapter", "ch02", *a).stdout.strip()).read_text(encoding="utf-8")
        self.assertIn("不是全书的开头", text())
        self.assertIn("统筹补充：前一章讲面包", text("--about", "前一章讲面包"))

    def test_half_written_json(self):
        (self.d / "reviews/ch01-r1.A.json").write_text("[{", encoding="utf-8")
        self.assertIn("还没写完", self.status().stderr)


class Tables(Readback):

    def table(self, rows):
        return "<table>" + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</table>"

    def test_empty_cell_must_stay(self):
        data = self.read("source/sections/ch02.json")
        data[2] = {**data[2], "type": "table", "text": "Rule | Silver | Golden\nNote |  | Do unto others"}
        self.write("source/sections/ch02.json", data)
        t = self.read("translations/ch02-r1.json")
        t["blocks"][2]["zh"] = "规则 | 白银法则 | 黄金法则\n说明 |  | 你们愿意人怎样待你们"
        self.write("translations/ch02-r1.json", t)
        k = len(self.zh) - 7 + 2
        head = ["规则", "白银法则", "黄金法则"]
        for row, code in ((["说明", "", "你们愿意人怎样待你们"], 0), (["说明", "你们愿意人怎样待你们", ""], 1), (["说明", "你们愿意人怎样待你们"], 1)):
            r = self.check("t.epub", self.zh[:k] + [self.table([head, row])] + self.zh[k + 1:])
            self.assertEqual(r.returncode, code, r.stdout)
            self.assertEqual("表格错栏" in r.stdout, bool(code))

    def test_moved_chapter_is_only_listed(self):
        r = self.check("m.epub", self.zh[4:] + self.zh[:4])
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("整章挪了位置", r.stdout)

    def test_placeholder_entity_and_stars(self):
        t = self.read("translations/ch02-r1.json")
        t["blocks"][3]["zh"] = "先看⟦46⟧这个式子，其中s &lt; t，别说狗***屁不通的话。"
        self.write("translations/ch02-r1.json", t)
        k = len(self.zh) - 7 + 3
        r = self.check("p.epub", self.zh[:k] + ['先看<img src="a.jpg"/>这个式子，其中s &lt; t，别说狗***屁不通的话。'] + self.zh[k + 1:])
        self.assertEqual(r.returncode, 0, r.stdout)


class FifthBook(Base):
    """第五本书（对话多、金额多的纪实书）记下的问题。"""
    alarms, src, add = Alarms.alarms, FourthBook.src, FourthBook.add
    terms, zh = Annotate.terms, Annotate.zh

    def test_numbers_split_by_italics_and_ranges(self):
        for en, zh in (("$3.1 <em>million</em>", "310万美元"), ("the early 2000s", "21世纪初"), ("more than $20 billion", "200多亿美元"),
                       ("$200 to $400 billion", "2000亿～4000亿美元"), ("a 1-in-10,000 chance", "万分之一的可能"), ("a 1-in-500 chance", "五百分之一的可能")):
            self.assertEqual(self.alarms(en, zh), [], en)
        for en, zh, n in (("$3.1 <em>million</em>", "3100万美元", "3.1"), ("the early 2000s", "20世纪初", "2000"), ("$20 billion", "200多亿美元", "20"),
                          ("$200 to $400 billion", "300亿～4000亿美元", "200"), ("a 1-in-500 chance", "千分之一的可能", "500")):
            self.assertIn(("数字", n), self.alarms(en, zh), en)

    def test_words_that_do_not_hedge(self):
        for en in ("At some point he left.", "Banks, most notably Lehman, fell.", "It is not nearly as odd.", "She couldn't possibly own more.", "He sold so that they might buy."):
            self.assertEqual(self.alarms(en, "他走了。"), [], en)
        for en, w in (("Some men left.", "some"), ("Most men left.", "most"), ("He might leave.", "might")):
            self.assertIn(("限定语", w), self.alarms(en, "他走了。"), en)

    def test_mixed_apostrophes(self):
        self.set_zh("ch01-b0002", "他去了McDonald's。")
        self.assertNotIn("撇号", run("book.py", "check", self.d).stdout)
        self.set_zh("ch01-b0003", "他去了Lloyd’s和Moody’s。")
        self.assertIn("撇号", run("book.py", "check", self.d).stdout)

    def test_old_names_in_rules(self):
        self.terms()
        self.add({"en": "clerk", "zh": "书记", "banned": ["文员"]})
        (self.d / "rulings.md").write_text("- clerk 译“文员”\n- 用“书记”，不用“文员”\n", encoding="utf-8")
        r = run("book.py", "terms", self.d, "--old")
        self.assertEqual(r.returncode, 0)
        self.assertIn("rulings.md:1 ", r.stdout)
        self.assertNotIn("rulings.md:2 ", r.stdout)

    def test_gloss_where_the_english_is_missing(self):
        self.terms()
        self.add({"en": "buy side", "zh": "买方", "gloss_at_first": "（buy side）"})
        self.set_zh("ch01-b0002", "互换的买方来了。")
        for en, told in (("The buyer of the swap came.", True), ("The buy-side people came.", False)):
            self.src("ch01-b0002", text=en)
            (self.assertIn if told else self.assertNotIn)("原文里没有 buy side", run("annotate.py", self.d).stdout)

    def test_readthrough_marks_belong_elsewhere(self):
        self.write("reviews/ch01.coldread.json", {"chapter": "ch01", "marks": [], "summaries": []})
        self.write("reviews/ch01-r1.marks.json", [{"mid": "ch01-b0002-T1-1", "resolution": "冷读误读", "reason": "……"}])
        r = self.status()
        self.assertEqual(r.returncode, 2)
        self.assertIn("final.readthrough", r.stderr)

    def test_readthrough_lists_settled_marks(self):
        zh = self.zh("ch01-b0002")
        mark = {"id": "ch01-b0002", "type": "读着绊", "note": "……", "resolution": "原文本身就难"}
        self.write("reviews/ch01.coldread.json", {"chapter": "ch01", "summaries": [], "marks": [
            {**mark, "mid": "ch01-b0002-R-1", "zh_quote": zh[:6]}, {**mark, "mid": "ch01-b0002-R-2", "zh_quote": "早就改掉的一句"}]})
        run("prompt.py", self.d, "--card", "E.11", "--chapter", "ch01")
        text = (self.d / "work/final.E.11.1.settled.md").read_text(encoding="utf-8")
        self.assertIn(zh[:6], text)
        self.assertNotIn("早就改掉", text)


if __name__ == "__main__":
    unittest.main()
