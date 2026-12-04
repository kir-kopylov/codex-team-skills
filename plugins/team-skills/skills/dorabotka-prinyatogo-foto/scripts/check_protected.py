"""Сравнить декодированные пиксели двух совмещённых PNG вне белой области маски."""

import argparse
import json
from pathlib import Path
import sys

try:
    from PIL import Image, ImageChops
except ImportError:
    print("Для попиксельной проверки нужен Pillow.", file=sys.stderr)
    sys.exit(2)


def read_png(path):
    with path.open("rb") as stream, Image.open(stream, formats=["PNG"]) as image:
        if image.n_frames != 1:
            raise ValueError("Нужен однокадровый PNG.")
        # Pillow декодирует даже 16-битный RGB в 8 бит. Проверяем IHDR до сравнения.
        stream.seek(24)
        if stream.read(1) not in (b"\x01", b"\x02", b"\x04", b"\x08"):
            raise ValueError("Поддерживаются PNG с глубиной до 8 бит на канал.")
        stream.seek(33)
        while True:
            header = stream.read(8)
            if len(header) != 8:
                raise ValueError("Повреждён заголовок PNG.")
            kind = header[4:]
            if kind == b"IDAT":
                break
            if kind in (b"cICP", b"mDCV", b"cLLI"):
                raise ValueError("Приведите HDR и специальные цветовые пространства к общему SDR.")
            stream.seek(int.from_bytes(header[:4], "big") + 4, 1)
        image.load()
        if image.getexif().get(274, 1) != 1:
            raise ValueError("Примените ориентацию до сверки, в том числе к маске.")
        profile = tuple(image.info.get(key) for key in ("icc_profile", "srgb", "gamma", "chromaticity"))
        return image.convert("RGBA"), profile


def measure(base_path, candidate_path, mask_path):
    base, base_profile = read_png(base_path)
    candidate, candidate_profile = read_png(candidate_path)
    mask, _ = read_png(mask_path)
    if base.size != candidate.size or base.size != mask.size:
        raise ValueError("Размеры принятого кадра, кандидата и маски различаются.")
    if base_profile != candidate_profile:
        raise ValueError("Приведите обе версии к одному цветовому профилю до проверки.")
    colors = mask.getcolors(maxcolors=2)
    black = (0, 0, 0, 255)
    white = (255, 255, 255, 255)
    if colors is None or any(color not in (black, white) for _, color in colors):
        raise ValueError("Маска должна содержать только непрозрачные чёрные и белые пиксели.")
    protected = sum(count for count, color in colors if color == black)
    if not protected:
        raise ValueError("В маске нет защищённых пикселей.")

    red, green, blue, alpha = ImageChops.difference(base, candidate).split()
    greatest_delta = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
    protected_mask = ImageChops.invert(mask.getchannel("R"))
    equal = greatest_delta.histogram(mask=protected_mask)[0]
    return {"changed": protected - equal, "protected": protected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("accepted", "candidate", "edit_mask"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    try:
        result = measure(args.accepted, args.candidate, args.edit_mask)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError) as exc:
        print(f"Проверка невозможна: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result))
    return int(result["changed"] != 0)


if __name__ == "__main__":
    sys.exit(main())
