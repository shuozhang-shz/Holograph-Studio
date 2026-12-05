"""Generate crisp Holograph Studio desktop icons (PNG, ICO, ICNS) into src-tauri/icons/.

Uses Pillow (already installed in backend/.venv). Produces an Apple-native rounded squircle
with a refined ink-nib & handwritten stroke wave motif.
"""
import io
import os
import struct
from PIL import Image, ImageDraw


def render_icon(size: int) -> Image.Image:
    # Render at 4x supersampling for crisp anti-aliased edges
    ss = 4
    s = size * ss
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(s * 0.06)
    radius = int(s * 0.22)

    # Rich deep studio indigo-slate gradient backdrop (simulated via vertical bands inside mask)
    mask = Image.new("L", (s, s), 0)
    mdraw = ImageDraw.Draw(mask)
    mdraw.rounded_rectangle([pad, pad, s - pad, s - pad], radius=radius, fill=255)

    grad = Image.new("RGBA", (s, s), (0, 0, 0, 255))
    gdraw = ImageDraw.Draw(grad)
    top = (28, 44, 92)
    bot = (14, 21, 46)
    for y in range(s):
        t = y / max(s - 1, 1)
        r = int(top[0] + (bot[0] - top[0]) * t)
        g = int(top[1] + (bot[1] - top[1]) * t)
        b = int(top[2] + (bot[2] - top[2]) * t)
        gdraw.line([(0, y), (s, y)], fill=(r, g, b, 255))

    img.paste(grad, (0, 0), mask)
    draw = ImageDraw.Draw(img)

    # Subtle cream paper sheet inside the icon
    p_left = int(s * 0.21)
    p_top = int(s * 0.17)
    p_right = int(s * 0.79)
    p_bot = int(s * 0.83)
    p_rad = int(s * 0.06)
    draw.rounded_rectangle([p_left, p_top, p_right, p_bot], radius=p_rad, fill=(250, 248, 242, 255))

    # Subtle ruled paper lines
    line_col = (198, 214, 236, 200)
    lw = max(1, int(s * 0.012))
    for frac in (0.33, 0.45, 0.57, 0.69):
        y = int(s * frac)
        draw.line([(int(s * 0.27), y), (int(s * 0.73), y)], fill=line_col, width=lw)

    # Expressive handwritten ink stroke wave across the paper (deep sapphire ink)
    ink = (22, 68, 168, 255)
    sw = max(2, int(s * 0.042))
    pts = [
        (0.28, 0.55), (0.35, 0.41), (0.42, 0.56),
        (0.50, 0.37), (0.58, 0.54), (0.67, 0.43), (0.72, 0.49),
    ]
    xy = [(int(px * s), int(py * s)) for px, py in pts]
    draw.line(xy, fill=ink, width=sw, joint="curve")
    for x, y in (xy[0], xy[-1]):
        r = sw // 2
        draw.ellipse([x - r, y - r, x + r, y + r], fill=ink)

    # Accent fountain nib diamond in lower-right corner
    nib_col = (41, 151, 255, 255)
    nib = [
        (int(s * 0.76), int(s * 0.58)),
        (int(s * 0.84), int(s * 0.70)),
        (int(s * 0.72), int(s * 0.80)),
        (int(s * 0.66), int(s * 0.68)),
    ]
    draw.polygon(nib, fill=nib_col)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def write_icns(out_path: str, png_map: dict[bytes, bytes]) -> None:
    chunks = bytearray()
    for ostype, data in png_map.items():
        chunks.extend(ostype)
        chunks.extend(struct.pack(">I", len(data) + 8))
        chunks.extend(data)
    total_len = len(chunks) + 8
    with open(out_path, "wb") as f:
        f.write(b"icns")
        f.write(struct.pack(">I", total_len))
        f.write(chunks)


def main() -> None:
    repo = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    icons_dir = os.path.join(repo, "src-tauri", "icons")
    os.makedirs(icons_dir, exist_ok=True)

    img_32 = render_icon(32)
    img_128 = render_icon(128)
    img_256 = render_icon(256)
    img_512 = render_icon(512)

    img_32.save(os.path.join(icons_dir, "32x32.png"))
    img_128.save(os.path.join(icons_dir, "128x128.png"))
    img_256.save(os.path.join(icons_dir, "128x128@2x.png"))
    img_512.save(os.path.join(icons_dir, "icon.png"))

    # Windows multi-resolution .ico
    img_256.save(
        os.path.join(icons_dir, "icon.ico"),
        format="ICO",
        sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )

    # macOS .icns with embedded PNG chunks (ic07=128, ic08=256, ic09=512)
    png_chunks: dict[bytes, bytes] = {}
    for code, im in ((b"ic07", img_128), (b"ic08", img_256), (b"ic09", img_512)):
        buf = io.BytesIO()
        im.save(buf, format="PNG")
        png_chunks[code] = buf.getvalue()
    write_icns(os.path.join(icons_dir, "icon.icns"), png_chunks)
    print(f"Generated icons in {icons_dir}")


if __name__ == "__main__":
    main()
