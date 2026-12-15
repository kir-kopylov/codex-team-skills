"""Проверка расчётов в примерах. Выполнение навыка проверяется отдельной пробой."""

import re
from decimal import Decimal

import pytest

from conftest import SKILLS_DIR

EXAMPLES = SKILLS_DIR / "obnovlenie-svyazannyh-otchetov" / "examples"
SPACES = " \u00a0\u202f"
MONEY = re.compile(r"(?:[0-9]{1,3}(?:[ \u00a0\u202f][0-9]{3})+|[0-9]+)(?:[,.][0-9]{1,2})?")


def amount(cell: str) -> Decimal:
    value = cell.strip().removesuffix("₽").strip()
    assert MONEY.fullmatch(value), f"Недопустимая сумма {cell!r}"
    return Decimal(value.translate(str.maketrans("", "", SPACES)).replace(",", "."))


def example(number: int) -> tuple[str, str]:
    text = (EXAMPLES / f"good-{number:02d}.md").read_text(encoding="utf-8")
    inputs, result = text.split("## Ожидаемое Поведение")
    return inputs.split("## Вход")[1], result.split("## Нельзя")[0]


def table(text: str) -> dict[str, tuple[Decimal, Decimal]]:
    lines = [line.strip() for line in text.splitlines() if line.strip().startswith("|")]
    header, _, *rows = lines
    assert [c.strip() for c in header.strip("|").split("|")[1:]] == ["Было", "Стало"]
    actual = {}
    for row in rows:
        key, before, after = (cell.strip() for cell in row.strip("|").split("|"))
        assert key not in actual, f"Повтор строки {key}"
        actual[key] = (amount(before), amount(after))
    return actual


def check_table(text: str, expected: dict) -> None:
    actual = table(text)
    assert actual.keys() == expected.keys()
    for key, pair in expected.items():
        assert actual[key] == pair, f"{key} — получено {actual[key]}, ожидалось {pair}"


def replace_cell(text: str, label: str, column: int, value: str) -> str:
    lines = text.splitlines()
    for i, line in enumerate(lines):
        cells = line.strip().split("|")
        if len(cells) == 5 and cells[1].strip() == label:
            cells[2 + column] = f" {value} "
            lines[i] = "|".join(cells)
            return "\n".join(lines)
    pytest.fail(f"Строка не найдена — {label}")


def check_payout(inputs: str, result: str) -> None:
    def read(label: str) -> Decimal:
        match = re.search(label + r"\s+([0-9 \u00a0\u202f,.]+)\s*₽", inputs)
        assert match, label
        return amount(match[1])

    expense = (read("вместо"), read("в размере"))
    revenue, paid = read("Выручка"), read("уже перечислено")
    bases = tuple(revenue - value for value in expense)
    shares = []
    for label in ("партнёру начисляется", "оператор получает", "сотрудник —"):
        match = re.search(label + r"\s+([0-9]+)%", inputs)
        assert match, label
        shares.append(tuple(base * int(match[1]) / 100 for base in bases))
    assert tuple(map(sum, zip(*shares))) == bases
    due = tuple(accrued - paid for accrued in shares[0])
    check_table(result, {
        "Расход Р7": expense, "База": bases,
        "Начислено партнёру": shares[0], "Начислено оператору": shares[1],
        "Начислено сотруднику": shares[2], "Выплачено партнёру": (paid, paid),
        "К выплате партнёру": due,
    })
    delta = re.search(r"увеличение\s+остатка на ([0-9 \u00a0\u202f,.]+) ₽", result)
    assert delta and amount(delta[1]) == due[1] - due[0]


def test_corrected_expense_changes_accrual_but_not_payment():
    check_payout(*example(1))


@pytest.mark.parametrize("space", ["", "\u00a0", "\u202f"])
def test_group_separator_does_not_change_payout(space):
    inputs, result = example(1)
    check_payout(inputs, replace_cell(result, "К выплате партнёру", 1, f"16{space}600,00"))


@pytest.mark.parametrize(("first", "second", "which"), [
    ("Начислено партнёру", "Начислено оператору", 1),
    ("Выплачено партнёру", "К выплате партнёру", 1),
    ("К выплате партнёру", "К выплате партнёру", 0),
])
def test_same_numbers_under_wrong_labels_are_rejected(first, second, which):
    inputs, result = example(1)
    data = table(result)
    left, right = data[first][which], data[second][1]
    assert left != right
    broken = replace_cell(replace_cell(result, first, which, str(right)), second, 1, str(left))
    with pytest.raises(AssertionError, match=first):
        check_payout(inputs, broken)


def test_wrong_final_balance_is_rejected():
    inputs, result = example(1)
    with pytest.raises(AssertionError, match="К выплате партнёру"):
        check_payout(inputs, replace_cell(result, "К выплате партнёру", 1, "17 400"))


def test_revenue_is_checked_by_month_even_when_total_matches():
    inputs, result = example(2)
    orders = re.search(r"на ([\d \u00a0\u202f,.]+) и ([\d \u00a0\u202f,.]+) ₽", inputs)
    june_parts = re.search(r"учтено ([\d \u00a0\u202f,.]+) и ([\d \u00a0\u202f,.]+) ₽", inputs)
    assert orders and june_parts
    total = sum(map(amount, orders.groups()))
    june = sum(map(amount, june_parts.groups()))
    expected = {"Июнь": (june, 0), "Июль": (total - june, total), "За оба месяца": (total, total)}
    check_table(result, expected)
    wrong = replace_cell(replace_cell(result, "Июнь", 1, "1 000"), "Июль", 1, "12 000")
    with pytest.raises(AssertionError, match="Июнь"):
        check_table(wrong, expected)


def test_exception_changes_only_one_object_and_advance_is_counted_once():
    inputs, result = example(3)
    change = re.search(r"с ([\d \u00a0\u202f,.]+) до ([\d \u00a0\u202f,.]+) ₽", inputs)
    fixed = re.search(r"Б3 остаётся на ([\d \u00a0\u202f,.]+) ₽", inputs)
    advance = re.search(r"аванс ([\d \u00a0\u202f,.]+) ₽", inputs)
    assert change and fixed and advance
    a = tuple(map(amount, change.groups()))
    b, paid = amount(fixed[1]), amount(advance[1])
    expected = {
        "Акт А3": a, "Акт Б3": (b, b), "Общий аванс": (paid, paid),
        "К выплате": tuple(value + b - paid for value in a),
    }
    check_table(result, expected)
    with pytest.raises(AssertionError, match="К выплате"):
        check_table(replace_cell(result, "К выплате", 1, str(a[1] + b - 2 * paid)), expected)
