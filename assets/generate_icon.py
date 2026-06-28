"""Generate a simple app icon for Kimi Code Usage."""

from __future__ import annotations

import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


SIZE = 1024
OUTPUT_DIR = Path(__file__).parent
PNG_PATH = OUTPUT_DIR / "icon.png"
ICONSET_DIR = OUTPUT_DIR / "icon.iconset"
ICNS_PATH = OUTPUT_DIR / "icon.icns"


def draw_rounded_rect(draw: ImageDraw.ImageDraw, bbox: tuple[int, int, int, int], radius: int, fill: str) -> None:
    x1, y1, x2, y2 = bbox
    draw.rounded_rectangle([x1, y1, x2, y2], radius=radius, fill=fill)


def generate_png() -> Path:
    img = Image.new("RGB", (SIZE, SIZE), color=(18, 18, 22))
    draw = ImageDraw.Draw(img)

    # Background gradient-ish: dark purple circle
    margin = 80
    draw.ellipse([margin, margin, SIZE - margin, SIZE - margin], fill=(45, 35, 80))

    # Inner rounded card
    card_margin = 220
    draw_rounded_rect(
        draw,
        [card_margin, card_margin, SIZE - card_margin, SIZE - card_margin],
        radius=80,
        fill=(30, 30, 38),
    )

    # Draw "K" text
    try:
        font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 420)
    except Exception:
        font = ImageFont.load_default()

    text = "K"
    bbox = draw.textbbox((0, 0), text, font=font)
    text_width = bbox[2] - bbox[0]
    text_height = bbox[3] - bbox[1]
    x = (SIZE - text_width) // 2
    y = (SIZE - text_height) // 2 - 40
    draw.text((x, y), text, font=font, fill=(130, 180, 255))

    # Small progress bar at bottom
    bar_y = SIZE - 280
    bar_height = 32
    bar_margin = 300
    draw_rounded_rect(
        draw,
        [bar_margin, bar_y, SIZE - bar_margin, bar_y + bar_height],
        radius=bar_height // 2,
        fill=(60, 60, 70),
    )
    draw_rounded_rect(
        draw,
        [bar_margin, bar_y, bar_margin + int((SIZE - 2 * bar_margin) * 0.25), bar_y + bar_height],
        radius=bar_height // 2,
        fill=(100, 200, 120),
    )

    img.save(PNG_PATH)
    print(f"Saved {PNG_PATH}")
    return PNG_PATH


def generate_icns() -> Path:
    if ICONSET_DIR.exists():
        for f in ICONSET_DIR.iterdir():
            f.unlink()
    else:
        ICONSET_DIR.mkdir(parents=True)

    sizes = [16, 32, 64, 128, 256, 512, 1024]
    for size in sizes:
        out = ICONSET_DIR / f"icon_{size}x{size}.png"
        subprocess.run(["sips", "-z", str(size), str(size), str(PNG_PATH), "--out", str(out)], check=True)
        if size < 1024:
            out2x = ICONSET_DIR / f"icon_{size}x{size}@2x.png"
            subprocess.run(["sips", "-z", str(size * 2), str(size * 2), str(PNG_PATH), "--out", str(out2x)], check=True)

    subprocess.run(["iconutil", "-c", "icns", str(ICONSET_DIR), "-o", str(ICNS_PATH)], check=True)
    print(f"Saved {ICNS_PATH}")
    return ICNS_PATH


if __name__ == "__main__":
    generate_png()
    generate_icns()
