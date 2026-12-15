"""Читает схему Windows и проверяет две половины готовой панорамы без ресайза."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def windows_screens():
    if sys.platform != "win32":
        raise ValueError("Для автоматического измерения нужен целевой сеанс Windows")
    import ctypes as ct
    from ctypes import wintypes as w

    class Info(ct.Structure):
        _fields_ = [("size", w.DWORD), ("monitor", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]

    user = ct.WinDLL("user32", use_last_error=True)
    scale = ct.WinDLL("shcore").GetScaleFactorForMonitor
    scale.argtypes = [w.HANDLE, ct.POINTER(ct.c_int)]
    scale.restype = ct.c_long
    user.GetMonitorInfoW.argtypes = [w.HANDLE, ct.POINTER(Info)]
    callback = ct.WINFUNCTYPE(w.BOOL, w.HANDLE, w.HDC, ct.POINTER(w.RECT), w.LPARAM)
    aware = user.SetThreadDpiAwarenessContext
    aware.argtypes = [ct.c_void_p]
    aware.restype = ct.c_void_p
    screens = []

    @callback
    def collect(handle, hdc, rect, param):
        info, percent = Info(), ct.c_int()
        info.size = ct.sizeof(info)
        if not user.GetMonitorInfoW(handle, ct.byref(info)) or scale(handle, ct.byref(percent)) != 0:
            return False
        m, area = info.monitor, info.work
        screens.append(dict(x=m.left, y=m.top, width=m.right - m.left, height=m.bottom - m.top,
                            scale=percent.value, work=[area.left, area.top, area.right, area.bottom]))
        return True

    previous = aware(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
    if not previous:
        raise ValueError("Windows не подтвердила масштаб координат")
    try:
        if not user.EnumDisplayMonitors(None, None, collect, 0):
            raise ValueError("Windows не вернула полную схему экранов")
    finally:
        aware(previous)
    return screens


def layout(screens):
    if len(screens) != 2:
        raise ValueError("Нужны ровно два экрана")
    left, right = sorted(screens, key=lambda screen: screen["x"])
    width, height = left["width"], left["height"]
    if (width <= 0 or height <= 0 or left["scale"] <= 0
            or left["x"] + width != right["x"]
            or any(left[k] != right[k] for k in ("y", "width", "height", "scale"))):
        raise ValueError("Нужны соседние экраны с одинаковыми размерами, высотой установки и масштабом")
    return {"left": left, "right": right, "size": [2 * width, height], "seam": width}


def pixels(path, size):
    from PIL import Image

    with Image.open(path) as image:
        if (image.size != size or getattr(image, "n_frames", 1) != 1
                or image.getexif().get(274, 1) != 1 or image.mode not in ("RGB", "RGBA")):
            raise ValueError(f"{path.name} — нужен один неподвижный кадр RGB размером {size} без поворота")
        rgba = image.convert("RGBA")
        if rgba.getextrema()[3] != (255, 255):
            raise ValueError("Для рабочего стола нужен непрозрачный кадр")
        return image.convert("RGB")


def check_pair(source, folder, width, height, *, write=False):
    if width <= 0 or height <= 0:
        raise ValueError("Размеры экрана должны быть положительными")
    full = pixels(source, (2 * width, height))
    if write:
        folder.mkdir(exist_ok=False)
    for offset, name in ((0, "left.png"), (width, "right.png")):
        part = full.crop((offset, 0, offset + width, height))
        path = folder / name
        if write:
            with path.open("xb") as file:
                part.save(file, format="PNG", icc_profile=full.info.get("icc_profile"))
        # Обе непересекающиеся области в точности покрывают исходник.
        if pixels(path, (width, height)).tobytes() != part.tobytes():
            raise ValueError(f"Пиксели {name} не совпадают с панорамой")
    return {"size": list(full.size), "seam": width, "matching_pixels": 2 * width * height}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("layout")
    for action in ("split", "verify"):
        command = sub.add_parser(action)
        command.add_argument("source", type=Path)
        command.add_argument("folder", type=Path)
        command.add_argument("--screen", nargs=2, type=int, metavar=("WIDTH", "HEIGHT"))
    args = parser.parse_args()
    try:
        if args.action == "layout":
            result = layout(windows_screens())
        else:
            if not args.source.is_absolute() or not args.folder.is_absolute():
                parser.error("Нужны абсолютные пути в рабочей папке")
            if args.screen:
                width, height = args.screen
            else:
                display = layout(windows_screens())
                width, height = display["seam"], display["size"][1]
            result = check_pair(args.source, args.folder, width, height, write=args.action == "split")
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ImportError, AttributeError, ValueError) as error:
        parser.exit(1, f"Панорама не подтверждена — {error}\n")


if __name__ == "__main__":
    main()
