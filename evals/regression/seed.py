#!/usr/bin/env python3
"""按植入清单把错误写进一本干净的样本书，生成给审校跑的副本。只用标准库。

用法: seed.py <干净的书目录> <植入清单.json> <输出目录> [--process 完整|精简]

副本里只有审校该看到的东西：原文、守则、术语表、结构、各节论点和带错的译文。
译者备注、快照、审校记录和植入清单都不带过去。输出目录放在本仓库外面，免得被测的代理翻到答案。

植入清单的每一条：
  sid        编号
  id         块编号
  type       植入类型，如“丢限定语”，报表按它分组
  category   这处错误该归的类别（review-rules.md）
  severity   P1、P2 或 P3
  en         原文里对应的片段，照抄
  zh_clean   干净译文里要换掉的片段，在这一块里只出现一次
  zh_seeded  换成什么；删句子的，把前一句也抄进 zh_clean，zh_seeded 只留前一句
  zh_mark    可选：zh_seeded 里真正出错的那几个字，比对时以它为准；不写就用整个 zh_seeded
  what       一句话说明
  also       可选：别处也算报中这一条的片段，如 [{"id": "ch01-b0031", "zh": "佩蒂格鲁太太"}]，用于前后不一的错误

退出码: 0 正常；2 清单或文件有错。
"""
import argparse, json, re, shutil, sys
from pathlib import Path

NEED = ["sid", "id", "type", "category", "severity", "en", "zh_clean", "zh_seeded", "what"]
SNAPSHOT = re.compile(r"\.r\d+\.json$")
KEEP = ["本书守则.md", "样板段落.md", "glossary.json", "check_config.json", "waivers.jsonl", "decisions.md", "rulings.md"]


def die(msg):
    print(f"错误：{msg}", file=sys.stderr)
    sys.exit(2)


def read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        die(f"{path} 读不了：{e}")


def load_seeds(path):
    seeds = read(path).get("seeds", [])
    ids = [s.get("sid") for s in seeds]
    for s in seeds:
        lost = [k for k in NEED if not s.get(k)]
        if lost:
            die(f"{path} 的 {s.get('sid', '?')} 缺字段 {'、'.join(lost)}")
        if s["zh_clean"] == s["zh_seeded"]:
            die(f"{s['sid']} 的 zh_clean 和 zh_seeded 一样，没有植入任何东西")
        if s.get("zh_mark") and s["zh_mark"] not in s["zh_seeded"]:
            die(f"{s['sid']} 的 zh_mark 不在 zh_seeded 里")
        if ids.count(s["sid"]) > 1:
            die(f"植入编号重复：{s['sid']}")
    return seeds


def source_text(book):
    return {b["id"]: b.get("text", "") for f in sorted((Path(book) / "source/sections").glob("*.json")) for b in read(f)}


def clean_text(book):
    """{块编号: 译文}，只取当前译文，不取快照。"""
    out = {}
    for f in sorted((Path(book) / "translations").glob("*.json")):
        if not SNAPSHOT.search(f.name):
            out.update({b["id"]: b["zh"] for b in read(f)["blocks"]})
    return out


def apply(zh, src, seeds):
    """返回植入后的 {块编号: 译文}。每条植入的片段都要找得到、只出现一次，互相不重叠。"""
    zh = dict(zh)
    for s in seeds:
        if s["id"] not in zh:
            die(f"{s['sid']}：没有块 {s['id']}")
        if s["en"] not in src.get(s["id"], ""):
            die(f"{s['sid']}：原文片段在 {s['id']} 里找不到：{s['en']!r}")
        n = zh[s["id"]].count(s["zh_clean"])
        if n != 1:
            die(f"{s['sid']}：zh_clean 在 {s['id']} 里出现 {n} 次，应正好 1 次（可能被同一块的另一条植入改掉了）：{s['zh_clean']!r}")
        zh[s["id"]] = zh[s["id"]].replace(s["zh_clean"], s["zh_seeded"])
    for s in seeds:
        for o in s.get("also", []):
            if o.get("id") not in zh or not (o.get("zh") or o.get("en")) or (o.get("zh") or "") not in zh[o["id"]] or (o.get("en") or "") not in src[o["id"]]:
                die(f"{s['sid']} 的 also 有一项找不到：{o}")
        if zh[s["id"]].count(s.get("zh_mark") or s["zh_seeded"]) != 1:
            die(f"{s['sid']}：植入后的片段在 {s['id']} 里不是正好出现 1 次，比对时会认错位置；换一个更长的 zh_seeded 或 zh_mark")
    return zh


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("book")
    p.add_argument("seeds")
    p.add_argument("out")
    p.add_argument("--process", choices=["完整", "精简"], default="完整")
    a = p.parse_args()
    book, out = Path(a.book), Path(a.out)
    if out.exists() and any(out.iterdir()):
        die(f"{out} 已有内容；换一个空目录")
    seeds = load_seeds(a.seeds)
    zh = apply(clean_text(book), source_text(book), seeds)
    for name in KEEP:
        if (book / name).exists():
            out.mkdir(parents=True, exist_ok=True)
            shutil.copy2(book / name, out / name)
    shutil.copytree(book / "source", out / "source")
    st = read(book / "structure.json")
    st.pop("process", None)
    if a.process == "精简":
        st["process"] = "精简"
    (out / "structure.json").write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    for sub in ("translations", "notes", "reviews"):
        (out / sub).mkdir()
    for f in (book / "notes").glob("*.chapter_notes.json"):
        shutil.copy2(f, out / "notes" / f.name)
    for f in sorted((book / "translations").glob("*.json")):
        if SNAPSHOT.search(f.name):
            continue
        data = read(f)
        data["blocks"] = [{"id": b["id"], "zh": zh[b["id"]], **({"keep_original": True} if b.get("keep_original") else {})} for b in data["blocks"]]
        (out / "translations" / f.name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"植入 {len(seeds)} 处，涉及 {len({s['id'] for s in seeds})} 块；副本在 {out}")


if __name__ == "__main__":
    main()
