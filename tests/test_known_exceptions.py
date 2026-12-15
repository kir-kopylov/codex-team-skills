from __future__ import annotations

import yaml

from conftest import skill_dirs


REQUIRED_EXCEPTION_KEYS = {"symptom", "root_cause", "do_next_time", "source_example"}


def test_known_exceptions_yaml_schema_when_present() -> None:
    for skill_dir in skill_dirs():
        path = skill_dir / "known-exceptions.yaml"
        if not path.exists():
            continue

        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict), f"{path} должен быть YAML mapping"
        assert set(data) <= {"exceptions"}, f"{path} содержит лишние top-level ключи"
        exceptions = data.get("exceptions")
        assert isinstance(exceptions, list), f"{path}: exceptions должен быть списком"

        for index, item in enumerate(exceptions):
            assert isinstance(item, dict), f"{path}: exceptions[{index}] должен быть mapping"
            assert REQUIRED_EXCEPTION_KEYS <= set(item), f"{path}: exceptions[{index}] missing required keys"
            for key in REQUIRED_EXCEPTION_KEYS:
                value = item[key]
                assert isinstance(value, str) and value.strip(), f"{path}: exceptions[{index}].{key} пустой"


def test_all_team_skills_have_known_exceptions_file() -> None:
    for skill_dir in skill_dirs():
        path = skill_dir / "known-exceptions.yaml"
        assert path.is_file(), f"{skill_dir.name} должен иметь known-exceptions.yaml"


def test_all_team_skills_have_logging_contract() -> None:
    for skill_dir in skill_dirs():
        content = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        assert "## Логирование Сбоев" in content, f"{skill_dir.name} должен описывать логирование сбоев"
        assert "known-exceptions.yaml" in content, f"{skill_dir.name} должен читать known-exceptions.yaml"
        assert "exception-log.jsonl" in content, f"{skill_dir.name} должен указывать приватный exception log"
        assert "Raw logs не коммитить" in content, f"{skill_dir.name} должен запрещать commit raw logs"
