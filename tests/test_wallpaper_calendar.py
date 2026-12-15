import importlib.util
import json
import subprocess
import sys
from copy import deepcopy

import pytest

from conftest import ROOT

SKILL = ROOT / "plugins/team-skills/skills/svyaznye-oboi-iz-tem"
SCRIPT = SKILL / "scripts/holiday_calendar.py"
EXAMPLE = SKILL / "assets/holiday-example.json"
SPEC = importlib.util.spec_from_file_location("holiday_calendar", SCRIPT)
calendar = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calendar)


@pytest.fixture
def data():
    return json.loads(EXAMPLE.read_text(encoding="utf-8"))


def test_template_and_exact_selection(tmp_path):
    html = tmp_path / "calendar.html"
    cmd = [sys.executable, str(SCRIPT), str(EXAMPLE)]
    subprocess.run([*cmd, "--out", str(html)], check=True)
    body = html.read_text(encoding="utf-8")
    assert body.count("<article>") == 4 and "<!--days-->" not in body
    assert 'data-count="1"' in body and 'data-count="2"' in body
    assert 'value="2028-03-14.02" disabled' in body
    assert "другой год 2027-03-15" in body and "фрагмент 2028-03-14" in body
    assert subprocess.run([*cmd, "--out", str(html)], capture_output=True).returncode != 0
    chosen = subprocess.check_output([*cmd, "--choose", "2028-03-14.01", "2028-03-15.02", "2028-03-15.01"])
    assert [r["name"] for r in json.loads(chosen)] == ["День бумажных птиц"] * 2 + ["День парусов"]


@pytest.mark.parametrize("codes", [
    ["2028-03-14.02", "2028-03-15.01", "2028-03-15.02"],
    ["2028-03-14.01", "2028-03-15.01", "2028-03-15.01"],
    ["2028-03-14.01", "2028-03-15.01"],
    ["2028-03-14.01", "2028-03-15.01", "2028-03-15.02", "unknown"],
])
def test_reject_ambiguous_partial_or_unconfirmed_choices(data, codes):
    with pytest.raises(ValueError):
        calendar.selection(calendar.build(data), codes)


def test_same_place_duplicate_links_merge_but_other_days_and_places_stay(data):
    other = deepcopy(data["events"][0])
    other["sources"][0]["url"] = "https://example.net/festival"
    other["name"] = "  день   бумажных птиц "
    data["events"].extend([other, dict(other, place="Лес")])
    groups = calendar.build(data)
    rows = groups["2028-03-14"][1]
    assert len(rows) == 3 and len(rows[0]["sources"]) == 2
    assert rows[-1]["place"] == "Лес"
    assert groups["2028-03-15"][1][0]["name"] == rows[0]["name"]


def test_shorter_range_and_three_choices(data):
    data["events"][0]["chosen"] = data["events"][2]["chosen"] = True
    data["days"] = {"2028-03-15": 3}
    data["events"].append(dict(data["events"][2], name="День фонарей", chosen=False))
    groups = calendar.build(data)
    html = calendar.render(groups)
    assert 'data-count="3"' in html and "2028-03-14" not in html
    assert 'value="2028-03-15.01" checked' in html
    assert len(calendar.selection(groups, [r["code"] for r in groups["2028-03-15"][1]])) == 3


def test_conflict_blocks_even_with_matching_page_and_shortage_is_visible(data):
    data["events"][0]["sources"].append({"basis": "conflict", "date": "", "url": "https://example.org/c"})
    groups = calendar.build(data)
    assert not groups["2028-03-14"][1][0]["confirmed"]
    assert "Подтверждено только 0 из необходимых 1" in calendar.render(groups)


def test_html_treats_catalog_as_text(data):
    data["events"][0]["name"] = "<script>alert(1)</script>"
    html = calendar.render(calendar.build(data))
    assert html.count("<script>") == 1
    assert "&lt;script&gt;" in html


@pytest.mark.parametrize("corrupt", [
    lambda d: d["days"].update({"2028-03-14": True}),
    lambda d: d["events"][0].update(day="2028-13-01"),
    lambda d: d["events"][0].pop("kind"),
    lambda d: d["events"][0].update(sources=[]),
    lambda d: d["events"][0]["sources"][0].update(url="javascript:alert(1)"),
    lambda d: d["events"][0]["sources"][0].update(basis="supposed"),
    lambda d: d["events"][0]["sources"][0].update(basis="annual"),
    lambda d: d["events"][1].update(chosen=True),
])
def test_broken_example_is_rejected(data, corrupt):
    corrupt(data)
    with pytest.raises(ValueError):
        calendar.build(data)
