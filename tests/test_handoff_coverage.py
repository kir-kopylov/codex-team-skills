"""Обратная сверка вычитанного реестра с конкретной версией передачи."""

import hashlib
import re
import subprocess
import sys

import pytest

from conftest import SKILLS_DIR


SCRIPT = SKILLS_DIR / "razbor-chata-na-artefakty" / "scripts" / "check_handoff.py"
IDEA = "0 004 | Добавить диаграмму | якорь: «иллюстрация»"
REGISTRY = f"""\
+ 001 | Две колонки | якорь: «слева и справа»
? 002 | Срок открыт | якорь: «ещё уточним»
x 003 | Девять колонок отвергнуты | якорь: «лишние поля» альт:001
{IDEA}
+ 007 | В примере три строки | якорь: «три примера»
+ 901 | Дождаться согласия | якорь: «до утверждения»
"""
HANDOFF = """\
Слева факт, справа совет.

Сохрани два столбца.
Дату ещё не выбрали.
Не разбивай таблицу на девять столбцов.
Покажи таблицу и остановись до решения пользователя.
"""
MAPPING = """\
+001 1 3

?002 4
x003 5
+007 - Число строк видно в образце
+901 6
"""


def digest(data):
    return hashlib.sha256(data).hexdigest()[:16]


def run(tmp_path, mapping=MAPPING, registry=REGISTRY, handoff=HANDOFF, sha=None):
    source = tmp_path / "registry.md"
    target = tmp_path / "out" / "handoff.md"
    target.parent.mkdir()
    source.write_bytes(registry.encode())
    target.write_bytes(handoff.encode())
    result = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPT), str(source), str(target),
         sha or digest(source.read_bytes())],
        cwd=tmp_path, input=mapping, capture_output=True, encoding="utf-8",
    )
    assert source.read_bytes() == registry.encode()
    assert target.read_bytes() == handoff.encode()
    assert "Traceback" not in result.stderr
    return result


def test_matches_checked_bytes_without_copying_anchors_or_unanswered_ideas(tmp_path):
    result = run(tmp_path)
    assert result.returncode == 0, result.stdout + result.stderr
    for text in ("Две колонки", "Срок открыт", "Девять колонок отвергнуты",
                 "Дождаться согласия", digest(HANDOFF.encode()), *filter(str.strip, HANDOFF.splitlines())):
        assert text in result.stdout
    assert "слева и справа" not in result.stdout
    assert "Добавить диаграмму" not in result.stdout


def test_unlinked_instruction_is_visible_for_reverse_review(tmp_path):
    extra = "Сразу опубликуй результат."
    result = run(tmp_path, handoff=HANDOFF + extra)
    assert extra in result.stdout


def test_all_missing_numbers_reported_together(tmp_path):
    result = run(tmp_path, mapping="+001 1 3\n+007 - Видно в образце\n")
    assert result.returncode != 0
    for number in ("002", "003", "901"):
        assert number in result.stdout + result.stderr


@pytest.mark.parametrize(("original", "replacement"), [
    ("+901 6", ""), ("?002 4", "+002 4"), ("x003 5", "x003 - Не нужно"),
    ("?002 4", "?002 - Не решено"), ("+007 - Число строк видно в образце", "+007 -  "),
    ("+001 1 3", "+001 1 2"), ("+001 1 3", "+001 1 7"), ("+001 1 3", "+001 0"),
    ("+001 1 3", "+001 один"), ("+001 1 3", "+001 1\n+001 3"),
    ("+901 6", "+901 6\n+902 6"), ("+901 6", "+901 6\n0004 1"),
])
def test_invalid_mapping(tmp_path, original, replacement):
    assert run(tmp_path, mapping=MAPPING.replace(original, replacement)).returncode != 0


@pytest.mark.parametrize("change", [
    {"sha": digest(REGISTRY.replace("Две", "Три").encode())},
    {"registry": REGISTRY.replace("ещё уточним»", "ещё уточним» !сомнение")},
    {"registry": REGISTRY.replace("иллюстрация»", "иллюстрация» !контекст-сжат")},
    {"registry": REGISTRY.replace("0 004", "- 004")},
    {"registry": "# Реестр\n", "mapping": ""},
    {"registry": IDEA, "mapping": "", "handoff": "  \n"},
])
def test_unverified_inputs_block_delivery(tmp_path, change):
    assert run(tmp_path, **change).returncode != 0


def test_no_decision_needs_no_artificial_assignment(tmp_path):
    result = run(tmp_path, registry=IDEA, mapping="", handoff="Решений пока нет.\n")
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Добавить диаграмму" not in result.stdout


def test_published_example_and_mapping_agree(tmp_path):
    skill = SCRIPT.parents[1]
    example = (skill / "examples/good-04-peredacha-bez-poter.md").read_text(encoding="utf-8")
    guide = (skill / "references/peredacha.md").read_text(encoding="utf-8")
    registry, handoff = re.findall(r"```text\n(.*?)```", example, re.S)
    mapping = guide.split("<<'END'\n", 1)[1].split("\nEND\n", 1)[0]
    result = run(tmp_path, mapping, registry, handoff)
    assert result.returncode == 0, result.stdout + result.stderr
    assert digest(handoff.encode()) in result.stdout


def test_substitution_with_same_numbers_is_exposed_for_semantic_review(tmp_path):
    wrong = HANDOFF.replace("Сохрани два столбца.", "Подготовь девять столбцов.")
    result = run(tmp_path, handoff=wrong)
    assert "Две колонки" in result.stdout
    assert "Подготовь девять столбцов." in result.stdout
    assert digest(HANDOFF.encode()) not in result.stdout
