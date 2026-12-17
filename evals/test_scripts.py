#!/usr/bin/env python3
"""脚本的回归测试，不调用模型。用法: python3 evals/test_scripts.py"""
import json, subprocess, sys, tempfile, unittest, zipfile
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


class Prompts(Base):
    def prompt(self, *a):
        r = run("prompt.py", self.d, *a)
        self.assertEqual(r.returncode, 0, r.stderr)
        return Path(r.stdout.strip()).read_text(encoding="utf-8")

    def test_no_placeholder_left(self):
        import re
        run("book.py", "snapshot", self.d, "--unit", "ch01-r1")
        self.write("reviews/ch01-r1.responses.json", self.read("reviews/ch01-r1.responses.json")[1:2])
        for a in (["E.1", "--unit", "ch02-r1"], ["E.2", "--unit", "ch01-r1"], ["E.3", "--unit", "ch01-r1"], ["E.4c", "--unit", "ch01-r1"],
                  ["E.5", "--unit", "ch01-r1"], ["E.6", "--unit", "ch01-r1", "--since", "1"], ["E.6b", "--unit", "ch01-r1"], ["E.7", "--chapter", "ch01"]):
            left = set(re.findall(r"<[^<>\n]+>", self.prompt("--card", *a))) - {"<块编号>", "<序号>"}
            self.assertFalse(left, (a, left))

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


if __name__ == "__main__":
    unittest.main()
