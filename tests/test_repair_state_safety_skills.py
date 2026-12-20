from __future__ import annotations

from conftest import ROOT, load_registry


GOAL_SHAPER = ROOT / "plugins" / "team-skills" / "skills" / "kontrakt-tseli-do-starta"
SKILL_METHODOLOGIST = ROOT / "plugins" / "team-skills" / "skills" / "kontrakt-navyka-do-sborki"
GIT_REALITY_CHECK = ROOT / "plugins" / "team-skills" / "skills" / "sverka-git-pered-deystviem"


def test_goal_contract_shaper_requires_completion_gate_for_false_completion_risk() -> None:
    body = (GOAL_SHAPER / "SKILL.md").read_text(encoding="utf-8")

    for fragment in (
        "## Completion Gate",
        "user-visible success",
        "direct evidence",
        "forbidden false positives",
        "close allowed: yes/no",
        "процесс, форма входа, spinner, старый скрин или CLI-тест",
    ):
        assert fragment in body


def test_goal_contract_covers_access_evidence_without_launching_a_second_skill() -> None:
    body = (GOAL_SHAPER / "SKILL.md").read_text(encoding="utf-8")
    registry = load_registry(GOAL_SHAPER)
    assert registry["status"] == "team-ready"
    phrase = "Проверь цель через v3 и добавь completion gate."
    assert phrase in registry["natural_triggers"] and phrase in body
    for fragment in (
        "CLI/PowerShell/Codex sandbox",
        "Эпистемический гейт",
        "Грант = след, а не жест",
        "действием, аккаунтом, доменом и сроком",
        "не расширяйте права и не обходите отказ",
        "UNVERIFIED",
        "независимая работа продолжается",
        "автоответ платформы",
        "продолжайте работу в том же ответе, не ожидая реакции",
    ):
        assert fragment in body


def test_skill_methodologist_routes_incidents_without_skill_inflation() -> None:
    body = (SKILL_METHODOLOGIST / "SKILL.md").read_text(encoding="utf-8")
    methodology = (SKILL_METHODOLOGIST / "references" / "skill-methodology.md").read_text(encoding="utf-8")

    for fragment in (
        "incident-to-library decision",
        "new skill / patch existing skill / shared reference / script / no library change",
        "Не превращайте каждый инцидент в новый skill",
    ):
        assert fragment in body
    assert "Incident-To-Library Decision" in methodology


def test_git_reality_launch_notice_cannot_replace_read_only_snapshot() -> None:
    body = (GIT_REALITY_CHECK / "SKILL.md").read_text(encoding="utf-8")

    assert "Не завершайте ответ одной строкой уведомления" in body
    assert "до отправки первого ответа обязательно выполните через терминал read-only снимок Git" in body
    assert "верните наблюдаемые факты в этом ответе" in body
