"""Draws the app icon (a DAP monogram whose A is a play triangle turned up) and writes it
for Windows and Android. Needs Pillow:  python design/icon/make_icon.py
"""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
RES = ROOT / "app/android/app/src/main/res"
S = 2048  # drawing size, scaled down afterwards

AMBER_TOP, AMBER_BOTTOM = (255, 196, 107), (240, 128, 60)
BG_TOP, BG_BOTTOM = (38, 43, 56), (14, 16, 20)


def gradient(size, top, bottom):
    column = Image.new("RGB", (1, 256))
    for y in range(256):
        t = y / 255
        column.putpixel((0, y), tuple(round(a + (b - a) * t) for a, b in zip(top, bottom)))
    return column.resize((size, size), Image.BICUBIC)


def letters(width):
    """Masks of (D and P, A), the word `width` wide (of S) and centred."""
    # One unit = 1/100 of the word's width; letters are 44 units high.
    u = width * S / 100
    h, w, bar = 44, 30, 9.5
    x0, y0 = S / 2 - 50 * u, S / 2 - h / 2 * u

    def box(x, y, x2, y2):
        return [x0 + x * u, y0 + y * u, x0 + x2 * u, y0 + y2 * u]

    dp = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(dp)

    def bowl(x, height):
        """A letter body: straight on the left, round on the right, with a hole."""
        r = height / 2 - 0.1  # Pillow needs a straight bit between the arcs
        d.rounded_rectangle(box(x, 0, x + w, height), min(r, w / 2 - 0.1) * u, 255,
                            corners=(False, True, True, False))
        inner = height - 2 * bar
        d.rounded_rectangle(box(x + bar, bar, x + w - bar, height - bar), min(inner / 2, w / 2 - bar) * 0.98 * u, 0,
                            corners=(False, True, True, False))

    bowl(0, h)  # D
    bowl(70, 28)  # P
    d.rectangle(box(70, 0, 70 + bar, h), fill=255)

    a = Image.new("L", (S, S), 0)
    # Rounded corners: a smaller triangle grown by its outline.
    r = 2.2
    pts = [(50, r * 1.9), (50 + 17.5 - r * 1.2, h - r), (50 - 17.5 + r * 1.2, h - r)]
    pts = [(x0 + x * u, y0 + y * u) for x, y in pts]
    d = ImageDraw.Draw(a)
    d.polygon(pts, fill=255)
    for i, p in enumerate(pts):
        d.line([p, pts[(i + 1) % 3]], fill=255, width=round(2 * r * u))
        d.ellipse([p[0] - r * u, p[1] - r * u, p[0] + r * u, p[1] + r * u], fill=255)
    return dp, a


def paint(img, width):
    dp, a = letters(width)
    img.paste(Image.new("RGB", (S, S), (240, 242, 246)), (0, 0), dp)
    img.paste(gradient(S, AMBER_TOP, AMBER_BOTTOM), (0, 0), a)
    if img.mode == "RGBA":
        img.putalpha(ImageChops.lighter(img.getchannel("A"), ImageChops.lighter(dp, a)))
    return img


def tile(width, margin=0.0):
    """The complete icon: letters on a dark rounded square."""
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    m = round(margin * S)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).rounded_rectangle([m, m, S - m - 1, S - m - 1], S * 0.21, 255)
    img.paste(gradient(S, BG_TOP, BG_BOTTOM), (0, 0), mask)
    return paint(img, width)


def save(img, path, size):
    path.parent.mkdir(parents=True, exist_ok=True)
    img.resize((size, size), Image.LANCZOS).save(path)


def main():
    full = tile(0.80)
    save(full, ROOT / "design/icon/icon.png", 512)

    # Windows: small sizes get the letters as large as they fit.
    small = tile(0.90)
    sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
    frames = [(small if s <= 32 else full).resize((s, s), Image.LANCZOS) for s in sizes]
    frames[-1].save(ROOT / "app/windows/runner/resources/app_icon.ico",
                    sizes=[(s, s) for s in sizes], append_images=frames[:-1])

    # Android: plain icon before 8.0, adaptive layers (108 dp, 66 dp safe zone) after.
    legacy = tile(0.72, margin=0.04)
    layer = paint(Image.new("RGBA", (S, S), (0, 0, 0, 0)), 0.52)
    dp, a = letters(0.52)
    mono = Image.new("RGBA", (S, S), (255, 255, 255, 0))
    mono.putalpha(ImageChops.lighter(dp, a))
    for density, scale in {"mdpi": 1, "hdpi": 1.5, "xhdpi": 2, "xxhdpi": 3, "xxxhdpi": 4}.items():
        folder = RES / f"mipmap-{density}"
        save(legacy, folder / "ic_launcher.png", round(48 * scale))
        save(layer, folder / "ic_launcher_foreground.png", round(108 * scale))
        save(mono, folder / "ic_launcher_monochrome.png", round(108 * scale))


if __name__ == "__main__":
    main()
