"""Календарь тем для обоев из проверенной подборки. Сеть и генератор не использует."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from html import escape
from pathlib import Path
from urllib.parse import urlsplit


def day(value):
    if not isinstance(value, str) or date.fromisoformat(value).isoformat() != value:
        raise ValueError(f"Нужна дата ГГГГ-ММ-ДД, получено {value!r}")
    return value


def key(text):
    return " ".join(text.casefold().split())


def source_status(source, target):
    if not isinstance(source, dict) or set(source) != {"url", "basis", "date"}:
        raise ValueError("Для каждого источника нужны url, basis и date")
    url, basis, stamp = source["url"], source["basis"], source["date"]
    if not all(isinstance(item, str) for item in (url, basis, stamp)):
        raise ValueError("Поля источника должны быть строками")
    parts = urlsplit(url)
    if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
            or "\\" in url or any(c.isspace() or ord(c) < 32 for c in url)):
        raise ValueError("Нужна открытая ссылка на страницу источника")
    if basis in ("page", "annual"):
        if basis == "annual":
            day("2000-" + stamp)  # 29 февраля тоже допустимо.
            return "совпадает" if stamp == target[5:] else "расхождение"
        if day(stamp) == target:
            return "совпадает"
        return "другой год" if stamp[:4] != target[:4] else "расхождение"
    if basis not in ("snippet", "conflict"):
        raise ValueError("Неизвестный вид свидетельства")
    if stamp:
        day(stamp)
    return "фрагмент" if basis == "snippet" else "расхождение"


def build(data):
    if not isinstance(data, dict) or set(data) != {"days", "events"}:
        raise ValueError("Нужны дни с числом тем и список событий")
    days = data["days"]
    if not isinstance(days, dict) or not days or not isinstance(data["events"], list):
        raise ValueError("Проверьте days и events")
    for value, count in days.items():
        day(value)
        if type(count) is not int or count < 1:
            raise ValueError(f"{value} — нужно целое положительное число тем")
    groups = {d: {} for d in sorted(days)}
    for item in data["events"]:
        required = {"day", "name", "place", "kind", "sources"}
        if not isinstance(item, dict) or set(item) - {"chosen"} != required:
            raise ValueError("Проверьте поля события")
        target = day(item["day"])
        if target not in days:  # При сужении диапазона исключается и прежний выбор.
            continue
        if not all(isinstance(item[k], str) and item[k].strip() for k in ("name", "place", "kind")):
            raise ValueError("Не хватает названия, места или типа")
        if type(item.get("chosen", False)) is not bool:
            raise ValueError("Для chosen допустимы только true и false")
        if not isinstance(item["sources"], list) or not item["sources"]:
            raise ValueError("У каждого события должна быть ссылка")
        identity = (key(item["name"]), key(item["place"]))
        group = groups[target]
        if identity not in group:
            group[identity] = dict(item, code=f"{target}.{len(group) + 1:02d}", sources=[], chosen=False)
        row = group[identity]
        if key(row["kind"]) != key(item["kind"]):
            raise ValueError(f"Уточните статус события {row['code']}")
        row["chosen"] |= item.get("chosen", False)
        for source in item["sources"]:
            source_status(source, target)
            if source not in row["sources"]:
                row["sources"].append(source)
    result = {}
    for d, group in groups.items():
        rows = list(group.values())
        for row in rows:
            evidence = {source_status(s, d) for s in row["sources"]}
            row["confirmed"] = "совпадает" in evidence and "расхождение" not in evidence
            if row["chosen"] and not row["confirmed"]:
                raise ValueError(f"Для {row['code']} нет согласованной даты")
        if sum(r["chosen"] for r in rows) > days[d]:
            raise ValueError(f"{d} — ранее выбрано больше разрешённого числа тем")
        result[d] = (days[d], rows)
    return result


def selection(groups, codes):
    known = {r["code"] for _, rows in groups.values() for r in rows}
    if set(codes) - known or len(set(codes)) != len(codes):
        raise ValueError("Есть неизвестные или повторные коды")
    chosen = []
    for d, (count, rows) in groups.items():
        matches = [r for r in rows if r["code"] in codes]
        if len(matches) != count or any(not r["confirmed"] for r in matches):
            raise ValueError(f"{d} — выберите ровно {count} тем с подтверждённой датой")
        chosen.extend(matches)
    return chosen


def entry(row):
    checked = " checked" if row["chosen"] else ""
    if not row["confirmed"]:
        checked = " disabled"
    links = []
    for n, source in enumerate(row["sources"], 1):
        label = source_status(source, row["day"])
        links.append(f'<a href="{escape(source["url"])}" target="_blank" rel="noreferrer">'
                     f'{n}. {label} {escape(source["date"])}</a>')
    state = "Дата подтверждена" if row["confirmed"] else "Дата требует проверки"
    return (f'<article><label><input type="checkbox" value="{row["code"]}"{checked}>'
            f'<code>{row["code"]}</code> <strong>{escape(row["name"])}</strong></label>'
            f'<div><span>{escape(row["place"])}</span> · {escape(row["kind"])} · {state}</div>'
            f'<div>{" · ".join(links)}</div></article>')


def render(groups):
    days = []
    for d, (count, rows) in groups.items():
        available = sum(r["confirmed"] for r in rows)
        notice = (f"<p>Подтверждено только {available} из необходимых {count}. Дополните подборку.</p>"
                  if available < count else "")
        days.append(f'<section data-count="{count}" data-date="{d}">'
                    f'<h2>{date.fromisoformat(d):%d.%m.%Y} <small></small></h2>{notice}'
                    + "".join(entry(row) for row in rows) + "</section>")
    template = Path(__file__).resolve().parents[1] / "assets/holiday-calendar.html"
    return template.read_text(encoding="utf-8").replace("<!--days-->", "\n".join(days))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument("--out", type=Path)
    actions.add_argument("--choose", nargs="+")
    args = parser.parse_args()
    if not args.input.is_absolute() or (args.out and not args.out.is_absolute()):
        parser.error("Нужны абсолютные пути в рабочей папке")
    try:
        groups = build(json.loads(args.input.read_text(encoding="utf-8-sig")))
        if args.out:
            html = render(groups)
            with args.out.open("x", encoding="utf-8") as file:
                file.write(html)
        else:
            print(json.dumps(selection(groups, args.choose), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(1, f"Не удалось подтвердить подборку — {error}\n")


if __name__ == "__main__":
    main()
