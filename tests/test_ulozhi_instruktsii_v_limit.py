import subprocess
import sys

import pytest

from conftest import ROOT


SCRIPT = (
    ROOT
    / "plugins/team-skills/skills/ulozhi-instruktsii-v-limit/scripts/count_instruction.py"
)


@pytest.mark.parametrize(
    ("unit", "limit", "length", "code"),
    [
        ("codepoints", 24, 24, 0),
        ("utf16", 24, 25, 1),
        ("utf16", 25, 25, 0),
        ("bytes", 45, 45, 0),
    ],
)
def test_exact_text_budget_uses_requested_unit(tmp_path, unit, limit, length, code):
    text_file = tmp_path / "instructions.txt"
    text_file.write_bytes("Режим 🛠\nНе удаляй файлы.".encode("utf-8"))
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--unit", unit, "--limit", str(limit), str(text_file)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == code
    assert result.stdout.strip() == f"Объём: {length}; лимит: {limit}; запас: {limit - length}"


def test_counter_keeps_windows_line_endings_and_spaces(tmp_path):
    text_file = tmp_path / "instructions.txt"
    text_file.write_bytes(b" A\r\nB ")
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--unit", "codepoints", str(text_file)],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "Объём: 6"


def test_counter_rejects_non_utf8():
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--unit", "bytes", "-"],
        input=b"\xff",
        capture_output=True,
        check=False,
    )
    assert result.returncode == 2
    assert not result.stdout
