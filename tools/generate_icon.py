from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter


ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
PNG_PATH = ASSETS / "app_icon.png"
ICO_PATH = ASSETS / "app_icon.ico"
MARK = (17, 24, 39, 255)
FACE = (255, 255, 255, 255)


def draw_icon(size=1024):
    scale = size / 1024

    def xy(values):
        return tuple(int(v * scale) for v in values)

    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    shadow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shadow_draw = ImageDraw.Draw(shadow)
    shadow_draw.rounded_rectangle(xy((118, 142, 918, 942)), radius=int(228 * scale), fill=(15, 23, 42, 82))
    shadow = shadow.filter(ImageFilter.GaussianBlur(int(22 * scale)))
    img.alpha_composite(shadow)

    draw.rounded_rectangle(xy((94, 94, 930, 930)), radius=int(235 * scale), fill=(37, 99, 235, 255))
    draw.rounded_rectangle(xy((142, 142, 882, 882)), radius=int(200 * scale), fill=(59, 130, 246, 255))

    ring_box = xy((246, 246, 778, 778))
    stroke = int(72 * scale)
    draw.arc(ring_box, start=34, end=328, fill=MARK, width=stroke)

    arrow_tip = [xy((800, 313)), xy((807, 501)), xy((648, 410))]
    draw.polygon(arrow_tip, fill=MARK)

    bell = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    bell_draw = ImageDraw.Draw(bell)
    bell_draw.rounded_rectangle(xy((338, 432, 686, 680)), radius=int(110 * scale), fill=FACE)
    bell_draw.pieslice(xy((338, 292, 686, 632)), start=180, end=360, fill=FACE)
    bell_draw.rectangle(xy((338, 468, 686, 654)), fill=FACE)
    bell_draw.rounded_rectangle(xy((288, 636, 736, 728)), radius=int(46 * scale), fill=FACE)
    bell_draw.ellipse(xy((460, 704, 564, 808)), fill=FACE)
    bell_draw.rounded_rectangle(xy((472, 242, 552, 332)), radius=int(38 * scale), fill=FACE)
    img.alpha_composite(bell)

    draw.line(xy((512, 468, 512, 570)), fill=MARK, width=int(36 * scale))
    draw.line(xy((512, 570, 592, 618)), fill=MARK, width=int(36 * scale))
    draw.ellipse(xy((476, 534, 548, 606)), fill=MARK)

    shine = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    shine_draw = ImageDraw.Draw(shine)
    shine_draw.ellipse(xy((184, 138, 548, 374)), fill=(255, 255, 255, 42))
    shine = shine.filter(ImageFilter.GaussianBlur(int(12 * scale)))
    img.alpha_composite(shine)

    return img


def main():
    ASSETS.mkdir(exist_ok=True)
    icon = draw_icon()
    icon.save(PNG_PATH)
    icon.save(
        ICO_PATH,
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(PNG_PATH)
    print(ICO_PATH)


if __name__ == "__main__":
    main()
