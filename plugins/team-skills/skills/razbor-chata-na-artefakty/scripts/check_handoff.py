"""Сверить покрытие реестра и вывести пары для проверки смысла. Файлы не меняет."""

import argparse
import hashlib
import re
import sys
from pathlib import Path

import check_registry


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:16]


def compare(statements, lines, mapping):
    """Номера относятся к физическим строкам готового задания, начиная с 1."""
    problems, seen, linked = [], set(), set()
    for i, entry in enumerate(mapping, 1):
        fields = entry.split()
        if not fields:
            continue
        tag, *refs = fields
        if not re.fullmatch(r"[+?x0]\d{3}", tag) or not refs:
            problems.append(f"Строка сверки {i} — нужны статус, номер и привязка.")
            continue
        status, number = tag[0], tag[1:]
        if number not in statements:
            problems.append(f"{tag} — в реестре нет этого номера.")
            continue
        actual, text = statements[number]
        if actual == "0":
            problems.append(f"{tag} — предложение без реакции в задание не входит.")
            continue
        if status != actual:
            problems.append(f"{tag} — в реестре другой статус ({actual}).")
            continue
        if number in seen:
            problems.append(f"{tag} — привязка повторена. Укажите все строки вместе.")
            continue
        seen.add(number)
        print(f"{tag} · {text}")
        if refs[0] == "-":
            if status != "+" or len(refs) < 2:
                problems.append(f"{tag} — исключить можно только фоновый факт с объяснением.")
            else:
                print("  Проверить обоснование пропуска:", " ".join(refs[1:]))
            continue
        for ref in refs:
            if not re.fullmatch(r"[1-9][0-9]*", ref) or len(ref) > len(str(len(lines))):
                problems.append(f"{tag} — неверный номер строки задания.")
                continue
            index = int(ref)
            if index > len(lines) or not lines[index - 1].strip():
                problems.append(f"{tag} — строка {index} пуста или отсутствует.")
                continue
            linked.add(index)
            print(f"  {index} · {lines[index - 1]}")
    for number, (status, text) in statements.items():
        if status != "0" and number not in seen:
            problems.append(f"Нет привязки {status}{number} — {text}")
    for i, line in enumerate(lines, 1):
        if line.strip() and i not in linked:
            print(f"Проверить отдельно строку {i} без привязки · {line}")
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("registry", type=Path, help="Вычитанный реестр")
    parser.add_argument("handoff", type=Path, help="Готовое задание")
    parser.add_argument("sha256", help="Первые 16 знаков хеша из проверки реестра")
    args = parser.parse_args()
    try:
        source = args.registry.read_bytes()
        if digest(source) != args.sha256:
            print("Реестр изменился. Повторите проверку между фазами.")
            return 1
        report = check_registry.analyze(source.decode("utf-8").split("\n"))
        if (check_registry.selftest() or not report["total"] or report["problems"]
                or report["doubts"] or report["compacted"]):
            print("Шлюз закрыт. Вернитесь к проверке реестра.")
            return 1
        data = args.handoff.read_bytes()
        lines = data.decode("utf-8").splitlines()
        if not any(line.strip() for line in lines):
            print("Задание пусто. Проверьте, что именно передаёте.")
            return 1
        problems = compare(report["statements"], lines, sys.stdin)
    except (OSError, UnicodeError) as error:
        print(f"Не удалось выполнить сверку — {error}")
        return 2
    if problems:
        print(*problems, sep="\n")
        return 1
    print(f"Привязки проверены. Задание sha256:{digest(data)}. Смысл и полноту условий сверьте отдельно.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
