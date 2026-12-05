"""P10: one local page with every preset writing the same homework (Chinese and English), what it is
made of, and the checks. Pages are generated text in blended styles (no real person's glyphs),
but CASIA is research-only: keep the page local.

  python -m p10.gallery      # runs/p10/gallery.html
"""
import base64
import html
import io
import json
import os

NAMES = {"neat": "工整", "hurried": "潦草", "round": "圆润", "tall": "瘦长", "wide": "扁宽", "slanted": "右斜",
         "cursive": "连笔", "upright": "方正", "big": "字大", "small": "字小",
         "neat_slim": "工整清秀", "neat_round": "工整圆润", "neat_slant": "工整右斜", "neat_square": "工整楷正",
         "neatest": "最工整", "kai": "楷书工整", "wenkai": "文楷工整", "yozai": "悠哉硬笔", "xiaolai": "小赖圆体", "yozaipen": "悠哉手写"}


def thumb(f, w=1100):
    from PIL import Image
    im = Image.open(f).convert("RGB")
    im.thumbnail((w, int(w * 1.6)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=84)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def main():
    R = "runs/p10"
    wid = json.load(open(f"{R}/writer_id_check.json")) if os.path.exists(f"{R}/writer_id_check.json") else {}
    pc = json.load(open(f"{R}/page_check.json")) if os.path.exists(f"{R}/page_check.json") else {}
    sec = []
    for n, zh in NAMES.items():
        imgs = "".join(f'<figure><img loading="lazy" src="{thumb(f)}"><figcaption>{html.escape(os.path.basename(f))}</figcaption></figure>'
                       for f in sorted(p for p in (f"{R}/pages/{d}_{n}_1_ipad.png" for d in ("prob", "calc")) if os.path.exists(p)))
        w = wid.get("presets", {}).get(n, {})
        lg = pc.get("legibility", {}).get(n, {})
        facts = []
        if w:
            facts.append(f"离它最近的真人：书写者 {w['nearest_writer']}，突出程度 {w['standout']:.2f}"
                         f"（真人认本人时 {100 * w['share_real_more_distinct']:.0f}% 比这更突出）")
        if lg:
            facts.append("可读率：汉字 {:.1%}，数字 {:.1%}，字母 {:.1%}".format(lg.get("cjk", 0), lg.get("digit", 0), lg.get("latin", 0)))
        sec.append(f'<section><h2>{zh} <small>preset_{n}</small></h2><p class="m">{"；".join(facts)}</p>'
                   f'<div class="imgs">{imgs}</div></section>')
    sp = pc.get("same_person", {})
    summary = ""
    if wid:
        summary += (f"<li>书写者识别：真人从 30 个没见过的字认出本人的比例 {wid['real_top1']:.1%}（{wid['n_writers']} 人）。</li>")
    if sp:
        summary += (f"<li>同一页的汉字和数字像不像同一个人（B2 判别器）：真人对预设 AUC {sp['auc_real_vs_presets']:.3f}"
                    f"（0.5 最好；真人对换了别人的数字是 {sp['auc_real_vs_mismatch']:.3f}）。</li>")
    rw = pc.get("legibility", {}).get("real_writers", {})
    if rw:
        summary += "<li>真人写同样的字，可读率：汉字 {:.1%}，数字 {:.1%}，字母 {:.1%}。</li>".format(rw["cjk"], rw["digit"], rw["latin"])
    page = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>P10 预设字迹</title>
<style>
:root{{--bg:#f6f5f1;--fg:#1d1d1f;--mut:#6b6b70;--card:#fff;--line:#e3e1da}}
@media (prefers-color-scheme:dark){{:root{{--bg:#18181a;--fg:#ececee;--mut:#9a9aa0;--card:#232326;--line:#38383c}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC",sans-serif;margin:0;padding:24px 16px}}
main{{max-width:1500px;margin:auto}} h1{{font-size:22px}} h2{{font-size:18px;margin:0 0 4px}} small{{color:var(--mut);font-weight:400}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:14px 0}}
.m{{color:var(--mut);margin:0 0 8px}} .imgs{{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:10px}}
.imgs img{{width:100%;border:1px solid var(--line)}} figure{{margin:0}} figcaption{{color:var(--mut);font-size:12px;text-align:center}}
</style></head><body><main>
<h1>P10：{len(NAMES)} 套预设字迹</h1>
<p>同一份作业用每套预设各写一遍：左边是概率论（中文和公式），右边是 Calculus（英文和公式）。每套由 3 位 CASIA 书写者混合而成，
不对应任何一个真人。CASIA 仅限研究用途，这一页只在本机看。</p>
<ul>{summary}</ul>
{''.join(sec)}
</main></body></html>"""
    open(f"{R}/gallery.html", "w", encoding="utf-8").write(page)
    print(f"{R}/gallery.html")


if __name__ == "__main__":
    main()
