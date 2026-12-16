#!/usr/bin/env python3
"""Generate Android launcher icons for Dust3D from application/dust3d.icns.

Run from anywhere:
    python3 application/android/tools/generate_icons.py

Outputs:
    res/mipmap-<density>/ic_launcher.png            legacy square icon (48..192 px)
    res/mipmap-<density>/ic_launcher_round.png      legacy round icon
    res/mipmap-<density>/ic_launcher_foreground.png adaptive icon foreground (108..432 px)
    res/mipmap-<density>/ic_launcher_monochrome.png themed (Android 13+) monochrome layer
    res/drawable-<density>/splash_logo.png       160dp logo used by the in-app splash screen
"""

import os
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ANDROID_DIR = os.path.normpath(os.path.join(HERE, ".."))
REPO_ROOT = os.path.normpath(os.path.join(ANDROID_DIR, "..", ".."))

SOURCE_ICON = os.path.join(REPO_ROOT, "application", "dust3d.icns")
RES_DIR = os.path.join(ANDROID_DIR, "res")

BACKGROUND = (0xF4, 0xF4, 0xF5, 0xFF)
SUPERSAMPLE = 4

# density bucket -> scale factor
DENSITIES = {
    "mdpi": 1.0,
    "hdpi": 1.5,
    "xhdpi": 2.0,
    "xxhdpi": 3.0,
    "xxxhdpi": 4.0,
}


def load_logo():
    """Load the 512x512 Dust3D logo and crop it to its visible circle."""
    logo = Image.open(SOURCE_ICON).convert("RGBA")
    bbox = logo.getbbox()
    if bbox:
        logo = logo.crop(bbox)
    # make it square again so circle keeps its aspect ratio
    side = max(logo.size)
    square = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    square.paste(logo, ((side - logo.size[0]) // 2, (side - logo.size[1]) // 2))
    return square


def render_legacy(logo, size, round_icon=False):
    """Square (rounded corners) or circular launcher icon with the logo on a light plate."""
    ss = size * SUPERSAMPLE
    plate = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    mask = Image.new("L", (ss, ss), 0)
    draw = ImageDraw.Draw(mask)
    if round_icon:
        draw.ellipse((0, 0, ss - 1, ss - 1), fill=255)
    else:
        radius = int(round(ss * 0.22))
        draw.rounded_rectangle((0, 0, ss - 1, ss - 1), radius=radius, fill=255)
    fill = Image.new("RGBA", (ss, ss), BACKGROUND)
    plate.paste(fill, (0, 0), mask)

    logo_side = int(round(ss * 0.80))
    scaled = logo.resize((logo_side, logo_side), Image.LANCZOS)
    offset = (ss - logo_side) // 2
    plate.paste(scaled, (offset, offset), scaled)

    return plate.resize((size, size), Image.LANCZOS)


def render_adaptive_foreground(logo, size, scale=0.60):
    """Transparent 108dp foreground layer; logo stays inside the adaptive safe zone."""
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    logo_side = int(round(size * scale))
    scaled = logo.resize((logo_side, logo_side), Image.LANCZOS)
    offset = (size - logo_side) // 2
    canvas.paste(scaled, (offset, offset), scaled)
    return canvas


def render_monochrome(logo, size, scale=0.62):
    """White-only silhouette of the light artwork, used for Android 13+ themed icons."""
    logo_side = int(round(size * scale))
    scaled = logo.resize((logo_side, logo_side), Image.LANCZOS)
    pixels = scaled.load()
    mono = Image.new("RGBA", (logo_side, logo_side), (255, 255, 255, 0))
    out = mono.load()
    for y in range(logo_side):
        for x in range(logo_side):
            r, g, b, a = pixels[x, y]
            if a == 0:
                continue
            lum = 0.299 * r + 0.587 * g + 0.114 * b
            # smooth mask so anti-aliased edges stay smooth
            mask = max(0.0, min(1.0, (lum - 40.0) / 160.0))
            alpha = int(round(a * mask))
            if alpha > 0:
                out[x, y] = (255, 255, 255, alpha)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    offset = (size - logo_side) // 2
    canvas.paste(mono, (offset, offset), mono)
    return canvas


def main():
    logo = load_logo()
    for density, factor in DENSITIES.items():
        folder = os.path.join(RES_DIR, "mipmap-" + density)
        os.makedirs(folder, exist_ok=True)

        legacy_size = int(round(48 * factor))
        render_legacy(logo, legacy_size, round_icon=False).save(
            os.path.join(folder, "ic_launcher.png"), optimize=True
        )
        render_legacy(logo, legacy_size, round_icon=True).save(
            os.path.join(folder, "ic_launcher_round.png"), optimize=True
        )

        adaptive_size = int(round(108 * factor))
        render_adaptive_foreground(logo, adaptive_size).save(
            os.path.join(folder, "ic_launcher_foreground.png"), optimize=True
        )
        render_monochrome(logo, adaptive_size).save(
            os.path.join(folder, "ic_launcher_monochrome.png"), optimize=True
        )

        splash_folder = os.path.join(RES_DIR, "drawable-" + density)
        os.makedirs(splash_folder, exist_ok=True)
        splash_size = int(round(160 * factor))
        splash = Image.new("RGBA", (splash_size, splash_size), (0, 0, 0, 0))
        logo_side = int(round(splash_size * 0.96))
        scaled = logo.resize((logo_side, logo_side), Image.LANCZOS)
        offset = (splash_size - logo_side) // 2
        splash.paste(scaled, (offset, offset), scaled)
        splash.save(os.path.join(splash_folder, "splash_logo.png"), optimize=True)
        print("generated %-8s legacy=%dpx adaptive=%dpx splash=%dpx" % (density, legacy_size, adaptive_size, splash_size))


if __name__ == "__main__":
    main()
