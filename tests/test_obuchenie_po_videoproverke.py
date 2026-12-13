"""Проверки на вымышленных данных. Содержательный разбор остаётся за исполнителем."""

import base64
import json
import re
import runpy
from copy import deepcopy
from io import BytesIO

import pytest
from PIL import Image

from conftest import SKILLS_DIR

SKILL = SKILLS_DIR / "obuchenie-po-videoproverke"
build = runpy.run_path(str(SKILL / "scripts/table.py"))["build"]


@pytest.fixture
def data():
    example = (SKILL / "examples/good-01.md").read_text(encoding="utf-8")
    blocks = re.findall(r"```json\n(.*?)\n```", example, flags=re.S)
    assert len(blocks) == 1
    return json.loads(blocks[0])


def write(folder, data):
    frames = folder / "frames"
    frames.mkdir(parents=True)
    for index in (1, 2):
        Image.new("RGB", (12, 8), (index, 42, 63)).save(frames / f"{index:02}.png")
    path = folder / "stops.json"
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


def test_example_renders_two_columns_offline(tmp_path, data):
    source = write(tmp_path, data)
    output = tmp_path / "table.html"
    build(source, output)
    page = output.read_text(encoding="utf-8")
    assert "<th>Что обнаружено</th><th>Что изменить в уборке</th>" in page
    assert page.count("<td>") == 4 and page.count("<table>") == 1
    images = re.findall(r'src="data:image/png;base64,([^"]+)"', page)
    assert len(images) == 2 and str(tmp_path) not in page
    for row, image in zip(data["rows"], images):
        with Image.open(BytesIO(base64.b64decode(image, validate=True))) as frame:
            assert frame.getpixel((0, 0))[:3] == (row["id"], 42, 63)
        for field in ("time", "finding", "group"):
            assert row[field] in page
        for field in ("caption", "mechanism", "check", "source"):
            assert row["lesson"][field] in page
        assert row["lesson"]["key"] not in page
    with pytest.raises(FileExistsError):
        build(source, output)


def test_one_replacement_retains_other_row_and_removes_caption(tmp_path, data):
    old = write(tmp_path / "v1", data)
    before = data["rows"][0]["lesson"]["caption"]
    data["version"] += 1
    data["rows"][0].update(lesson=None, note="Предложить объединение с № 2.")
    current = write(tmp_path / "v2", data)
    output = tmp_path / "v2/table.html"
    build(current, output, previous=old, change=1)
    page = output.read_text(encoding="utf-8")
    assert "версия 2" in page and before not in page
    assert "объединение с № 2" in page and data["rows"][1]["lesson"]["caption"] in page


@pytest.mark.parametrize("fault", ["frame", "caption", "order", "id", "version", "missing", "number"])
def test_revision_rejects_unrequested_changes(tmp_path, data, fault):
    old = write(tmp_path / "v1", data)
    if fault != "version":
        data["version"] += 1
    one, two = data["rows"]
    one["lesson"]["caption"] = "Другая реплика"
    if fault == "caption":
        two["lesson"]["caption"] = "Скрытая правка"
    if fault == "order":
        one["time"] = two["time"]
        data["rows"].reverse()
    if fault == "id":
        two["id"] = 3
    if fault == "missing":
        data["rows"].pop()
    current = write(tmp_path / "v2", data)
    if fault == "frame":
        Image.new("RGB", (12, 8), "blue").save(current.parent / two["frame"])
    output = tmp_path / "v2/table.html"
    with pytest.raises(ValueError):
        build(current, output, previous=old, change=42 if fault == "number" else 1)
    assert not output.exists()


def test_nine_distinct_slots_and_tenth_without_advice(tmp_path, data):
    template = data["rows"][0]
    data["rows"] = []
    for i in range(9):
        row = deepcopy(template)
        row.update(id=i + 1, time=f"00:00:0{i}.000")
        row["lesson"].update(kind=["устранение", "предотвращение", "самопроверка"][i // 3],
                             key=f"ключ {i}", caption=f"реплика {i}")
        data["rows"].append(row)
    extra = dict(template, id=10, time="00:00:10.000", lesson=None, note="Краткий показ без совета")
    data["rows"].append(extra)
    output = tmp_path / "a.html"
    build(write(tmp_path / "a", data), output)
    page = output.read_text(encoding="utf-8")
    assert page.count("Кадр №") == 10 and page.count("реплика ") == 9
    extra["lesson"] = template["lesson"]
    extra["group"] = "  " + template["group"].upper() + "  "
    with pytest.raises(ValueError, match="три приёма"):
        build(write(tmp_path / "b", data), tmp_path / "b.html")


@pytest.mark.parametrize("field", ["caption", "key"])
def test_repetition_even_in_other_class(tmp_path, data, field):
    one, two = data["rows"]
    two["group"] = "Другой класс"
    two["lesson"][field] = "  " + one["lesson"][field].upper().replace(" ", "   ")
    with pytest.raises(ValueError, match="повтор"):
        build(write(tmp_path, data), tmp_path / "table.html")


@pytest.mark.parametrize("fault", [
    "id", "flag", "extra", "empty", "class", "time", "order", "source", "kind",
    "url", "frame", "escape", "missing", "shape", "lesson", "silent",
])
def test_reject_invalid_mutations_of_published_example(tmp_path, data, fault):
    two = data["rows"][1]
    if fault == "escape":
        Image.new("RGB", (8, 8)).save(tmp_path / "outside.png")
    if fault in ("id", "flag", "extra", "class", "time", "order", "escape", "missing", "silent"):
        two.update({
            "id": {"id": 1}, "flag": {"id": True}, "extra": {"other": 1},
            "class": {"group": "  "}, "time": {"time": "00:71:00.000"},
            "order": {"time": "00:00:01.000"}, "escape": {"frame": "../outside.png"},
            "missing": {"frame": "missing.png"}, "silent": {"lesson": None},
        }[fault])
    elif fault == "source":
        del two["lesson"]["source"]
    elif fault == "url":
        two["lesson"]["url"] = "javascript:alert(1)"
    elif fault == "kind":
        two["lesson"]["kind"] = "все сразу"
    elif fault == "lesson":
        two["lesson"] = [two["lesson"]]
    elif fault == "empty":
        data["rows"] = []
    elif fault == "shape":
        data["rows"] = "строка"
    current = write(tmp_path / "v", data)
    if fault == "frame":
        (current.parent / two["frame"]).write_bytes(b"not an image")
    output = tmp_path / "table.html"
    with pytest.raises(ValueError):
        build(current, output)
    assert not output.exists()


def test_text_is_escaped_and_url_is_a_link(tmp_path, data):
    row = data["rows"][0]
    row["finding"] = "<script>проверка</script>"
    row["lesson"]["url"] = "https://example.org/manual?a=1&b=2"
    output = tmp_path / "table.html"
    build(write(tmp_path, data), output)
    page = output.read_text(encoding="utf-8")
    assert "<script>" not in page and "&lt;script&gt;" in page
    assert 'href="https://example.org/manual?a=1&amp;b=2"' in page
