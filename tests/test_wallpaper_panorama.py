import importlib.util
import json
import subprocess
import sys

import pytest
from PIL import Image

from conftest import ROOT

SCRIPT = ROOT / "plugins/team-skills/skills/svyaznye-oboi-iz-tem/scripts/panorama.py"
SPEC = importlib.util.spec_from_file_location("panorama", SCRIPT)
panorama = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(panorama)
RIGHT = dict(x=0, y=0, width=7, height=3, scale=100)
LEFT = dict(RIGHT, x=-7)


def test_sort_negative_and_odd_width():
    assert panorama.layout([RIGHT, LEFT]) == dict(left=LEFT, right=RIGHT, size=[14, 3], seam=7)


@pytest.mark.parametrize("screens", [
    [], [RIGHT], [LEFT, RIGHT, RIGHT], [LEFT, LEFT], [LEFT, dict(RIGHT, x=1)],
    [LEFT, dict(RIGHT, y=1)], [LEFT, dict(RIGHT, width=8)], [LEFT, dict(RIGHT, height=4)],
    [LEFT, dict(RIGHT, scale=125)],
])
def test_unsupported_layout_stops(screens):
    with pytest.raises(ValueError):
        panorama.layout(screens)


def test_round_trip_and_tamper_detection(tmp_path):
    source, pair = tmp_path / "whole.png", tmp_path / "pair"
    image = Image.frombytes("RGB", (14, 3), bytes(range(126)))
    image.save(source)
    raw = source.read_bytes()
    args = [str(source), str(pair), "--screen", "7", "3"]
    result = subprocess.check_output([sys.executable, str(SCRIPT), "split", *args])
    assert json.loads(result)["matching_pixels"] == 42
    subprocess.run([sys.executable, str(SCRIPT), "verify", *args], check=True)
    assert source.read_bytes() == raw
    with pytest.raises(FileExistsError):
        panorama.check_pair(source, pair, 7, 3, write=True)
    with Image.open(pair / "left.png") as left, Image.open(pair / "right.png") as right:
        assert left.getpixel((6, 2)) == image.getpixel((6, 2))
        assert right.getpixel((0, 0)) == image.getpixel((7, 0))
        changed = right.copy()
    changed.putpixel((0, 0), (0, 0, 0))
    changed.save(pair / "right.png")
    with pytest.raises(ValueError, match="right"):
        panorama.check_pair(source, pair, 7, 3)


@pytest.mark.parametrize("size,alpha", [((13, 3), 255), ((14, 3), 0)])
def test_bad_input_never_becomes_a_pair(tmp_path, size, alpha):
    source, pair = tmp_path / "whole.png", tmp_path / "pair"
    Image.new("RGBA", size, (0, 0, 0, alpha)).save(source)
    with pytest.raises(ValueError):
        panorama.check_pair(source, pair, 7, 3, write=True)
    assert not pair.exists()
