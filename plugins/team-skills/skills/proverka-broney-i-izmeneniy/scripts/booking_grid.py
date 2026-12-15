"""Строит PNG из одного городского снимка check-booking.ps1 -BookingGrid."""
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DAY = timedelta(days=1)
MONTHS = "янв фев мар апр май июн июл авг сен окт ноя дек".split()
WEEKDAYS = "пн вт ср чт пт сб вс".split()
INK, MUTED, LINE = "#142D46", "#47627B", "#CFDEE4"
STYLES = {
    "Free": ("Окно в расписании", "#E1F6EC"),
    "Stay": ("Проживание", "#1266AB"),
    "Guest": ("Бронь", "#087970"),
    "Cleaning": ("Уборка", "#FFBB4D"),
    "Blocked": ("Блокировка", "#53627A"),
    "InternalStay": ("Внутреннее проживание", "#7251AE"),
    "Unknown": ("Неясно", "#B44258"),
}
PAD, TOP, TRACK = 26, 192, 42


def font(size, bold=False):
    for name in (("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf") if bold else
                 ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    raise OSError("Нужен шрифт Segoe UI, DejaVu Sans или Arial с кириллицей.")


def intervals(unit, start, end):
    requests = unit["Requests"]
    if not isinstance(requests, list) or len(requests) != unit["RequestCount"]:
        raise ValueError("Неполный список заявок.")
    for row in requests:
        a = datetime.fromisoformat(row["IN_TM"]) if row["IN_TM"] else None
        b = datetime.fromisoformat(row["OUT_TM"]) if row["OUT_TM"] else None
        kind = row["Kind"]
        status = (row["STATUS_NAME"] or "").strip().casefold()
        if not status or kind not in ("Guest", "InternalStay", "Cleaning", "Blocked"):
            kind = "Unknown"
        elif kind == "Guest" and status == "заселение":
            kind = "Stay"
        if not a or not b or b <= a:
            kind = "Unknown"
            a, b = a or start, b or end
            if b < a:
                a, b = b, a
            elif a == b:
                a, b = start, end
        label = STYLES[kind][0]
        if kind == "Cleaning" and "прогноз" in status:
            label = "Уборка (план)"
        yield a, b, kind, label


def render(data):
    start, end, now = (datetime.fromisoformat(data[k]) for k in ("WindowStart", "WindowEnd", "DB_TIME"))
    units = data["Apartments"]
    if not units or len(units) != data["ApartmentCount"] or len({u["ID"] for u in units}) != len(units):
        raise ValueError("Неполный или неоднозначный список квартир.")
    if not start < end <= start + 90 * DAY:
        raise ValueError("Неверные границы периода.")

    small, regular, strong = font(15), font(17), font(17, True)
    span = end - start
    width = max(1200, round(192 * (span / DAY)))

    def x(moment):
        return round(width * (moment - start) / span)

    rows = []
    left = 308
    for unit in units:
        address = (unit["Address"] or "").strip() or f"Квартира №{unit['ID']}"
        left = max(left, round(strong.getlength(address)) + 48)
        bars, notes, lane_ends = [], [], []
        for a, b, kind, label in sorted(intervals(unit, start, end)):
            # Общая граница допустима на одной полосе. Пересечение требует второй.
            lane = next((i for i, t in enumerate(lane_ends) if t <= a), len(lane_ends))
            if lane == len(lane_ends):
                lane_ends.append(b)
            lane_ends[lane] = b
            lo = max(0, min(width - 1, x(a)))
            hi = max(lo + 1, min(width, x(b)))
            full = f"{a:%d.%m %H:%M} – {b:%d.%m %H:%M}"
            times = f"{a:%H:%M}–{b:%H:%M}" if a.date() == b.date() else full
            if a < start:
                times = f"до {b:%H:%M}" if b <= end else label
            elif b > end:
                times = f"с {a:%H:%M}"
            before, after = ("‹  " if a < start else ""), ("  ›" if b > end else "")
            options = [label, "?"] if kind == "Unknown" else [f"{label}    {full}", full, times]
            captions = (before + t + after for t in options)
            caption = next((s for s in captions if small.getlength(s) + 12 <= hi - lo), "")
            if not caption or (kind == "Cleaning" and label not in caption):
                when = f"{a:%d.%m} {a:%H:%M}–{b:%H:%M}" if a.date() == b.date() else full
                note = label if kind == "Unknown" else f"{label}   {when}"
                notes.append(note)
                left = max(left, round(small.getlength(note)) + 48)
            bars.append((lo, hi, lane, kind, caption))
        height = max(16 + TRACK * max(1, len(lane_ends)), 36 + 21 * len(notes))
        rows.append((address, notes, bars, len(lane_ends), height))

    right = left + width
    bottom = TOP + sum(row[-1] for row in rows)
    image = Image.new("RGB", (right + PAD, bottom + 56), "white")
    draw = ImageDraw.Draw(image)

    def text(xy, value, face=regular, color=INK, anchor="lm"):
        draw.text(xy, value, font=face, fill=color, anchor=anchor)

    draw.rectangle((0, 0, image.width, 74), fill=INK)
    text((PAD, 35), f"{data['City']}   /   Шахматка квартир", font(28, True), "white")
    text((right, 23), f"{start:%d.%m.%Y %H:%M}   —   {end:%d.%m.%Y %H:%M}", strong, "white", "rm")
    text((right, 51), f"Снимок eHous   ·   DB_TIME  {now:%d.%m.%Y %H:%M:%S}", small, "#C6DDEB", "rm")
    pos = PAD
    for label, color in STYLES.values():
        draw.rounded_rectangle((pos, 94, pos + 23, 110), 4, color, outline=LINE if color == STYLES["Free"][1] else None)
        text((pos + 32, 101), label)
        pos += 64 + round(regular.getlength(label))

    draw.rectangle((PAD, 128, right, TOP), "#F0F5F9")
    text((PAD + 12, 159), f"Квартиры   ·   {len(rows)}", strong)
    y = TOP
    for address, notes, _, _, height in rows:
        center = y + height // 2 - 1
        text((PAD + 12, center - 10 * len(notes)), address, strong)
        for i, note in enumerate(notes):
            text((PAD + 12, center - 10 * len(notes) + 22 + i * 21), note, small, MUTED)
        draw.rectangle((left, y, right - 1, y + height - 1), STYLES["Free"][1])
        draw.line((PAD, y, right, y), LINE)
        y += height

    day = start.replace(hour=0, minute=0, second=0, microsecond=0)
    # Короткие окна между выездом и заездом тоже должны иметь видимую шкалу.
    step = next(m for m in (1, 5, 15, 30, 60, 120, 180, 360) if width * timedelta(minutes=m) / span >= 46)
    while day < end:
        lo, hi = left + max(0, x(day)), left + min(width, x(day + DAY))
        if hi - lo >= 92:
            title = f"{day.day} {MONTHS[day.month - 1]}  ·  {WEEKDAYS[day.weekday()]}"
            text(((lo + hi) // 2, 147), title, strong, INK, "mm")
        for minute in range(0, 1440, step):
            moment = day + timedelta(minutes=minute)
            tick = left + x(moment)
            if left <= tick < right:
                draw.line((tick, 128 if not minute else 163, tick, bottom), "#AAC5CC" if not minute else "#D2EAE2")
                if tick + (45 if step < 60 else 25) <= right:
                    text((tick + 4, 176), moment.strftime("%H:%M" if step < 60 else "%H"), small, MUTED)
        day += DAY

    y = TOP
    for _, _, bars, lanes, height in rows:
        # Зелёный фон оставляем только там, где ни на одном уровне нет события.
        for lo, hi, *_ in bars:
            draw.rectangle((left + lo, y + 1, left + hi - 1, y + height - 1), "white")
        for lo, hi, lane, kind, caption in bars:
            x1, x2 = left + lo, left + hi - 1
            top = y + (height - lanes * TRACK) // 2 + 2 + lane * TRACK
            draw.rectangle((x1, top, x2, top + TRACK - 5), STYLES[kind][1])
            if x2 - x1 >= 3:
                draw.line((x1, top, x1, top + TRACK - 5), "white")
            text(((x1 + x2) // 2, top + 18), caption, small, INK if kind == "Cleaning" else "white", "mm")
        y += height
    draw.line((PAD, bottom, right, bottom), LINE)
    text((PAD, bottom + 26), "Окно в расписании не гарантирует готовность к заезду.     ‹  ›   Заявка продолжается за краем графика.", small, MUTED)
    text((right, bottom + 26), "Время по часам eHous", small, MUTED, "rm")
    return image


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Передайте путь к выходному PNG и снимок BookingGrid через стандартный ввод.")
    output = Path(sys.argv[1])
    try:
        picture = render(json.loads(sys.stdin.buffer.read().decode("utf-8-sig")))
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        sys.exit(f"Проверьте полноту снимка eHous и границы периода. {error}")
    picture.save(output, format="PNG")
    print(output.resolve())
