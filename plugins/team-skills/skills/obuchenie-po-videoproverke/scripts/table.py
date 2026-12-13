"""Локальная сборка таблицы согласования. Требуются Python 3.11+ и Pillow."""

import argparse
import base64
import json
import re
from collections import Counter
from html import escape
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image, ImageOps


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_fields(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "В объекте JSON повторяется имя поля.")
    return obj


def normalize(text):
    return " ".join(text.casefold().split())


def check_fields(obj, required, other):
    require(isinstance(obj, dict) and obj.keys() == required | other, "Неверный набор полей.")
    for key in required:
        require(isinstance(obj[key], str) and obj[key].strip(), f"В поле {key} нужен текст.")


def validate_lesson(lesson, number):
    check_fields(lesson, {"kind", "key", "caption", "mechanism", "check", "source"}, {"url"})
    kind, url = lesson["kind"], lesson["url"]
    require(kind in {"устранение", "предотвращение", "самопроверка"}, f"№ {number} — неизвестная цель.")
    require(isinstance(url, str), f"№ {number} — поле url должно быть строкой.")
    if url:
        parts = urlsplit(url)
        require(parts.scheme in {"https", "http"} and parts.hostname and not re.search(r"[\s\\]", url),
                f"№ {number} — требуется ссылка HTTP или HTTPS.")


def count_lesson(lesson, group, number, seen, counts):
    slot = normalize(group), lesson["kind"]
    counts[slot] += 1
    require(counts[slot] <= 3, f"№ {number} — уже есть три приёма этой цели для данного класса.")
    for field in ("key", "caption"):
        value = field, normalize(lesson[field])
        require(value not in seen, f"№ {number} — повтор приёма или реплики.")
        seen.add(value)


def load(path, *, exclude=()):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_fields)
    check_fields(data, set(), {"version", "rows"})
    require(type(data["version"]) is int and data["version"] > 0, "Нужен положительный номер версии.")
    require(isinstance(data["rows"], list) and data["rows"], "Нужен непустой список остановок.")
    frames, files, seen, counts, last = {}, set(), set(), Counter(), ""
    root = path.resolve().parent
    for row in data["rows"]:
        check_fields(row, {"time", "group", "finding", "frame"}, {"id", "note", "lesson"})
        number, stamp, lesson = row["id"], row["time"], row["lesson"]
        require(type(number) is int and number > 0 and number not in frames, "Проверьте номера остановок.")
        require(re.fullmatch(r"[0-9]{2}(:[0-5][0-9]){2}\.[0-9]{3}", stamp)
                and stamp >= last, f"№ {number} — проверьте время и хронологию.")
        last = stamp
        frame = Path(row["frame"])
        file = (root / frame).resolve()
        require(not frame.is_absolute() and file.is_relative_to(root) and file.is_file(),
                f"№ {number} — нужен локальный кадр в папке таблицы или её подпапке.")
        stat = file.stat()
        identity = stat.st_dev, stat.st_ino
        require(identity not in exclude, f"№ {number} — у двух версий общий файл кадра.")
        files.add(identity)
        frames[number] = file.read_bytes()
        require(isinstance(row["note"], str), f"№ {number} — поле note должно быть строкой.")
        if lesson is None:
            require(row["note"].strip(), f"№ {number} — поясните отсутствие приёма.")
            continue
        validate_lesson(lesson, number)
        count_lesson(lesson, row["group"], number, seen, counts)
    return data, frames, files


def image_png(raw, number):
    # Встроить только пиксели, без метаданных съёмки и повторного сжатия с потерями.
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG"]) as image:
            require(not getattr(image, "is_animated", False), f"№ {number} — нужен одиночный кадр.")
            pixels = ImageOps.exif_transpose(image).convert("RGBA")
            pixels.info.clear()
            buffer = BytesIO()
            pixels.save(buffer, format="PNG")
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValueError(f"№ {number} — не удалось прочесть кадр JPEG или PNG.") from error
    return buffer.getvalue()


def image_uri(raw, number):
    return "data:image/png;base64," + base64.b64encode(image_png(raw, number)).decode("ascii")


def render_row(row, raw):
    number = row["id"]
    left = (f'<strong>№ {number} · {row["time"]}</strong>'
            f'<img alt="Кадр № {number}" src="{image_uri(raw, number)}">'
            f'{escape(row["finding"])}<p>Класс — {escape(row["group"])}</p>')
    right = ""
    if row["lesson"]:
        text = {k: escape(v) for k, v in row["lesson"].items()}
        source = text["source"]
        if text["url"]:
            source = f'<a href="{text["url"]}" rel="noreferrer">{source}</a>'
        right = (f'<strong>{text["caption"]}</strong>'
                 f'<p>{text["kind"].capitalize()} — {text["mechanism"]}</p>'
                 f'<p>Проверка — {text["check"]}</p><p>Источник — {source}</p>')
    if row["note"]:
        right += f'<p>{escape(row["note"])}</p>'
    return f"<tr><td>{left}</td><td>{right}</td></tr>"


HEADER = """<!doctype html><html lang="ru"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Остановки для согласования</title>
<style>
body{max-width:1000px;margin:auto;font:16px/1.42 system-ui;color:#193440}
table{border-collapse:collapse;width:100%;table-layout:fixed;overflow-wrap:anywhere}
caption{padding:1em;text-align:left;font-size:1.2em;font-weight:bold}
th,td{padding:clamp(6px,2vw,18px);text-align:left;vertical-align:top;border:1px solid #d0dddd}
th{background:#124452;color:white}tr{break-inside:avoid}tr:nth-child(even){background:#f0f7f7}
img{display:block;width:100%;margin:.6em auto}a{color:#075964}p{margin:.6em 0 0;font-size:.94em}
</style><body><table>"""


def build(input_path, output_path, previous=None, change=None):
    require((previous is None) == (change is None), "Укажите --previous и --change вместе.")
    current, frames, files = load(Path(input_path))
    if previous is not None:
        require(Path(input_path).resolve().parent != Path(previous).resolve().parent,
                "Храните версии в разных папках.")
        old, originals, _ = load(Path(previous), exclude=files)
        require(current["version"] > old["version"], "Повысьте номер версии.")
        require(type(change) is int and change in originals, "Нет указанной остановки.")
        require(list(frames) == list(originals), "Изменились номера или порядок остановок.")
        for row, before in zip(current["rows"], old["rows"]):
            number = row["id"]
            if number != change:
                require(row == before and frames[number] == originals[number],
                        f"№ {number} — изменены данные или кадр другой остановки.")
    rows = "".join(render_row(row, frames[row["id"]]) for row in current["rows"])
    page = (HEADER + f'<caption>Остановки для согласования · версия {current["version"]}</caption>'
            '<thead><tr><th>Что обнаружено</th><th>Что изменить в уборке</th></tr></thead>'
            f'<tbody>{rows}</tbody></table></body></html>')
    with Path(output_path).open("x", encoding="utf-8") as output:
        output.write(page)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Собрать таблицу согласования.")
    parser.add_argument("input_path", type=Path, help="Входной JSON")
    parser.add_argument("output_path", type=Path, help="Новый файл HTML")
    parser.add_argument("--previous", type=Path, help="Предыдущий JSON с кадрами в отдельной папке")
    parser.add_argument("--change", type=int, help="Номер заменяемой остановки")
    try:
        build(**vars(parser.parse_args()))
    except FileExistsError:
        parser.exit(1, "Файл уже существует. Выберите новое имя.\n")
    except OSError:
        parser.exit(1, "Проверьте доступ к входным файлам и папке результата.\n")
    except json.JSONDecodeError as error:
        parser.exit(1, f"Ошибка JSON в строке {error.lineno}, столбце {error.colno}.\n")
    except ValueError as error:
        parser.exit(1, f"Таблица не собрана. {error}\n")
