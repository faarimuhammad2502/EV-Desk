"""Programmatic EV monogram app icon generator (Obsidian squircle + Platinum EV + Sage-Emerald bar)."""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw


def render_ev_icon(size: int = 256) -> Image.Image:
    """Render crisp chamfered EV Desk monogram icon at square pixel resolution."""
    scale = 4
    hi = size * scale
    img = Image.new("RGBA", (hi, hi), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = int(hi * 0.06)
    radius = int(hi * 0.22)
    draw.rounded_rectangle(
        [pad, pad, hi - pad, hi - pad],
        radius=radius,
        fill=(8, 10, 14, 255),
        outline=(44, 50, 62, 255),
        width=max(2, int(hi * 0.014)),
    )

    # Chamfered geometric "E" and "V" in platinum (#EEF2F6)
    platinum = (238, 242, 246, 255)
    stroke = max(4, int(hi * 0.068))
    top_y = int(hi * 0.27)
    mid_y = int(hi * 0.48)
    bot_y = int(hi * 0.69)

    # Letter E (left)
    ex0 = int(hi * 0.22)
    ex1 = int(hi * 0.45)
    draw.rectangle([ex0, top_y, ex0 + stroke, bot_y], fill=platinum)
    draw.rectangle([ex0, top_y, ex1, top_y + stroke], fill=platinum)
    draw.rectangle([ex0, mid_y - stroke // 2, ex1 - int(hi * 0.03), mid_y + stroke // 2], fill=platinum)
    draw.rectangle([ex0, bot_y - stroke, ex1, bot_y], fill=platinum)

    # Letter V (right)
    vx0 = int(hi * 0.52)
    vx1 = int(hi * 0.78)
    vmx = (vx0 + vx1) // 2
    draw.polygon(
        [
            (vx0, top_y),
            (vx0 + stroke, top_y),
            (vmx + stroke // 2, bot_y),
            (vmx - stroke // 2, bot_y),
        ],
        fill=platinum,
    )
    draw.polygon(
        [
            (vx1 - stroke, top_y),
            (vx1, top_y),
            (vmx + stroke // 2, bot_y),
            (vmx - stroke // 2, bot_y),
        ],
        fill=platinum,
    )

    # Restrained sage-emerald precision bar (#4A9D7C) at lower terminal
    bar_y0 = int(hi * 0.77)
    bar_y1 = bar_y0 + max(3, int(hi * 0.036))
    draw.rounded_rectangle(
        [int(hi * 0.22), bar_y0, int(hi * 0.78), bar_y1],
        radius=max(2, int(hi * 0.018)),
        fill=(74, 157, 124, 255),
    )

    return img.resize((size, size), Image.Resampling.LANCZOS)


def ensure_icons(assets_dir: Path | None = None) -> tuple[Path, Path]:
    """Generate assets/ev-icon.png and assets/ev-icon.ico cleanly if not present."""
    target_dir = Path(assets_dir) if assets_dir else Path(__file__).resolve().parent
    target_dir.mkdir(parents=True, exist_ok=True)
    png_path = target_dir / "ev-icon.png"
    ico_path = target_dir / "ev-icon.ico"

    if png_path.exists() and ico_path.exists():
        return png_path, ico_path

    master = render_ev_icon(256)
    master.save(png_path, format="PNG")
    master.save(ico_path, format="ICO", sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)])
    return png_path, ico_path


if __name__ == "__main__":
    p_png, p_ico = ensure_icons()
    print(f"Generated: {p_png} and {p_ico}")
