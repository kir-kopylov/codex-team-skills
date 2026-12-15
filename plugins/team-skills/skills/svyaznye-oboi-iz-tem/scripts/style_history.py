#!/usr/bin/env python3
"""Ведёт явный список стилей выбранных для публикации обоев и обнуляет его."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


CARD_FIELDS = {"style", "techniques", "composition", "palette_and_light", "typography", "evidence"}
RECORD_FIELDS = CARD_FIELDS | {
    "schema_version", "image_sha256", "recorded_at", "selection_id",
    "selection_evidence", "selected_for_publication",
}


def default_history() -> Path:
    root = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    return root / "skill-runs" / "svyaznye-oboi-iz-tem" / "style-exclusions.json"


def validate_card(card: object) -> dict:
    if not isinstance(card, dict) or set(card) != CARD_FIELDS:
        raise ValueError("Карточка должна содержать ровно шесть полей из описания формата")
    for key in CARD_FIELDS - {"techniques"}:
        if not isinstance(card[key], str) or not card[key].strip():
            raise ValueError(f"Поле {key} должно быть непустой строкой")
    techniques = card["techniques"]
    if not isinstance(techniques, list) or not techniques or any(
        not isinstance(item, str) or not item.strip() for item in techniques
    ):
        raise ValueError("Нужен непустой список конкретных приёмов")
    return card


def read_history(path: Path) -> list[dict]:
    try:
        raw = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        legacy = path.with_suffix(".jsonl")
        if legacy.exists() and legacy.stat().st_size:
            raise ValueError("Найден старый список всех генераций; сначала проверьте реальные выборы для публикации")
        return []
    try:
        records = json.loads(raw)
    except ValueError as error:
        raise ValueError("Список повреждён: требуется JSON-массив") from error
    if not isinstance(records, list):
        raise ValueError("Список должен быть JSON-массивом")
    selections = set()
    for number, record in enumerate(records, 1):
        try:
            if not isinstance(record, dict) or set(record) != RECORD_FIELDS:
                raise ValueError("Неверные поля записи")
            if type(record["schema_version"]) is not int or record["schema_version"] != 2:
                raise ValueError("Неизвестная версия формата")
            if record["selected_for_publication"] is not True:
                raise ValueError("В список допускается только выбранное для публикации изображение")
            for field in ("selection_id", "selection_evidence"):
                if not isinstance(record[field], str) or not record[field].strip():
                    raise ValueError(f"Отсутствует {field}")
            if record["selection_id"].strip() != record["selection_id"]:
                raise ValueError("Лишние пробелы в идентификаторе серии")
            if record["selection_id"] in selections:
                raise ValueError("У одной серии не может быть двух выбранных вариантов")
            selections.add(record["selection_id"])
            if not isinstance(record["image_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", record["image_sha256"]):
                raise ValueError("Некорректная контрольная сумма")
            if not isinstance(record["recorded_at"], str) or not record["recorded_at"].endswith("+00:00"):
                raise ValueError("Нужна отметка времени UTC")
            datetime.fromisoformat(record["recorded_at"])
            validate_card({key: record[key] for key in CARD_FIELDS})
        except (ValueError, TypeError) as error:
            raise ValueError(f"Список повреждён, запись {number}: {error}") from error
    return records


@contextmanager
def history_lock(path: Path):
    try:
        stream = path.open("x", encoding="utf-8")
    except FileExistsError:
        raise ValueError("Список занят другим процессом; изменение не выполнено") from None
    try:
        yield
    finally:
        stream.close()
        path.unlink()


def write_records(path: Path, records: list[dict]) -> None:
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                         dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(json.dumps(records, ensure_ascii=False, indent=2) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        temporary = None
        if read_history(path) != records:
            raise ValueError("Не удалось подтвердить сохранение списка")
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def select_image(path: Path, image: Path, card: dict, *, selection_id: str,
                 selection_evidence: str, for_publication: bool = False) -> dict:
    if for_publication is not True:
        raise ValueError("Нужен явный выбор пользователя для публикации")
    for value in (selection_id, selection_evidence):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("Нужны идентификатор серии и основание выбора для публикации")
    validate_card(card)
    digest = hashlib.sha256(image.read_bytes()).hexdigest()
    path.parent.mkdir(parents=True, exist_ok=True)
    lock = path.with_name(path.name + ".lock")
    # Эксклюзивное создание не позволяет двум записям затереть друг друга.
    with history_lock(lock):
        records = read_history(path)
        record = dict(card, schema_version=2, image_sha256=digest,
                      recorded_at=datetime.now(timezone.utc).isoformat(),
                      selection_id=selection_id.strip(),
                      selection_evidence=selection_evidence.strip(),
                      selected_for_publication=True)
        for index, existing in enumerate(records):
            if existing["selection_id"] == record["selection_id"]:
                if all(existing[key] == record[key] for key in RECORD_FIELDS - {"recorded_at"}):
                    return existing
                records[index] = record
                break
        else:
            records.append(record)
        write_records(path, records)
        return record


def reset_history(path: Path, *, confirmed: bool = False) -> Path | None:
    if confirmed is not True:
        raise ValueError("Обнуление требует прямой команды пользователя и --confirm")
    path.parent.mkdir(parents=True, exist_ok=True)
    with history_lock(path.with_name(path.name + ".lock")):
        backup = None
        if path.exists():
            raw = path.read_bytes()
            archive = path.parent / "archives"
            archive.mkdir(exist_ok=True)
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
            backup = archive / f"{path.stem}-{stamp}-{uuid4().hex[:8]}.json"
            with backup.open("xb") as stream:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
        write_records(path, [])
        return backup


def render_list(records: list[dict]) -> str:
    if not records:
        return "Список запрещённых стилей пуст."
    lines = ["Список отработавших и запрещённых стилей:"]
    for index, record in enumerate(records, 1):
        lines.extend([f"\n{index}. {record['style']}",
                      f"Выбранная работа: {record['selection_id']}", "Запрещённые приёмы:"])
        lines.extend(f"- {item}" for item in record["techniques"])
        for label, key in (("Композиция", "composition"), ("Цвет и свет", "palette_and_light"),
                           ("Надписи", "typography"), ("Видимые признаки", "evidence"),
                           ("Основание выбора", "selection_evidence")):
            lines.append(f"{label}: {record[key]}")
    return "\n".join(lines)


def absolute_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        raise argparse.ArgumentTypeError("Требуется абсолютный путь")
    return path


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--history", type=absolute_path, default=default_history())
    sub = parser.add_subparsers(dest="command", required=True)
    listing = sub.add_parser("list")
    listing.add_argument("--json", action="store_true")
    select = sub.add_parser("select", allow_abbrev=False)
    select.add_argument("--for-publication", required=True, action="store_true")
    select.add_argument("--selection-id", required=True)
    select.add_argument("--selection-evidence", required=True)
    select.add_argument("--image", required=True, type=absolute_path)
    select.add_argument("--card", required=True, type=absolute_path)
    reset = sub.add_parser("reset", allow_abbrev=False)
    reset.add_argument("--confirm", required=True, action="store_true")
    args = parser.parse_args()
    try:
        if args.command == "list":
            result = read_history(args.history)
            if not args.json:
                print(render_list(result))
                return
        elif args.command == "reset":
            backup = reset_history(args.history, confirmed=args.confirm)
            result = {"count": 0, "backup": str(backup) if backup else None}
        else:
            card = json.loads(args.card.read_text(encoding="utf-8-sig"))
            result = select_image(args.history, args.image, card,
                                  selection_id=args.selection_id,
                                  selection_evidence=args.selection_evidence,
                                  for_publication=args.for_publication)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Список не подтверждён: {error}\n")


if __name__ == "__main__":
    main()
