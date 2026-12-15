from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


SKILL = Path(__file__).resolve().parents[1] / "plugins/team-skills/skills/svyaznye-oboi-iz-tem"
SCRIPT = SKILL / "scripts/style_history.py"
SPEC = importlib.util.spec_from_file_location("wallpaper_style_history", SCRIPT)
history = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(history)


@pytest.fixture
def card():
    return json.loads((SKILL / "assets/style-card-example.json").read_text(encoding="utf-8"))


def choose(target, image, card, series="series-1"):
    return history.select_image(target, image, card, selection_id=series,
                                selection_evidence="Пользователь выбрал этот вариант для публикации",
                                for_publication=True)


def cli(target, *args, env=None):
    return subprocess.run([sys.executable, str(SCRIPT), "--history", str(target), *args],
                          capture_output=True, env=env)


def test_example_matches_schema_and_incomplete_card_fails(card):
    history.validate_card(card)
    card.pop("evidence")
    with pytest.raises(ValueError):
        history.validate_card(card)


def test_generation_without_publication_choice_cannot_add_entry(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "candidate.png"
    image.write_bytes(b"generated-but-not-chosen")
    with pytest.raises(ValueError):
        history.select_image(target, image, card, selection_id="series-1",
                             selection_evidence="Сгенерирован очередной вариант")
    assert not target.exists()
    assert history.read_history(target) == []


@pytest.mark.parametrize("series,evidence", [("", "Выбран второй"), ("series-1", " ")])
def test_selection_requires_identity_and_evidence(tmp_path, card, series, evidence):
    target = tmp_path / "history.json"
    with pytest.raises(ValueError):
        history.select_image(target, tmp_path / "image.png", card, selection_id=series,
                             selection_evidence=evidence, for_publication=True)
    assert not target.exists()


def test_one_choice_from_many_and_new_series_accumulate(tmp_path, card):
    target = tmp_path / "private/history.json"
    candidates = []
    for number in range(5):
        image = tmp_path / f"candidate-{number}.png"
        image.write_bytes(f"candidate-{number}".encode())
        candidates.append(image)
    first = choose(target, candidates[1], card)
    assert history.read_history(target) == [first]
    second = choose(target, candidates[4], dict(card, style="Сухая пастель"), "series-2")
    assert history.read_history(target) == [first, second]
    assert first["image_sha256"] != second["image_sha256"]
    assert first["selected_for_publication"] is True
    assert str(candidates[1]) not in target.read_text(encoding="utf-8")


def test_reselection_replaces_only_same_series_and_duplicate_is_idempotent(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"first")
    first = choose(target, image, card)
    assert choose(target, image, card) == first
    image.write_bytes(b"other-series")
    other = choose(target, image, card, "series-2")
    image.write_bytes(b"replacement")
    replacement = choose(target, image, dict(card, style="Новый выбранный стиль"))
    assert history.read_history(target) == [replacement, other]
    assert first not in history.read_history(target)
    assert not target.with_name(target.name + ".lock").exists()


@pytest.mark.parametrize("broken", ['{"style":', '{}\n', '\n'])
def test_corrupted_history_blocks_selection_without_data_loss(tmp_path, card, broken):
    target = tmp_path / "history.json"
    target.write_text(broken, encoding="utf-8")
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    with pytest.raises(ValueError):
        history.read_history(target)
    with pytest.raises(ValueError):
        choose(target, image, card)
    assert target.read_text(encoding="utf-8") == broken
    assert not target.with_name(target.name + ".lock").exists()


def test_existing_lock_is_not_removed_or_bypassed(tmp_path, card):
    target = tmp_path / "history.json"
    lock = target.with_name(target.name + ".lock")
    lock.write_text("another-writer", encoding="utf-8")
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    with pytest.raises(ValueError):
        choose(target, image, card)
    with pytest.raises(ValueError):
        history.reset_history(target, confirmed=True)
    assert lock.read_text(encoding="utf-8") == "another-writer"
    assert not target.exists()


def test_failed_replace_preserves_history_and_releases_own_lock(tmp_path, card, monkeypatch):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"first")
    first = choose(target, image, card)
    image.write_bytes(b"second")

    def refuse(*args):
        raise PermissionError("denied")

    monkeypatch.setattr(history.os, "replace", refuse)
    with pytest.raises(PermissionError):
        choose(target, image, card)
    assert history.read_history(target) == [first]
    assert not target.with_name(target.name + ".lock").exists()
    assert {item.name for item in tmp_path.iterdir()} == {"history.json", "image.png"}


def test_history_path_is_profile_bound_not_plugin_version(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", str(tmp_path))
    assert history.default_history() == tmp_path / "skill-runs/svyaznye-oboi-iz-tem/style-exclusions.json"


def test_missing_image_cannot_create_history(tmp_path, card):
    target = tmp_path / "history.json"
    with pytest.raises(FileNotFoundError):
        choose(target, tmp_path / "absent.png", card)
    assert not target.exists()


def test_old_all_generated_history_is_never_silently_imported(tmp_path):
    target = tmp_path / "style-exclusions.json"
    legacy = target.with_suffix(".jsonl")
    legacy.write_text('{"schema_version":1}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        history.read_history(target)
    target.write_text("[]\n", encoding="utf-8")
    assert history.read_history(target) == []


def test_unselected_or_duplicate_series_cannot_enter_through_edited_json(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    record = choose(target, image, card)
    target.write_text(json.dumps([dict(record, selected_for_publication=False)]), encoding="utf-8")
    with pytest.raises(ValueError):
        history.read_history(target)
    target.write_text(json.dumps([record, record]), encoding="utf-8")
    with pytest.raises(ValueError):
        history.read_history(target)


def test_reset_needs_explicit_command_and_preserves_images_and_archive(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    choose(target, image, card)
    before = target.read_bytes()
    with pytest.raises(ValueError):
        history.reset_history(target)
    assert cli(target, "reset").returncode != 0
    assert target.read_bytes() == before
    backup = history.reset_history(target, confirmed=True)
    assert backup.read_bytes() == before
    assert target.read_text(encoding="utf-8").strip() == "[]"
    assert history.read_history(target) == []
    assert image.read_bytes() == b"image"
    choose(target, image, dict(card, style="Первый стиль после сброса"), "new-series")
    assert len(history.read_history(target)) == 1
    assert history.read_history(target)[0]["style"] == "Первый стиль после сброса"


def test_explicit_reset_can_archive_corruption_and_manual_empty_has_no_hidden_bans(tmp_path):
    target = tmp_path / "history.json"
    broken = b"not-json\xff"
    target.write_bytes(broken)
    backup = history.reset_history(target, confirmed=True)
    assert backup.read_bytes() == broken
    assert history.read_history(target) == []
    target.write_text("[]", encoding="utf-8")
    assert history.read_history(target) == []


def test_reset_write_failure_keeps_old_bans(tmp_path, card, monkeypatch):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    first = choose(target, image, card)

    def refuse(*args):
        raise PermissionError("denied")

    monkeypatch.setattr(history.os, "replace", refuse)
    with pytest.raises(PermissionError):
        history.reset_history(target, confirmed=True)
    assert history.read_history(target) == [first]
    assert not target.with_name(target.name + ".lock").exists()


def test_cli_list_is_readable_and_complete_even_with_ascii_console(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    choose(target, image, card)
    before = target.read_bytes()
    result = cli(target, "list", env={**os.environ, "PYTHONIOENCODING": "ascii"})
    assert result.returncode == 0
    displayed = result.stdout.decode("utf-8")
    assert card["style"] in displayed
    assert all(item in displayed for item in card["techniques"])
    assert target.read_bytes() == before
    raw = cli(target, "list", "--json")
    assert json.loads(raw.stdout.decode("utf-8"))[0]["style"] == card["style"]


def test_cli_rejects_old_record_and_missing_publication_flag(tmp_path, card):
    target = tmp_path / "history.json"
    image = tmp_path / "image.png"
    image.write_bytes(b"image")
    source = tmp_path / "card.json"
    source.write_text(json.dumps(card), encoding="utf-8")
    assert cli(target, "record", "--image", str(image), "--card", str(source)).returncode != 0
    args = ["select", "--selection-id", "series-1", "--selection-evidence", "Выбран второй",
            "--image", str(image), "--card", str(source)]
    assert cli(target, *args).returncode != 0
    assert not target.exists()
    assert cli(target, *args, "--for-publication").returncode == 0
    assert len(history.read_history(target)) == 1
    assert cli(target, "reset", "--confirm").returncode == 0
    assert history.read_history(target) == []


def test_fresh_process_reads_only_selected_style_and_reset_needs_full_flag(tmp_path, card):
    profile = tmp_path / "profile"
    env = {**os.environ, "CODEX_HOME": str(profile)}
    target = profile / "skill-runs/svyaznye-oboi-iz-tem/style-exclusions.json"
    image = tmp_path / "panorama.png"
    image.write_bytes(b"whole canvas")
    choose(target, image, card)
    original = target.read_bytes()
    result = subprocess.run([sys.executable, str(SCRIPT), "list", "--json"],
                            env=env, capture_output=True, check=True)
    assert json.loads(result.stdout) == json.loads(original)
    assert cli(target, "reset", "--con").returncode != 0
    assert target.read_bytes() == original


def test_same_series_cannot_be_disguised_by_whitespace(tmp_path, card):
    image = tmp_path / "item"
    image.write_bytes(b"choice")
    path = tmp_path / "list.json"
    first = choose(path, image, card)
    path.write_text(json.dumps([first, dict(first, selection_id=" series-1 ")]), encoding="utf-8")
    with pytest.raises(ValueError):
        history.read_history(path)
