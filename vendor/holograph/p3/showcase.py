"""P5e: one local HTML page to look at a person's generated pages (contains their handwriting:
keep it on this machine / the lab server, do not publish).

  python -m p3.showcase --name me_auto       # -> runs/p5/<name>/showcase.html

Shows: two of the person's real PDF pages as exported (for comparison), every generated
document in the three looks, the automatic sample kit, and the calibration table.
"""
import argparse
import base64
import glob
import html
import io
import json
import os

from PIL import Image


def b64(path_or_im, width=1100, q=82):
    im = Image.open(path_or_im) if isinstance(path_or_im, str) else path_or_im
    im = im.convert("RGB")
    if im.width > width:
        im = im.resize((width, int(im.height * width / im.width)), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=q)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def real_pages(pdfs, n=2):
    import fitz
    files = sorted(glob.glob(os.path.join(pdfs, "*.pdf")))
    out = []
    for f in files[3:3 + n]:
        pg = fitz.open(f)[0]
        pix = pg.get_pixmap(dpi=110)
        out.append((os.path.basename(f), Image.frombytes("RGB", (pix.width, pix.height), pix.samples)))
    return out


CSS = """
:root{--bg:#f6f5f1;--fg:#1d1d1f;--mut:#6b6b70;--card:#fff;--line:#e3e1da}
@media (prefers-color-scheme:dark){:root{--bg:#18181a;--fg:#ececee;--mut:#9a9aa0;--card:#232326;--line:#38383c}}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.6 -apple-system,"PingFang SC","Noto Sans SC",sans-serif}
main{max-width:1200px;margin:0 auto;padding:24px 16px 80px}
h1{font-size:24px;margin:8px 0 4px}h2{font-size:18px;margin:36px 0 8px}h3{font-size:16px;margin:24px 0 8px}
h2.lang{font-size:22px;border-bottom:1px solid var(--line);padding-bottom:6px;margin-top:48px}
p.m{color:var(--mut);margin:4px 0 16px}
.row{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:14px}
figure{margin:0;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px}
figure img{width:100%;display:block;border-radius:4px;cursor:zoom-in}
figcaption{font-size:13px;color:var(--mut);padding:6px 2px 0}
table{border-collapse:collapse;font-size:13px;background:var(--card)}
td,th{border:1px solid var(--line);padding:4px 8px;text-align:right}th{text-align:left}
.big{position:fixed;inset:0;background:rgba(0,0,0,.85);display:none;overflow:auto;z-index:9}
.big img{display:block;margin:0 auto;max-width:none;width:min(1600px,100%)}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--pdfs", default=None)
    a = ap.parse_args()
    root = f"runs/p5/{a.name}"
    parts = [f"<h1>{html.escape(a.name)} 的笔迹：自动生成的页面 · Generated pages in {html.escape(a.name)}'s hand</h1>",
             "<p class=m>只用 iPad 导出的作业 PDF 自动建档、自动标定，没有手工调参。点图片看大图。本页含个人笔迹，只在本机查看。<br>"
             "Built and calibrated automatically from iPad homework PDFs only, no hand tuning. Click a page to enlarge. "
             "Contains personal handwriting: view locally only.</p>"]
    pdfs = a.pdfs
    if pdfs is None:
        kp = f"data/p3/{a.name}/source.txt"
        pdfs = open(kp).read().strip() if os.path.exists(kp) else None
    if pdfs and os.path.isdir(pdfs):
        parts.append("<h2>对照：真实的 iPad 作业（原 PDF）· Real iPad homework (original PDF)</h2><div class=row>")
        for f, im in real_pages(pdfs):
            parts.append(f"<figure><img src='{b64(im)}'><figcaption>{html.escape(f)}</figcaption></figure>")
        parts.append("</div>")
    docs = sorted({os.path.basename(p).rsplit("_", 2)[0] for p in glob.glob(f"{root}/pages/*_ipad.png")})
    names = {"ipad": "iPad 导出 · iPad export", "scan": "扫描 · scan", "photo": "手机拍照 · phone photo"}
    titles = {}
    for md in glob.glob("p3/samples/*.md"):
        first = next((l for l in open(md) if l.strip()), "")
        titles[os.path.basename(md)[:-3]] = first.lstrip("# ").strip()
    for lang, head, pick in (("zh", "中文 · Chinese", lambda d: not d.startswith("en_")),
                             ("en", "英文 · English", lambda d: d.startswith("en_"))):
        group = [d for d in docs if pick(d)]
        if not group:
            continue
        parts.append(f"<h2 class=lang>{head}</h2>")
        for d in group:
            parts.append(f"<h3>{html.escape(titles.get(d, d))}</h3><div class=row>")
            for pg in sorted(glob.glob(f"{root}/pages/{d}_*_ipad.png")):
                stem = pg[:-len("_ipad.png")]
                n = stem.rsplit("_", 1)[1]
                for look, ext in (("ipad", "png"), ("scan", "jpg"), ("photo", "jpg")):
                    f = f"{stem}_{look}.{ext}"
                    if os.path.exists(f):
                        parts.append(f"<figure><img src='{b64(f)}'><figcaption>{names[look]} · 第 {n} 页 · page {n}</figcaption></figure>")
            parts.append("</div>")
    if os.path.exists(f"{root}/kit.png"):
        parts.append("<h2>自动挑出的样本包 · Samples picked automatically</h2><p class=m>SDT 风格参考 15 个汉字、本人数字、字母、运算符，都从作业里自动收的。"
                     "<br>15 Chinese style references for the model, and the person's own digits, letters and operators, all harvested from the homework.</p>"
                     f"<figure><img src='{b64(f'{root}/kit.png', 1100)}'></figure>")
    cp = f"{root}/calib.json"
    if os.path.exists(cp):
        hist = json.load(open(cp))
        best = json.load(open(f"data/p3/{a.name}/calib.json"))["round"]
        parts.append(f"<h2>不规整程度自动标定 · Irregularity calibration</h2><p class=m>目标值从真迹量出；第 0 轮是通用初值，采用第 {best} 轮。"
                     f"<br>Targets measured on the real pages; round 0 is a generic start; round {best} is used.</p><table><tr><th>指标 · measure</th><th>真迹 · real</th>"
                     + "".join(f"<th>第 {h['round']} 轮</th>" for h in hist) + "</tr>")
        for k in hist[0]["errors"]:
            parts.append(f"<tr><th>{k}</th><td>{hist[0]['errors'][k]['target']}</td>"
                         + "".join(f"<td>{h['errors'][k]['generated']}</td>" for h in hist) + "</tr>")
        parts.append("</table>")
    page = (f"<!doctype html><html lang=zh><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>笔迹生成样张 · Handwriting samples</title><style>{CSS}</style><main>{''.join(parts)}</main>"
            "<div class=big onclick=\"this.style.display='none'\"><img></div>"
            "<script>document.querySelectorAll('figure img').forEach(i=>i.onclick=()=>{const b=document.querySelector('.big');"
            "b.querySelector('img').src=i.src.replace('','');b.style.display='block'})</script></html>")
    out = f"{root}/showcase.html"
    open(out, "w").write(page)
    print("wrote", out)


if __name__ == "__main__":
    main()
