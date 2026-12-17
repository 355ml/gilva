#!/usr/bin/env python3
"""测触发：逐条把 trigger_queries.json 里的话发给 claude，看它会不会调用 gilva。

用法: run_trigger.py [--model M] [--runs N] [--jobs N] [--out 结果.json]

skill 只链进一个临时项目目录，不装到用户目录。只开放 Skill 工具，一看到第一步动作就停，
所以不会真的开始翻译。会消耗 claude 的用量：默认 20 条各 1 次。
结果会受本机已装的其他 skill 影响。需要已登录的 claude 命令行。
退出码: 0 全部符合预期；1 有不符；2 没能跑起来。
"""
import argparse, concurrent.futures, json, subprocess, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def ask(query, model, cwd):
    """返回 (是否调用了 gilva, 调用了哪个 skill, 出错信息)。"""
    cmd = ["claude", "-p", query, "--output-format", "stream-json", "--verbose", "--tools", "Skill",
           "--strict-mcp-config", "--no-session-persistence"] + (["--model", model] if model else [])
    p = subprocess.Popen(cmd, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    seen = False
    try:
        for line in p.stdout:
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            if e.get("type") == "system" and e.get("subtype") == "init":
                seen = "gilva" in json.dumps(e.get("skills", e.get("slash_commands", [])))
            if e.get("type") == "result":
                return False, None, e.get("result") if e.get("is_error") else None if seen else "gilva 没有加载"
            if e.get("type") == "assistant":
                for c in e["message"]["content"]:
                    if c.get("type") == "tool_use" and c["name"] == "Skill":
                        name = c["input"].get("skill", "")
                        return name.split(":")[-1] == "gilva", name, None
        return False, None, p.stderr.read()[:300] or "没有结果"
    finally:
        p.kill()
        p.wait()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out")
    a = ap.parse_args()
    queries = json.loads((HERE / "trigger_queries.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as d:
        link = Path(d) / ".claude/skills/gilva"
        link.parent.mkdir(parents=True)
        link.symlink_to(HERE.parent / "skills/gilva")
        with concurrent.futures.ThreadPoolExecutor(a.jobs) as ex:
            got = list(ex.map(lambda q: [ask(q["query"], a.model, d) for _ in range(a.runs)], queries))
    out, wrong, failed = [], 0, 0
    for q, rs in zip(queries, got):
        errs = [e for *_, e in rs if e]
        rate = sum(r[0] for r in rs) / len(rs)
        ok = not errs and (rate >= 0.5) == q["should_trigger"]
        failed += bool(errs)
        wrong += not ok and not errs
        out.append({**q, "rate": rate, "called": [r[1] for r in rs], "ok": ok, "errors": errs})
        others = sorted({r[1] for r in rs if r[1] and not r[0]})
        print(f"{'出错' if errs else '符合' if ok else '不符'}  触发率 {rate:.2f}  应{'' if q['should_trigger'] else '不'}触发  {q['query'][:40]}"
              + (f"  → 调用了 {', '.join(others)}" if others else "") + (f"  {errs[0][:120]}" if errs else ""))
    print(f"{len(out)} 条：符合 {len(out) - wrong - failed}，不符 {wrong}，出错 {failed}", file=sys.stderr)
    if a.out:
        Path(a.out).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    sys.exit(2 if failed else 1 if wrong else 0)


if __name__ == "__main__":
    main()
