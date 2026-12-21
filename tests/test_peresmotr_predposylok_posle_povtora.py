from __future__ import annotations

import yaml

from conftest import ROOT, load_registry


SKILL = ROOT / "plugins" / "team-skills" / "skills" / "peresmotr-predposylok-posle-povtora"


def test_plain_external_practice_request_does_not_trigger_reframe() -> None:
    body = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    registry = load_registry(SKILL)
    anti_example = (SKILL / "examples" / "anti-01.md").read_text(encoding="utf-8")

    assert "найди как люди решали похожую проблему" not in registry["natural_triggers"]
    assert "Одна просьба найти чужой опыт без repair-loop" in body
    assert "просьба найти похожие кейсы не открывает reframe" in body
    assert "reframe: not started" in anti_example
    assert "route: kak-drugie-reshili" in anti_example
    assert (ROOT / "plugins" / "team-skills" / "skills" / "kak-drugie-reshili").is_dir()


def test_external_candidate_is_only_an_input_to_local_gate() -> None:
    body = (SKILL / "SKILL.md").read_text(encoding="utf-8")
    good_example = (SKILL / "examples" / "good-01.md").read_text(encoding="utf-8")

    for fragment in (
        "external_practice_candidate",
        "local_status` остаётся `NOT_TESTED",
        "не доказывает локальную причину",
        "не начинайте открытый веб-поиск внутри skill",
    ):
        assert fragment in body

    assert "`local_status: NOT_TESTED`" in good_example
    assert "`local_observable`" in good_example


def test_reframe_requires_repeated_no_outcome() -> None:
    body = (SKILL / "SKILL.md").read_text(encoding="utf-8")

    assert "Одиночный ложный зелёный сигнал не открывает reframe" in body
    assert "повторный no-outcome при ложных зелёных сигналах" in body


def test_recipient_example_changes_evidence_and_distinguishes_two_matches() -> None:
    cases = yaml.safe_load((SKILL / "known-exceptions.yaml").read_text(encoding="utf-8"))["exceptions"]
    case = next(item for item in cases if "From" in item["do_next_time"])
    assert case["source_example"] in load_registry(SKILL)["example_files"]
    for rule in ("даты прямых входящих", "без фильтра по теме", "копии и цитаты", "отдельное поручение"):
        assert rule in case["do_next_time"]
    example = (SKILL / case["source_example"]).read_text(encoding="utf-8")
    assert "same_state_count: 2" in example and "action_owner: assistant" in example
    assert "Подтверждён А" in example and "Повторно спрашивать адрес не нужно" in example
    assert "От Б тоже есть прямое письмо" in example and "северного или южного филиала?" in example
    assert "Адрес не подтверждён" in example and "не даёт разрешения на отправку" in example
