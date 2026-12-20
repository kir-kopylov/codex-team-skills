from __future__ import annotations

import copy
import importlib.util
import json
import py_compile

import pytest

from conftest import ROOT


SKILLS = ROOT / "plugins" / "team-skills" / "skills"
RASPISKA = SKILLS / "raspiska-o-poluchenii-deneg" / "scripts" / "build_raspiska.py"
PACKAGE = SKILLS / "remont-dogovor-i-raspiski" / "scripts" / "build_package.py"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_glue_scripts_compile(tmp_path) -> None:
    for path in (RASPISKA, PACKAGE):
        assert b"\x00" not in path.read_bytes()
        py_compile.compile(str(path), cfile=str(tmp_path / (path.stem + ".pyc")), doraise=True)


# Скрипты самодостаточны и импортируют python-docx на верхнем уровне (как
# build_ds.py), поэтому модули грузим после importorskip — без пакета тесты
# корректно скипаются.
pytest.importorskip("docx")

RASP = _load(RASPISKA, "build_raspiska")
PKG = _load(PACKAGE, "build_package")


def test_scripts_have_no_render_docx_path_import() -> None:
    # Самодостаточность: не должно быть runtime-импорта соседнего скилла по пути.
    for path in (RASPISKA, PACKAGE):
        src = path.read_text(encoding="utf-8")
        assert "render_docx.py" not in src
        assert "import importlib" not in src
        assert "parents[2]" not in src


# Расписка: чистая сборка структуры -----------------------------------------

RASPISKA_CFG = {
    "city": "г. Алматы",
    "date": "01.06.2026",
    "payer": "Заказчик Синтетический",
    "payee": "Исполнитель Синтетический",
    "amount_digits": "500 000",
    "amount_words": "пятьсот тысяч",
    "currency": "тенге",
    "purpose": "аванс за ремонт квартиры",
}


def _rasp(**overrides):
    cfg = copy.deepcopy(RASPISKA_CFG)
    cfg.update(overrides)
    return cfg


def test_raspiska_structure_has_amount_pair_and_parties() -> None:
    blocks = RASP.build_structure(_rasp())["blocks"]
    text = " ".join(b.get("text", "") for b in blocks if b.get("type") in {"title", "para"})
    assert "РАСПИСКА О ПОЛУЧЕНИИ ДЕНЕГ" in text
    assert "500 000 (пятьсот тысяч) тенге" in text  # цифры и пропись вместе
    assert "Заказчик Синтетический" in text and "Исполнитель Синтетический" in text


def test_raspiska_requires_words_with_digits() -> None:
    with pytest.raises(ValueError):
        RASP.build_structure(_rasp(amount_words=""))


def test_raspiska_keeps_empty_field_for_missing_payer() -> None:
    blocks = RASP.build_structure(_rasp(payer=""))["blocks"]
    sig = [b for b in blocks if b["type"] == "signature_table"][0]
    передал = sig["rows"][0][1]
    assert передал.startswith("____")


@pytest.mark.parametrize("purpose", ["аванс", "оплата этапа", "окончательный расчёт"])
def test_raspiska_payment_alone_cannot_make_claims(tmp_path, purpose) -> None:
    from docx import Document

    out = RASP.build(_rasp(purpose=purpose), tmp_path / "payment.docx")
    text = "\n".join(p.text for p in Document(out).paragraphs)
    assert purpose in text and "полностью" not in text and "претенз" not in text.lower()


@pytest.mark.parametrize("legacy", [True, False])
def test_raspiska_only_quotes_confirmed_words_once(tmp_path, legacy) -> None:
    from docx import Document

    statement = "По сумме аванса претензий нет. Качество работ ещё не проверял."
    out = RASP.build(_rasp(full_settlement=legacy, payee_statement=statement), tmp_path / "r.docx")
    paragraphs = [p.text for p in Document(out).paragraphs]
    assert [p for p in paragraphs if "претенз" in p] == [statement]
    assert not any("полностью" in p for p in paragraphs)


@pytest.mark.parametrize(("values", "field"), [
    ({"full_settlement": True}, "payee_statement"),
    ({"full_settlement": "false"}, "full_settlement"),
    ({"full_settlement": 1}, "full_settlement"),
    ({"payee_statement": True}, "payee_statement"),
    ({"payee_statement": ["Без замечаний."]}, "payee_statement"),
    ({"payee_statement": "   "}, "payee_statement"),
    ({"received": False, "payee_statement": "Получил."}, "received"),
])
def test_raspiska_rejects_unconfirmed_statement_before_writing(tmp_path, values, field) -> None:
    out = tmp_path / "r.docx"
    with pytest.raises(ValueError, match=field):
        RASP.build(_rasp(**values), out)
    assert not out.exists()


# Пакет: инварианты ----------------------------------------------------------

PACKAGE_CFG = {
    "city": "г. Алматы",
    "contract_date": "01.06.2026",
    "contract_number": "1",
    "customer": "Заказчик Синтетический",
    "contractor": "Исполнитель Синтетический",
    "address": "г. Алматы, ул. Примерная, д. 1, кв. 20",
    "work_list_ref": "перечень работ (приложение № 1)",
    "total_digits": "1 200 000",
    "total_words": "один миллион двести тысяч",
    "currency": "тенге",
    "payments": [
        {"label": "аванс", "amount_digits": "400 000", "amount_words": "четыреста тысяч", "date": "01.06.2026"},
        {"label": "окончательный расчёт", "amount_digits": "800 000", "amount_words": "восемьсот тысяч", "date": "20.06.2026"},
    ],
}


def _pkg(**overrides):
    cfg = copy.deepcopy(PACKAGE_CFG)
    cfg.update(overrides)
    return cfg


def _confirmed(**overrides):
    cfg = _pkg(responsibility="Согласованный учебный текст об ответственности.",
               work_terms="С 01.06.2026 по 18.06.2026.")
    for payment in cfg["payments"]:
        payment.update(received=True, receipt_date=payment["date"])
    cfg.update(overrides)
    return cfg


def test_invariants_pass_on_consistent_config() -> None:
    PKG.check_invariants(_confirmed())


def test_invariants_reject_sum_mismatch() -> None:
    bad = _pkg()
    bad["payments"][1]["amount_digits"] = "700 000"  # 400k + 700k ≠ 1.2M
    with pytest.raises(ValueError, match="не сходятся"):
        PKG.check_invariants(bad)


def test_invariants_reject_chronology_violation() -> None:
    bad = _pkg()
    bad["payments"][0]["date"] = "31.05.2026"  # раньше договора 01.06.2026
    with pytest.raises(ValueError, match="Хронология"):
        PKG.check_invariants(bad)


def test_contract_structure_holds_single_address_and_parties() -> None:
    text = " ".join(b.get("text", "") for b in PKG.build_contract_structure(_confirmed())["blocks"]
                     if b.get("type") in {"title", "heading", "para"})
    assert "г. Алматы, ул. Примерная, д. 1, кв. 20" in text
    assert "Заказчик Синтетический" in text and "Исполнитель Синтетический" in text
    assert "1 200 000 (один миллион двести тысяч) тенге" in text


# Сквозная сборка .docx ------------------------------------------------------

def test_raspiska_build_writes_valid_docx(tmp_path) -> None:
    from docx import Document

    out = tmp_path / "r.docx"
    RASP.build(_rasp(purpose="окончательный расчёт", payee_statement="Средства получены полностью."), out)
    assert out.exists() and out.stat().st_size > 0
    text = "\n".join(p.text for p in Document(str(out)).paragraphs)
    assert "500 000 (пятьсот тысяч) тенге" in text
    assert "Средства получены полностью." in text and "претенз" not in text.lower()


def test_raspiska_cli_roundtrip_and_format_guard(tmp_path) -> None:
    src = tmp_path / "r.json"
    src.write_text(json.dumps(_rasp()), encoding="utf-8")
    assert RASP.main(["--config", str(src), "--out", str(tmp_path / "r.docx")]) == 0
    assert (tmp_path / "r.docx").exists()
    assert RASP.main(["--config", str(src), "--out", str(tmp_path / "r.pdf")]) == 2


def test_package_builds_contract_plus_receipts(tmp_path) -> None:
    from docx import Document

    cfg = _confirmed()
    outputs = PKG.build_package(cfg, tmp_path)
    assert len(outputs) == 3  # договор + 2 расписки
    assert all(p.exists() and p.stat().st_size > 0 for p in outputs)

    contract_text = "\n".join(p.text for p in Document(str(outputs[0])).paragraphs)
    assert "ДОГОВОР ОКАЗАНИЯ УСЛУГ ПО РЕМОНТУ № 1" in contract_text
    assert cfg["responsibility"] in contract_text.splitlines()
    assert cfg["work_terms"] in contract_text
    assert "20.06.2026" not in contract_text
    assert "в срок до" not in contract_text and "оформляется актом" not in contract_text

    # единый адрес во всех документах пакета
    for path in outputs:
        text = "\n".join(p.text for p in Document(str(path)).paragraphs)
        assert "ул. Примерная, д. 1, кв. 20" in text
        assert text.count("перечень работ") == 1
        assert cfg["work_list_ref"] in text

    for path, payment in zip(outputs[1:], cfg["payments"], strict=True):
        text = "\n".join(p.text for p in Document(str(path)).paragraphs)
        assert payment["label"] in text and payment["amount_words"] in text
        assert "от 01.06.2026 № 1" in text
        assert "претенз" not in text.lower() and "полностью" not in text.lower()


def test_receipts_keep_exact_statement_and_distinct_dates(tmp_path) -> None:
    from docx import Document

    cfg = _confirmed(work_list_ref="приложение № 7")
    statement = "По сумме аванса претензий нет."
    cfg["payments"][0]["payee_statement"] = statement
    cfg["payments"][1].update(due_date="19.06.2026", receipt_date="21.06.2026")
    paths = PKG.build_package(cfg, tmp_path)
    contract, first, last = [
        "\n".join(p.text for p in Document(str(path)).paragraphs) for path in paths
    ]
    for text in (contract, first, last):
        assert text.count("перечень работ (приложение № 7)") == 1
    assert "19.06.2026" in contract and "20.06.2026" not in contract and "21.06.2026" not in contract
    assert "20.06.2026" in last and "Алматы\t21.06.2026" in last and "19.06.2026" not in last
    assert [p for p in first.splitlines() if "претенз" in p] == [statement]
    assert "претенз" not in last and "полностью" not in last


@pytest.mark.parametrize("field", ["work_list_ref", "responsibility", "work_terms"])
@pytest.mark.parametrize("value", [None, " ", "____"])
def test_missing_terms_stop_before_writing(tmp_path, field, value) -> None:
    with pytest.raises(ValueError, match=field):
        PKG.build_package(_confirmed(**{field: value}), tmp_path)
    assert not list(tmp_path.glob("*.docx"))


def test_legacy_dates_do_not_confirm_payments_or_terms(tmp_path) -> None:
    with pytest.raises(ValueError, match="responsibility"):
        PKG.build_package(_pkg(), tmp_path)
    with pytest.raises(ValueError, match="received"):
        PKG.build_package(_pkg(responsibility="Учебный текст.", work_terms="Июнь 2026 г."), tmp_path)
    assert not list(tmp_path.glob("*.docx"))


@pytest.mark.parametrize(("change", "reason"), [
    ({"received": False}, "received"),
    ({"received": "false"}, "received"),
    ({"received": 1}, "received"),
    ({"receipt_date": ""}, "receipt_date"),
    ({"receipt_date": "____"}, "receipt_date"),
    ({"receipt_date": "19.06.2026"}, "Хронология"),
    ({"due_date": "31.06.2026"}, "due_date"),
    ({"date": "01.01.2999", "receipt_date": "01.01.2999"}, "будущ"),
    ({"payee_statement": True}, "payee_statement"),
])
def test_late_payment_error_leaves_no_partial_files(tmp_path, change, reason) -> None:
    cfg = _confirmed()
    cfg["payments"][-1].update(change)
    with pytest.raises(ValueError, match=reason):
        PKG.build_package(cfg, tmp_path)
    assert not list(tmp_path.glob("*.docx"))


def test_explicit_draft_with_planned_balance_is_not_a_receipt(tmp_path) -> None:
    from docx import Document

    cfg = _confirmed(draft=True, responsibility=None)
    cfg["payments"][1] = dict(label="остаток", amount_digits="800 000",
                              amount_words="восемьсот тысяч", due_date="01.01.2999", received=False)
    paths = PKG.build_package(cfg, tmp_path)
    contract, first, blank = [
        "\n".join(p.text for p in Document(str(path)).paragraphs) for path in paths
    ]
    assert "ПРОЕКТ" in contract and "Ответственность" in contract and "01.01.2999" in contract
    assert "400 000" in first and "ПРОЕКТ" in first
    assert "БЛАНК" in blank and "800 000" in blank and "приложение № 1" in blank
    assert "01.01.2999" not in blank and "претенз" not in blank
    assert "получил" not in blank.lower() and "подтверждаю" not in blank.lower()
    cfg["payments"][1]["payee_statement"] = "Деньги получены."
    with pytest.raises(ValueError, match="payee_statement"):
        PKG.build_package(cfg, tmp_path / "bad")
    assert not list((tmp_path / "bad").glob("*.docx"))


def test_package_does_not_write_files_when_invariant_fails(tmp_path) -> None:
    bad = _pkg()
    bad["payments"][1]["amount_digits"] = "700 000"
    with pytest.raises(ValueError, match="не сходятся"):
        PKG.build_package(bad, tmp_path)
    assert not list(tmp_path.glob("*.docx"))  # инвариант проверяется до записи
