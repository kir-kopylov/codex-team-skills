from __future__ import annotations

import yaml

from conftest import ROOT, load_registry


SKILL = ROOT / "plugins" / "team-skills" / "skills" / "shag-posle-prervannoy-tseli"


def test_resume_skill_keeps_read_only_reconstruction_contract() -> None:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    for required in (
        "Выполните один проход только для чтения",
        "Память чата используйте только как указатель",
        "Текущий provider state доказывает push, PR/MR, review, merge",
        "Все применимые `AGENTS.md` от корня репозитория до каждого целевого артефакта",
        "соберите все `AGENTS.md`, чья область включает этот путь",
        "прочитайте цепочку от корня репозитория к самому глубокому каталогу",
        "Перед повтором commit, push, PR/MR, сообщения, запроса",
        "Разведите четыре независимых состояния",
        "Сам шаг не выполняйте",
        "Изменения: нет",
        "Не завершайте первый ответ уведомлением",
        "сразу выполните доступный read-only поиск текущей `/goal`",
        "верните `AMBIGUOUS_TARGET` и один ближайший вопрос",
    ):
        assert required in content


def test_resume_skill_uses_checkpoint_and_tail_without_full_replay() -> None:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    reference = (SKILL / "references" / "state-model.md").read_text(encoding="utf-8")

    assert "прочитайте только события после курсора" in content
    assert "Не читайте весь append-only журнал при каждом цикле" in content
    assert "отсутствии контрольной точки" in content
    assert "явному запросу на аудит или восстановление" in content
    assert "Обычное возобновление читает контрольную точку и только события после cursor" in reference


def test_resume_skill_has_fail_closed_verdicts() -> None:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    for verdict in (
        "RESUME_SAFE",
        "RECONCILE_REQUIRED",
        "NO_ACTIVE_GOAL",
        "AMBIGUOUS_TARGET",
        "INSUFFICIENT_EVIDENCE",
    ):
        assert verdict in content

    assert "route говорит «первый цикл не запущен»" in content
    assert "state говорит `ACTIVE_REVIEW_PENDING`" in content
    assert "выбирайте `RECONCILE_REQUIRED`" in content


def test_resume_skill_keeps_neighbor_ownership_boundaries() -> None:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    registry = load_registry(SKILL)

    assert "narabotki-sessii-v-vetku" in content
    assert "kontrakt-tseli-do-starta" in content
    assert "sverka-git-pered-deystviem" in content
    assert "`goalrt run start`, `goalrt run recover`" in content
    assert "Не выполняйте его внутри этого skill" in content
    assert registry["status"] == "experimental"
    assert registry["owner"] == "@kir-kopylov"


def test_resume_skill_does_not_ship_second_runtime_or_parser() -> None:
    scripts = {path.name for path in (SKILL / "scripts").iterdir() if path.is_file()}
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert scripts == {"log_usage_feedback.py"}
    assert "Не создавайте новый runtime, parser, журнал или собственную схему состояния" in content
    assert "Не разбирайте неизвестную схему самостоятельно" in content
    assert "полного чтения raw session" in content


def test_resume_skill_registers_boundary_examples() -> None:
    registry = load_registry(SKILL)
    expected = {
        "examples/good-01.md": "RESUME_SAFE",
        "examples/good-02.md": "RECONCILE_REQUIRED",
        "examples/good-03.md": "INSUFFICIENT_EVIDENCE",
        "examples/anti-01.md": "AMBIGUOUS_TARGET",
        "examples/anti-02.md": "read-only",
    }

    examples = registry["example_files"]
    assert expected.keys() <= set(examples)
    assert len(examples) == len(set(examples))
    for relative_path in examples:
        assert (SKILL / relative_path).is_file()
    for relative_path, phrase in expected.items():
        example = (SKILL / relative_path).read_text(encoding="utf-8")
        assert phrase in example
        assert "## Вход" in example
        assert "## Ожидаемое Поведение" in example
        assert "## Нельзя" in example


def test_resume_skill_allows_feedback_only_after_verdict() -> None:
    content = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    registry = load_registry(SKILL)

    survey = content.split("## Опрос После Использования", 1)[1].split("\n## ", 1)[0]
    assert "после выдачи итогового вердикта и следующего шага" in survey
    assert "Что стоит доработать в skill или его формате?" in content
    assert "обязательный post-use блок" not in content
    assert 'написать "пропустить"' in content
    assert "feedback_mode" not in content
    assert "feedback_mode" not in registry


def test_resume_skill_known_exceptions_point_to_existing_examples() -> None:
    data = yaml.safe_load((SKILL / "known-exceptions.yaml").read_text(encoding="utf-8"))

    assert len(data["exceptions"]) >= 5
    for item in data["exceptions"]:
        assert (SKILL / item["source_example"]).is_file()


def test_resume_skill_has_openai_interface_metadata() -> None:
    data = yaml.safe_load((SKILL / "agents" / "openai.yaml").read_text(encoding="utf-8"))
    interface = data["interface"]

    assert interface["display_name"] == "Возобновить прерванный /goal"
    assert interface["short_description"]
    assert "$shag-posle-prervannoy-tseli" in interface["default_prompt"]
