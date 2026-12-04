"""Попиксельная проверка частично принятого кадра и заранее заданной маски."""

import json
from pathlib import Path
import subprocess
import sys
from zlib import crc32

from PIL import Image, PngImagePlugin
import pytest

SCRIPT = (
    Path(__file__).resolve().parents[1]
    / "plugins/team-skills/skills/dorabotka-prinyatogo-foto/scripts/check_protected.py"
)


def check(tmp_path, base, candidate, mask, **candidate_options):
    paths = [tmp_path / f"{name}.png" for name in ("base", "candidate", "mask")]
    base.save(paths[0])
    candidate.save(paths[1], **candidate_options)
    mask.save(paths[2])
    before = [path.read_bytes() for path in paths]
    result = subprocess.run([sys.executable, str(SCRIPT), *paths], capture_output=True, text=True)
    assert [path.read_bytes() for path in paths] == before
    return result


@pytest.fixture
def scene():
    base = Image.new("RGBA", (2, 2), (20, 30, 40, 255))
    mask = Image.new("1", base.size)
    mask.putpixel((1, 1), 255)
    return base, mask


@pytest.mark.parametrize(("leak", "changed"), [(None, 0), ("rgb", 1), ("alpha", 1)])
def test_only_changed_protected_pixels_count(tmp_path, scene, leak, changed):
    base, mask = scene
    candidate = base.copy()
    candidate.putpixel((1, 1), (0, 0, 0, 0))
    if leak:
        candidate.putpixel((1, 0), (20, 30, 40, 254) if leak == "alpha" else (23, 32, 40, 255))
    result = check(tmp_path, base, candidate, mask)
    assert result.returncode == int(bool(changed))
    assert json.loads(result.stdout) == {"changed": changed, "protected": 3}


def test_indexed_pixels_and_all_protected_mask(tmp_path):
    base = Image.new("P", (3, 1))
    base.putpalette([22, 33, 44] + [0] * 765)
    result = check(tmp_path, base, base.convert("RGB"), Image.new("RGB", base.size))
    assert result.returncode == 0
    assert json.loads(result.stdout) == {"changed": 0, "protected": 3}


@pytest.mark.parametrize("bad", ["geometry", "empty", "gray", "tinted", "transparent"])
def test_unusable_mask_returned_as_unverified(tmp_path, scene, bad):
    base, mask = scene
    if bad == "geometry":
        mask = Image.new("L", (1, 1))
    else:
        mask = mask.convert("RGBA")
        if bad == "empty":
            mask = Image.new("RGBA", mask.size, "white")
        else:
            colors = {
                "gray": (127, 127, 127, 255),
                "tinted": (0, 0, 1, 255),
                "transparent": (255, 255, 255, 0),
            }
            mask.putpixel((1, 1), colors[bad])
    result = check(tmp_path, base, base, mask)
    assert result.returncode == 2 and not result.stdout


@pytest.mark.parametrize("reason", ["size", "orientation", "gamma", "icc", "depth", "animation"])
def test_wrong_raster_or_interpretation_is_unverified(tmp_path, scene, reason):
    base, mask = scene
    candidate = base.copy()
    options = {}
    if reason == "size":
        candidate = candidate.crop((0, 0, 1, 1))
    elif reason == "orientation":
        exif = Image.Exif()
        exif[274] = 6
        options["exif"] = exif
    elif reason == "gamma":
        info = PngImagePlugin.PngInfo()
        info.add(b"gAMA", (50000).to_bytes(4, "big"))
        options["pnginfo"] = info
    elif reason == "icc":
        options["icc_profile"] = b"profile-for-test"
    elif reason == "depth":
        candidate = Image.new("I;16", base.size)
    else:
        options = {"save_all": True, "append_images": [Image.new("RGBA", base.size, "red")]}
    result = check(tmp_path, base, candidate, mask, **options)
    assert result.returncode == 2 and not result.stdout


def test_hdr_chunk_not_decoded_by_pillow_is_rejected(tmp_path, scene):
    base, mask = scene
    paths = [tmp_path / f"{name}.png" for name in ("base", "candidate", "mask")]
    for picture, target in zip((base, base, mask), paths):
        picture.save(target)
    data = paths[1].read_bytes()
    chunk = b"cICP" + bytes((9, 16, 0, 1))
    extra = (4).to_bytes(4, "big") + chunk + crc32(chunk).to_bytes(4, "big")
    paths[1].write_bytes(data[:33] + extra + data[33:])
    result = subprocess.run([sys.executable, str(SCRIPT), *paths], capture_output=True)
    assert result.returncode == 2 and not result.stdout
