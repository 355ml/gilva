"""把 pair.py make 出的 sheet.md 做成一个判题网页：一次一题，按 1/2/3 作答，答案存在浏览器里，判完可复制或下载答卷。

用法: judge.py <sheet.md> <输出.html> [标题] [存答案用的键]

网页里只有题目，没有答案。键默认取输出文件所在目录的名字；两次比较的键不同，答案才不会串。
"""
import json, re, sys
from pathlib import Path
text = Path(sys.argv[1]).read_text(encoding="utf-8")
head, *parts = re.split(r"^## 第 (\d+) 题\n", text, flags=re.M)
ask = head.replace("# 成对比较", "").strip()
qs = []
for n, body in zip(parts[::2], parts[1::2]):
    m = re.search(r"原文：(.*?)\n\n\*\*左\*\*：(.*?)\n\n\*\*右\*\*：(.*?)\s*\Z", body, re.S)
    qs.append({"q": int(n), "src": m[1].strip(), "left": m[2].strip(), "right": m[3].strip()})
html = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{--bg:#f6f4ef;--card:#fffdf9;--ink:#1f1d1a;--mute:#6f6a62;--line:#ddd7cc;--accent:#8a3b12;--accent-bg:#f3e3d6;--done:#3d6b4f}
@media (prefers-color-scheme:dark){:root{--bg:#191817;--card:#222120;--ink:#ece8e1;--mute:#a09a90;--line:#3a3836;--accent:#e2a077;--accent-bg:#3a2a20;--done:#8fc3a2}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.75 -apple-system,"PingFang SC","Hiragino Sans GB","Noto Sans CJK SC",sans-serif}
.wrap{max-width:1180px;margin:0 auto;padding:20px 24px 120px}
header{display:flex;align-items:baseline;gap:16px;flex-wrap:wrap;margin-bottom:6px}
h1{font-size:18px;margin:0;font-weight:600}
.count{color:var(--mute);font-variant-numeric:tabular-nums}
.ask{color:var(--mute);font-size:14px;margin:0 0 14px;max-width:70em}
.dots{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:18px}
.dot{width:30px;height:30px;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--mute);font:13px/1 inherit;font-variant-numeric:tabular-nums;cursor:pointer;padding:0}
.dot.answered{background:var(--done);border-color:var(--done);color:#fff}
.dot.current{outline:2px solid var(--accent);outline-offset:1px;color:var(--ink)}
.dot.answered.current{color:#fff}
.src{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 18px;margin-bottom:14px;font-family:Georgia,"Times New Roman",serif;font-size:16px;line-height:1.65}
.label{font:600 12px/1 -apple-system,sans-serif;letter-spacing:.08em;color:var(--mute);margin-bottom:8px}
.pair{display:grid;grid-template-columns:1fr 1fr;gap:14px}
@media (max-width:760px){.pair{grid-template-columns:1fr}}
.side{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 18px;cursor:pointer;text-align:left;color:inherit;font:inherit;line-height:1.9;font-size:17px}
.side:hover{border-color:var(--accent)}
.side.picked{border-color:var(--accent);background:var(--accent-bg)}
.side p{margin:0;white-space:pre-wrap}
.bar{position:fixed;left:0;right:0;bottom:0;background:var(--card);border-top:1px solid var(--line);padding:12px 24px}
.bar-in{max-width:1180px;margin:0 auto;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
button.choice,button.nav,button.act{font:inherit;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--ink);padding:9px 16px;cursor:pointer}
button.choice{min-width:132px}
button.choice.picked{background:var(--accent);border-color:var(--accent);color:#fff}
button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
kbd{font:12px/1 ui-monospace,Menlo,monospace;border:1px solid var(--line);border-radius:4px;padding:2px 5px;margin-left:6px;color:var(--mute);background:var(--card)}
button.choice.picked kbd{color:#fff;border-color:#fff8;background:transparent}
.spacer{flex:1}
.done{display:none;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:18px;margin-top:18px}
.done.show{display:block}
.done h2{font-size:16px;margin:0 0 6px}
.done p{margin:0 0 12px;color:var(--mute);font-size:14px}
textarea{width:100%;height:92px;font:13px/1.5 ui-monospace,Menlo,monospace;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:10px}
.tip{color:var(--mute);font-size:13px}
@media (max-width:760px){.bar{padding:10px 12px}.bar-in{gap:6px;flex-wrap:nowrap}.bar .tip,.bar .spacer,.bar kbd{display:none}button.choice{min-width:0;flex:1;padding:9px 4px}button.nav{padding:9px 10px;white-space:nowrap}.wrap{padding:14px 14px 90px}}
</style>
</head>
<body>
<div class="wrap">
  <header><h1>__TITLE__</h1><span class="count" id="count"></span></header>
  <p class="ask" id="ask"></p>
  <div class="dots" id="dots"></div>
  <div class="src"><div class="label">原文</div><div id="src"></div></div>
  <div class="pair">
    <button class="side" id="left"><div class="label">左</div><p id="leftText"></p></button>
    <button class="side" id="right"><div class="label">右</div><p id="rightText"></p></button>
  </div>
  <div class="done" id="done">
    <h2>全部判完了</h2>
    <p>答案已经存在这个页面里。回到对话里说一声“判完了”即可；也可以点下面的按钮复制或下载答卷。答案随时能改，点上面的题号回去重判。</p>
    <textarea id="out" readonly></textarea>
    <div style="margin-top:10px;display:flex;gap:10px;align-items:center">
      <button class="act" id="copy">复制答卷</button>
      <button class="act" id="save">下载 answers.json</button>
      <span class="tip" id="copied"></span>
    </div>
  </div>
</div>
<div class="bar"><div class="bar-in">
  <button class="choice" data-v="左">左边好<kbd>1</kbd></button>
  <button class="choice" data-v="平">差不多<kbd>2</kbd></button>
  <button class="choice" data-v="右">右边好<kbd>3</kbd></button>
  <span class="spacer"></span>
  <span class="tip">选完自动跳到下一题</span>
  <button class="nav" id="prev">上一题<kbd>←</kbd></button>
  <button class="nav" id="next">下一题<kbd>→</kbd></button>
</div></div>
<script>
const ASK = __ASK__;
const QS = __QS__;
const KEY = "__KEY__";
let ans = {};
try { ans = JSON.parse(localStorage.getItem(KEY) || "{}"); } catch (e) {}
let cur = Math.max(0, QS.findIndex(q => !ans[q.q]));
const $ = id => document.getElementById(id);
$("ask").textContent = ASK;
const dots = QS.map((q, i) => {
  const b = document.createElement("button");
  b.className = "dot"; b.textContent = q.q; b.title = "第 " + q.q + " 题";
  b.onclick = () => { cur = i; render(); };
  $("dots").appendChild(b); return b;
});
function answersOut() {
  const o = {}; QS.forEach(q => o[q.q] = ans[q.q] || ""); return JSON.stringify(o, null, 1);
}
window.gilvaAnswers = () => JSON.parse(answersOut());
function render() {
  const q = QS[cur], n = QS.filter(x => ans[x.q]).length;
  $("count").textContent = "第 " + q.q + " 题 / 共 " + QS.length + " 题 · 已判 " + n;
  $("src").textContent = q.src; $("leftText").textContent = q.left; $("rightText").textContent = q.right;
  $("left").classList.toggle("picked", ans[q.q] === "左");
  $("right").classList.toggle("picked", ans[q.q] === "右");
  document.querySelectorAll(".choice").forEach(b => b.classList.toggle("picked", ans[q.q] === b.dataset.v));
  dots.forEach((d, i) => { d.classList.toggle("answered", !!ans[QS[i].q]); d.classList.toggle("current", i === cur); });
  $("done").classList.toggle("show", n === QS.length);
  $("out").value = answersOut();
  window.scrollTo({ top: 0 });
}
function pick(v) {
  ans[QS[cur].q] = v;
  localStorage.setItem(KEY, JSON.stringify(ans));
  const next = QS.findIndex((q, i) => i > cur && !ans[q.q]);
  if (next >= 0) cur = next; else if (cur < QS.length - 1 && QS.some(q => !ans[q.q])) cur = QS.findIndex(q => !ans[q.q]);
  render();
}
function move(d) { cur = Math.min(QS.length - 1, Math.max(0, cur + d)); render(); }
$("left").onclick = () => pick("左");
$("right").onclick = () => pick("右");
document.querySelectorAll(".choice").forEach(b => b.onclick = () => pick(b.dataset.v));
$("prev").onclick = () => move(-1);
$("next").onclick = () => move(1);
document.addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey) return;
  const k = { "1": "左", "2": "平", "3": "右" }[e.key];
  if (k) { pick(k); e.preventDefault(); }
  else if (e.key === "ArrowLeft") { move(-1); e.preventDefault(); }
  else if (e.key === "ArrowRight") { move(1); e.preventDefault(); }
});
$("copy").onclick = async () => {
  try { await navigator.clipboard.writeText(answersOut()); $("copied").textContent = "已复制"; }
  catch (e) { $("out").select(); $("copied").textContent = "请手动复制上面的文字"; }
};
$("save").onclick = () => {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([answersOut() + "\n"], { type: "application/json" }));
  a.download = "answers.json"; a.click();
};
render();
</script>
</body>
</html>
"""
esc = lambda x: json.dumps(x, ensure_ascii=False).replace("</", "<\\/")
Path(sys.argv[2]).write_text(html.replace("__TITLE__", sys.argv[3] if len(sys.argv) > 3 else "成对比较").replace("__KEY__", sys.argv[4] if len(sys.argv) > 4 else "gilva-pairwise-" + Path(sys.argv[2]).resolve().parent.name).replace("__ASK__", esc(ask)).replace("__QS__", esc(qs)), encoding="utf-8")
print(len(qs), "题")
