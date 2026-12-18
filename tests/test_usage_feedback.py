from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from conftest import ROOT, skill_dirs


SURVEY_HEADING = "## Опрос После Использования"
LOGGING_HEADING = "## Логирование Сбоев"
TEMPLATE_SCRIPT = ROOT / "scripts" / "templates" / "log_usage_feedback.py"


def survey_section(skill_dir: Path) -> str:
    content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    assert SURVEY_HEADING in content, f"{skill_dir.name} должен содержать секцию «{SURVEY_HEADING}»"
    section = content.split(SURVEY_HEADING, 1)[1]
    return section.split("\n## ", 1)[0]


def test_all_skills_have_usage_feedback_survey() -> None:
    for skill_dir in skill_dirs():
        section = survey_section(skill_dir)
        name = skill_dir.name
        timing = section.split("Опрос по", 1)[0]
        assert "Опрос необязателен" in timing and "раз за сессию" in timing, name
        assert "в конце задачи" in timing, name
        for stop in ("«стоп»", "«хватит»", "«пропустить»", "запрете вопросов", "дополнений"):
            assert stop in timing, name
        assert "не спрашивайте" in timing and "Отказ не записывайте" in timing, name
        required = [
            '"пропустить"',
            f"~/.codex/skill-runs/{name}/usage-feedback.jsonl",
            "scripts/log_usage_feedback.py",
            "не делайте вид, что лог сохранён",
            "не коммитить",
        ]
        for phrase in required:
            assert phrase in section, f"{name}: в секции опроса нет обязательной строки {phrase!r}"
        assert re.search(r"(?m)^1\. Что .+ было полезно\?$", section), (
            f"{name}: первый вопрос должен обычными словами спрашивать, "
            "что было полезно"
        )
        assert re.search(r"(?m)^2\. Что стоит доработать .+\?$", section), (
            f"{name}: второй вопрос должен спрашивать, что доработать"
        )


def heading_position(content: str, heading: str, context: str) -> int:
    match = re.search(rf"(?m)^{re.escape(heading)}$", content)
    assert match, f"{context}: нет секции «{heading}»"
    return match.start()


def test_survey_comes_before_failure_logging() -> None:
    for skill_dir in skill_dirs():
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        survey_at = heading_position(content, SURVEY_HEADING, skill_dir.name)
        logging_at = heading_position(content, LOGGING_HEADING, skill_dir.name)
        assert survey_at < logging_at, (
            f"{skill_dir.name}: «{SURVEY_HEADING}» должен идти перед «{LOGGING_HEADING}»"
        )


def test_template_script_derives_skill_name_from_folder(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    for name in ("pervyy-navyk", "vtoroy-navyk"):
        script = tmp_path / name / "scripts" / TEMPLATE_SCRIPT.name
        script.parent.mkdir(parents=True)
        shutil.copyfile(TEMPLATE_SCRIPT, script)
        subprocess.run([sys.executable, str(script), "--liked", "Полезно"], check=True)

        log = tmp_path / ".codex" / "skill-runs" / name / "usage-feedback.jsonl"
        assert json.loads(log.read_text(encoding="utf-8"))["skill"] == name


def test_every_skill_ships_canonical_feedback_script() -> None:
    template = TEMPLATE_SCRIPT.read_text(encoding="utf-8")
    for skill_dir in skill_dirs():
        script = skill_dir / "scripts" / "log_usage_feedback.py"
        assert script.exists(), f"{skill_dir.name} должен иметь scripts/log_usage_feedback.py"
        assert script.read_text(encoding="utf-8") == template, (
            f"{skill_dir.name}: scripts/log_usage_feedback.py разошёлся с scripts/templates/log_usage_feedback.py; "
            "правьте шаблон и копируйте его во все skills"
        )
