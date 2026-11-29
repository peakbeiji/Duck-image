from io import BytesIO
from pathlib import Path
import struct

from PIL import Image, ImageDraw


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "static" / "assets"
ICON_PNG = ASSETS / "app_icon_256.png"
LOGO_PNG = ASSETS / "app_logo_mark.png"
ICON_ICO = ASSETS / "app_icon.ico"
SIZES = [16, 24, 32, 40, 48, 64, 128, 256]


def build_small_icon(size, logo):
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)

    inset = max(1, round(size * 0.08))
    radius = max(3, round(size * 0.24))
    brand_fill = (33, 208, 151, 255)
    brand_stroke = (24, 164, 125, 255)

    draw.rounded_rectangle(
        [inset, inset, size - inset - 1, size - inset - 1],
        radius=radius,
        fill=brand_fill,
        outline=brand_stroke,
        width=1,
    )

    logo_size = max(10, round(size * 0.62))
    resized = logo.resize((logo_size, logo_size), Image.LANCZOS)
    alpha = resized.getchannel("A")
    white_logo = Image.new("RGBA", resized.size, (255, 255, 255, 255))
    white_logo.putalpha(alpha)
    offset_x = (size - logo_size) // 2
    offset_y = (size - logo_size) // 2
    canvas.alpha_composite(white_logo, (offset_x, offset_y))
    return canvas


def build_large_icon(size, source):
    return source.resize((size, size), Image.LANCZOS)


def png_bytes(image):
    buf = BytesIO()
    image.save(buf, format="PNG")
    return buf.getvalue()


def write_ico(images, output_path):
    encoded = [png_bytes(image) for image in images]
    header = struct.pack("<HHH", 0, 1, len(encoded))
    directory = []
    offset = 6 + 16 * len(encoded)

    for image, payload in zip(images, encoded):
        width = 0 if image.width >= 256 else image.width
        height = 0 if image.height >= 256 else image.height
        directory.append(
            struct.pack(
                "<BBBBHHII",
                width,
                height,
                0,
                0,
                1,
                32,
                len(payload),
                offset,
            )
        )
        offset += len(payload)

    output_path.write_bytes(header + b"".join(directory) + b"".join(encoded))


def main():
    base_icon = Image.open(ICON_PNG).convert("RGBA")
    logo = Image.open(LOGO_PNG).convert("RGBA")
    images = []

    for size in SIZES:
        if size <= 40:
            images.append(build_small_icon(size, logo))
        else:
            images.append(build_large_icon(size, base_icon))

    write_ico(images, ICON_ICO)
    print(ICON_ICO)


if __name__ == "__main__":
    main()
