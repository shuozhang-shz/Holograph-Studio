"""P9: one local HTML page with every test document on its template, pen and scene: the iPad page,
the vector PDF (linked), the phone photo and the scanning-app page; then the template library
and every photo option. Contains the person's handwriting: keep it on this machine.

  python -m p9.gallery        # runs/p9/gallery.html (PDFs linked from runs/p9/pages)
"""
import glob
import html
import os
import re

from p3.showcase import b64
from p6.gallery import COURSE


def thumb(f, w=900):
    from PIL import Image
    import io
    import base64
    im = Image.open(f).convert("RGB")
    im.thumbnail((w, int(w * 1.6)))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def main():
    root = "runs/p9"
    sets = {}
    if os.path.exists(f"{root}/settings.tsv"):
        for ln in open(f"{root}/settings.tsv", encoding="utf-8"):
            d, paper, pen, ink, scene = ln.rstrip("\n").split("\t")
            sets[d] = (paper, pen, ink, scene.replace("--", "").strip())
    times = {}
    if os.path.exists(f"{root}_run.log"):
        times = dict(re.findall(r"^TIME (\S+) ([\d.]+) s", open(f"{root}_run.log").read(), re.M))
    rows = []
    for d in sorted(sets):
        stem = d[4:] if d.startswith("fig_") else d
        name = COURSE.get(stem.split("_")[0], stem) + ("（带图）" if d.startswith("fig_") else "")
        paper, pen, ink, scene = sets[d]
        imgs = "".join(f'<figure><img loading="lazy" src="{thumb(f)}"><figcaption>{html.escape(os.path.basename(f))}</figcaption></figure>'
                       for f in sorted(glob.glob(f"{root}/pages/{d}_1_*")))
        pdf = f"pages/{d}.pdf"
        kb = os.path.getsize(f"{root}/{pdf}") // 1024 if os.path.exists(f"{root}/{pdf}") else 0
        rows.append(f'<section><h2>{html.escape(name)} <small>{html.escape(d)} · {times.get(d, "?")} s</small></h2>'
                    f'<p class="set">纸：<b>{paper}</b>　笔：<b>{pen}</b>　墨：<b>{ink}</b>　照片：{html.escape(scene)}'
                    f'　<a href="{pdf}">矢量 PDF（{kb} KB）</a></p><div class="imgs">{imgs}</div></section>')
    extra = ""
    for title, f in [("纸张模板库（26 种，深色底只用于 iPad 和 PDF）", f"{root}/papers/_sheet.png"), ("照片选项：纸、变形、背景、光照、笔、扫描", f"{root}/photo_demo/_sheet.png")]:
        if os.path.exists(f):
            extra += f'<section><h2>{title}</h2><img class="wide" src="{thumb(f, 2400)}"></section>'
    for t, pat in [("表头填进表格栏", f"{root}/try/hdr_*_1_ipad.png"), ("插图原样贴到纸上", f"{root}/try/pic_*_[ip]*.*")]:
        fs = sorted(glob.glob(pat))
        if fs:
            extra += (f'<section><h2>{t}</h2><div class="imgs">' +
                      "".join(f'<figure><img src="{thumb(f)}"><figcaption>{html.escape(os.path.basename(f))}</figcaption></figure>' for f in fs)
                      + "</div></section>")
    page = f"""<!doctype html><html lang="zh"><head><meta charset="utf-8"><title>P9 纸张和照片</title>
<style>
:root{{--bg:#f6f5f1;--fg:#1d1d1f;--mut:#6b6b70;--card:#fff;--line:#e3e1da}}
@media (prefers-color-scheme:dark){{:root{{--bg:#18181a;--fg:#ececee;--mut:#9a9aa0;--card:#232326;--line:#38383c}}}}
body{{background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC",sans-serif;margin:0;padding:24px 16px}}
main{{max-width:1600px;margin:auto}} h1{{font-size:22px}} h2{{font-size:17px;margin:0 0 6px}} small{{color:var(--mut);font-weight:400}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px;margin:14px 0}}
.set{{color:var(--mut);margin:0 0 8px}} .set b{{color:var(--fg)}}
.imgs{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px}}
.imgs img,.wide{{width:100%;border:1px solid var(--line)}} figure{{margin:0}} figcaption{{color:var(--mut);font-size:12px;text-align:center}}
a{{color:#3366cc}}
</style></head><body><main>
<h1>P9：纸张、笔和照片</h1>
<p>每份作业换一种纸、笔、墨水和拍照场景。每行依次是 iPad 导出页、手机照片、扫描 App 页；矢量 PDF 点链接打开，可以放大看笔迹。只放第 1 页。仅本机查看，不要发布。</p>
{''.join(rows)}
{extra}
</main></body></html>"""
    open(f"{root}/gallery.html", "w", encoding="utf-8").write(page)
    print(f"{root}/gallery.html", len(rows), "documents")


if __name__ == "__main__":
    main()
