"""Подготовить кадры для просмотра всех стыков короткого монтажа в исходном масштабе."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import tempfile

from build import Fail, ffmpeg, ffprobe_json, fmt_tc


def read_lengths(reports):
    fps = None
    lengths = []
    for path in reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        if not report["checks"] or not all(item["ok"] is True for item in report["checks"]):
            raise ValueError(f"Сначала исправьте ошибки сборки по отчёту {path.name}.")
        rate = report["settings"]["fps"]
        if type(rate) is not int or rate <= 0 or (fps is not None and rate != fps):
            raise ValueError("Для общей шкалы нужна одинаковая частота кадров во всех частях.")
        fps = rate
        if not report["segments"]:
            raise ValueError("Пустой список оставленных эпизодов.")
        for row in report["segments"]:
            frames = row["frames"]
            if row["speed"] != 1 or type(frames) is not int or frames < 1:
                raise ValueError("Нужны оставленные эпизоды на 1× с измеренным количеством кадров.")
            lengths.append(frames)
    return fps, lengths


def review_points(lengths, fps):
    """Номера кадров с нуля. Контекст всегда остаётся в пределах своего эпизода."""
    points = [("Начало", [0])]
    boundary = 0
    for left, right in zip(lengths, lengths[1:]):
        boundary += left
        before, after = boundary - 1, boundary
        margin = max(1, round(fps / 2))
        points.append((f"Стык {fmt_tc(boundary / fps)}",
                       [max(boundary - left, before - margin), before,
                        after, min(boundary + right - 1, after + margin)]))
    return points + [("Конец", [sum(lengths) - 1])]


def extract(video, reports, out):
    if out.exists():
        raise ValueError("Для контрольных кадров укажите новую папку.")
    fps, lengths = read_lengths(reports)
    info = ffprobe_json(["-select_streams", "v:0", "-count_packets", "-show_entries",
                         "stream=avg_frame_rate,nb_read_packets", str(video)])["streams"][0]
    count = sum(lengths)
    measured_fps = Fraction(info["avg_frame_rate"])
    # Контейнер может округлить метки времени при склейке совместимых отрезков.
    if (measured_fps <= 0 or int(info["nb_read_packets"]) != count
            or abs(count / measured_fps - count / fps) > 1 / fps):
        raise ValueError("Частота или число кадров готового файла расходятся с отчётами.")
    points = review_points(lengths, fps)
    frames = sorted({n for _, numbers in points for n in numbers})
    select = "+".join(f"eq(n,{n})" for n in frames)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp)
        ffmpeg(["-i", str(video), "-map", "0:v:0", "-vf", f"select='{select}'", "-an",
                "-fps_mode", "passthrough", "-frames:v", str(len(frames)), "-threads", "2",
                str(stage / "%08d.png")], "кадры по обе стороны стыков")
        images = sorted(stage.glob("*.png"))
        if len(images) != len(frames):
            raise ValueError("Не удалось извлечь все контрольные кадры.")
        out.mkdir()
        for image, n in zip(images, frames):
            image.rename(out / f"{n:08d}.png")
    lines = ["Номера кадров с нуля. Для стыка указаны контекст, последний кадр слева, "
             "первый справа и контекст следующего эпизода."]
    lines.extend(f"{name} — " + ", ".join(f"{n:08d}.png" for n in numbers)
                 for name, numbers in points)
    (out / "стыки.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Кадры готовы для просмотра. Стыков: {len(lengths) - 1}. Папка: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--video", required=True, type=Path)
    parser.add_argument("--reports", required=True, nargs="+", type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        extract(args.video, args.reports, args.out)
    except (Fail, OSError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError) as exc:
        parser.exit(1, f"{exc}\n")
