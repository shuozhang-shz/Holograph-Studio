"""P6: one local HTML page with every course test page (contains the person's handwriting: keep it
on this machine / the lab server, do not publish).

  python -m p6.gallery --pages runs/p6/pages --log runs/p6/run_pages.log --out runs/p6/gallery.html

Per document: the source (Markdown or .tex) next to the written page; the photo and scan looks
where they were made; at the end the P5 layout (mathtext) against the P6 layout (TeX) on one page,
the per-document time and everything the log says could not be written.
"""
import argparse
import glob
import html
import os
import re

from p3.showcase import b64

COURSE = {"algo": "数据结构与算法", "calculus": "Calculus III", "chem": "普通化学", "circuits": "电路原理",
          "complex": "复变函数", "control": "Control Systems", "discrete": "Discrete Mathematics",
          "econ": "Intermediate Microeconomics", "em": "Electromagnetism", "linalg": "线性代数",
          "mechanics": "理论力学", "numerical": "数值分析", "pde": "数学物理方程", "physchem": "物理化学",
          "physics": "Physics 2", "prob": "概率论与数理统计", "quantum": "Quantum Mechanics",
          "signals": "Signals and Systems", "stats": "应用统计", "thermo": "热力学与统计物理"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", default="runs/p6/pages")
    ap.add_argument("--log", default="runs/p6/run_pages.log")
    ap.add_argument("--src", default="tests/courses")
    ap.add_argument("--out", default="runs/p6/gallery.html")
    a = ap.parse_args()
    log = open(a.log, encoding="utf-8", errors="replace").read() if os.path.exists(a.log) else ""
    times = dict(re.findall(r"^TIME (\S+) ([\d.]+) s", log, re.M))
    gaps = sorted(set(re.findall(r"^no handwriting for (.*)$", log, re.M)))
    errs = sorted(set(re.findall(r"^(TeX error: .*|TeX could not .*|warning: .*)$", log, re.M)))
    docs = sorted({re.sub(r"_\d+_(ipad|photo|scan)\.\w+$", "", os.path.basename(f))
                   for f in glob.glob(os.path.join(a.pages, "*_1_ipad.png"))})
    rows = []
    for d in docs:
        if d.startswith("hw_linear"):
            continue
        stem, ext = d.rsplit("_", 1)
        src = os.path.join(a.src, f"{stem}.{ext}")
        if stem.startswith("fig_"):
            stem = stem[4:]
            src = os.path.join("tests/figures", f"{stem}.{ext}")
        text = open(src, encoding="utf-8").read() if os.path.exists(src) else ""
        course = COURSE.get(stem.split("_")[0], stem) + ("（带图）" if d.startswith("fig_") else "")
        imgs = "".join(f'<img src="{b64(f)}" alt="{html.escape(os.path.basename(f))}">'
                       for f in sorted(glob.glob(os.path.join(a.pages, f"{d}_*")))
                       if re.search(r"_\d+_(ipad|photo|scan)\.", f))
        rows.append(f'<section><h2>{html.escape(course)} <small>{html.escape(stem + "." + ext)}'
                    f' · {times.get(d, "?")} s</small></h2><div class="row"><pre>{html.escape(text)}</pre>'
                    f'<div class="imgs">{imgs}</div></div></section>')
    cmp_ = ""
    m, t = os.path.join(a.pages, "hw_linear_mathtext_1_ipad.png"), os.path.join(a.pages, "hw_linear_tex_1_ipad.png")
    if os.path.exists(m) and os.path.exists(t):
        cmp_ = (f'<section><h2>同一份作业：P5 排版（mathtext）和 P6 排版（XeLaTeX）</h2><div class="pair">'
                f'<figure><img src="{b64(m)}"><figcaption>P5 mathtext</figcaption></figure>'
                f'<figure><img src="{b64(t)}"><figcaption>P6 XeLaTeX</figcaption></figure></div></section>')
    probs = "".join(f"<li>{html.escape(g)}</li>" for g in gaps + errs) or "<li>无</li>"
    page = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>P6 课程测试页</title>
<style>
:root{{--bg:#f6f5f1;--fg:#1d1d1f;--mut:#6b6b70;--card:#fff;--line:#e3e1da}}
@media (prefers-color-scheme:dark){{:root{{--bg:#18181a;--fg:#ececee;--mut:#9a9aa0;--card:#232326;--line:#38383c}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC",sans-serif;margin:0;padding:24px 16px}}
main{{max-width:1500px;margin:auto}} h1{{font-size:22px}} h2{{font-size:17px;margin:0 0 8px}} small{{color:var(--mut);font-weight:400}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:14px 0}}
.row{{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:14px}}
pre{{white-space:pre-wrap;font-size:12px;color:var(--mut);margin:0;max-height:900px;overflow:auto}}
.imgs{{display:flex;gap:8px;flex-wrap:wrap}} .imgs img{{width:calc(50% - 4px);min-width:280px;border:1px solid var(--line)}}
.pair{{display:grid;grid-template-columns:1fr 1fr;gap:10px}} .pair img{{width:100%;border:1px solid var(--line)}}
figure{{margin:0}} figcaption{{color:var(--mut);text-align:center}}
@media (max-width:800px){{.row,.pair{{grid-template-columns:1fr}} .imgs img{{width:100%}}}}
</style></head><body><main>
<h1>P6 课程测试页：Markdown / .tex → 手写</h1>
<p>左边是输入原文，右边是写出来的页面。字迹是 me_auto（只用作业 PDF 建的档）。仅本机查看，不要发布。</p>
<section><h2>没写出来的</h2><ul>{probs}</ul></section>
{cmp_}
{''.join(rows)}
</main></body></html>"""
    open(a.out, "w", encoding="utf-8").write(page)
    print(a.out, len(rows), "documents")


if __name__ == "__main__":
    main()
