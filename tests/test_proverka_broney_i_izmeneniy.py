"""Проверки профиля без подключения к рабочей базе (PowerShell 7)."""
from __future__ import annotations
from contextlib import closing
import json
import runpy
import shutil
import sqlite3
import subprocess
import sys
from pathlib import Path
import pytest
from PIL import Image, ImageColor

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'plugins/team-skills/skills/proverka-broney-i-izmeneniy/scripts/check-booking.ps1'
PWSH = shutil.which('pwsh')
pytestmark = pytest.mark.skipif(PWSH is None, reason='Нужен PowerShell 7; сценарии проверяются локально на Windows.')

def run(*args: str):
    return subprocess.run([PWSH, '-NoProfile', '-File', str(SCRIPT), *args], capture_output=True, text=True, encoding='utf-8', timeout=30)

@pytest.fixture
def profile(tmp_path):
    # Класса соединения нет: попытка открыть БД в ValidateOnly провалит тест.
    source = tmp_path / 'client.cs'
    source.write_text('''namespace FirebirdSql.Data.FirebirdClient {
public class FbConnectionStringBuilder {
 public string DataSource {get;set;} public int Port {get;set;}
 public string Database {get;set;} public string UserID {get;set;}
 public string Password {get;set;} public string Charset {get;set;}
 public bool Pooling {get;set;} public int ConnectionTimeout {get;set;}
}}''', encoding='utf-8')
    builder = tmp_path / 'build.ps1'
    builder.write_text("param($Source,$Destination)\nAdd-Type -Path $Source -OutputAssembly $Destination\n", encoding='utf-8')
    dll = tmp_path / 'fake.dll'
    subprocess.run([PWSH, '-NoProfile', '-File', str(builder), str(source), str(dll)], check=True, capture_output=True, timeout=30)
    ini = tmp_path / 'settings.ini'
    ini.write_text('[other]\nPassword=do-not-use\n[database]\nPassword=synthetic-sensitive-value\n', encoding='utf-8')
    config = tmp_path / 'profile.json'
    config.write_text(json.dumps(dict(DataSource='example.invalid', Database='synthetic', UserID='reader', ClientDllPath='fake.dll', PasswordIniPath='settings.ini', PasswordIniSection='database', PasswordIniKey='Password')), encoding='utf-8')
    return config, ini

def test_validate_only_uses_relative_profile_paths_without_connecting(profile):
    config, _ = profile
    result = run('-ConfigPath', str(config), '-ValidateOnly')
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'ProfileValid': True, 'DatabaseChecked': False}
    assert 'synthetic-sensitive-value' not in result.stdout + result.stderr

@pytest.mark.parametrize('contents', ['[other]\nPassword=synthetic-sensitive-value\n', '[database]\nPassword=synthetic-sensitive-value\nPassword=duplicate-sensitive-value\n'])
def test_missing_or_duplicate_credential_is_rejected_without_exposure(profile, contents):
    config, ini = profile
    ini.write_text(contents, encoding='utf-8')
    result = run('-ConfigPath', str(config), '-ValidateOnly')
    assert result.returncode != 0
    assert 'единственного непустого ключа' in result.stderr
    assert 'synthetic-sensitive-value' not in result.stdout + result.stderr
    assert 'duplicate-sensitive-value' not in result.stdout + result.stderr

def test_ambiguous_selector_is_rejected_before_reading_config():
    result = run('-Address', 'Тестовая', '-BookingId', '100001', '-ConfigPath', 'absent.json')
    assert result.returncode != 0
    assert 'либо адрес, либо номер заявки' in result.stderr
    assert 'Resolve-Path' not in result.stderr


def city_request(number, unit, arrival, departure, status="Заселение", **fields):
    return {
        "BOOKING_ID": number, "KV": unit, "STATUS_NAME": status, "STATUS_TYPE": 1,
        "KV_STATUS": 2, "OTBOY": "F", "IN_TM": arrival, "OUT_TM": departure,
        "CHANNEL": "Тестовый канал", "REGISTERED_DATE": "2030-06-01", **fields,
    }


def city_report(tmp_path, units, bookings, *, first="2030-06-10", until="2030-06-13",
                db_time="2030-06-13T10:00", events=(), available_until="", grid=False, apartment_ids=()):
    # Подменена только выборка строк. Классификация, календарь и переходы выполняет код навыка.
    fixture = tmp_path / "data.json"
    fixture.write_text(json.dumps({
        "units": [{"ID": n, "ADR": f"Учебная {n}"} for n in units],
        "bookings": bookings, "events": events,
        "grid": grid, "apartment_ids": apartment_ids,
    }, ensure_ascii=False), encoding="utf-8")
    runner = tmp_path / "run-city.ps1"
    runner.write_text("""
param($Script, $Fixture, $First, $Until, $Now, $AvailableUntil)
$ErrorActionPreference = 'Stop'
$data = Get-Content -Raw -Encoding utf8 $Fixture | ConvertFrom-Json
function Read-Query($sql, $parameters) {
    if ($sql -match 'from SPR_CITY') { return [pscustomobject]@{NAME='Тест'} }
    if ($sql -match 'from KV k where') { return $data.units }
    if ($sql -match 'from (ZAIVKA|ARH_ZAIVKA) z join') {
        $source = $Matches[1]
        Set-Content -LiteralPath "$Fixture.$source.sql" -Value $sql -Encoding utf8
        $parameters | ConvertTo-Json -Compress | Set-Content -LiteralPath "$Fixture.$source.params.json" -Encoding utf8
        if ($source -eq 'ARH_ZAIVKA') { return }
        foreach ($row in $data.bookings) {
            if ($null -ne $row.IN_TM) { $row.IN_TM = [datetime]$row.IN_TM }
            if ($null -ne $row.OUT_TM) { $row.OUT_TM = [datetime]$row.OUT_TM }
            $row
        }
        return
    }
    if ($AvailableUntil) { throw "Проверка свободного окна не запрашивает журнал: $sql" }
    if ($sql -match 'from ZAIVKA_HIS h') { return $data.events }
    if ($sql -match 'from ARH_ZAIVKA') { return }
    throw "Неизвестный запрос в тесте: $sql"
}
$cities = [pscustomobject]@{'Тест'=[pscustomobject]@{BranchId=7;OwnerId=9}}
$modeArgs = if ($AvailableUntil) { @{AvailableUntil=$AvailableUntil} } else { @{} }
if ($data.grid) {
    $modeArgs.BookingGrid = $true
    if ($data.apartment_ids) { $modeArgs.ApartmentIds = $data.apartment_ids }
}
& $Script -City 'Тест' -Cities $cities -From $First -Until $Until -DbTime $Now -StartHour 22 -EndHour 6 @modeArgs | ConvertTo-Json -Depth 8
""", encoding="utf-8")
    output = subprocess.run(
        [PWSH, "-NoProfile", "-File", str(runner), str(SCRIPT.with_name("city-nights.ps1")),
         str(fixture), first, until, db_time, available_until],
        check=True, capture_output=True, text=True, encoding="utf-8", timeout=30,
    )
    return json.loads(output.stdout)


GRID = SCRIPT.with_name("booking_grid.py")


def test_five_day_grid_keeps_full_portfolio_daytime_events_and_overlaps(tmp_path):
    report = city_report(tmp_path, [1, 2, 3], [
        city_request(71, 1, "2030-06-09T14:00", "2030-06-10T12:00"),
        city_request(72, 1, "2030-06-10T12:00", "2030-06-10T15:00", "Уборка прогнозная", STATUS_TYPE=4),
        city_request(73, 1, "2030-06-10T15:00", "2030-06-11T12:00", "Подтверждена"),
        city_request(74, 1, "2030-06-10T20:00", "2030-06-12T12:00", "Ремонт", STATUS_TYPE=6),
        city_request(75, 2, "2030-06-14T20:00", "2030-06-16T12:00", CHANNEL="Сотрудник компании", ZERO_CHARGE=1),
        city_request(76, 3, "2030-06-09T14:00", "2030-06-10T00:00"),
        city_request(77, 3, "2030-06-15T00:00", "2030-06-16T12:00"),
        city_request(78, 3, "2030-06-12T09:00", "2030-06-12T17:00", OTBOY="T"),
    ], db_time="2030-06-09T23:10", until="2030-06-15", grid=True)
    assert report["ApartmentCount"] == 3
    assert [u["RequestCount"] for u in report["Apartments"]] == [4, 1, 0]
    assert report["Apartments"][2]["Requests"] == []
    assert set(report["Apartments"][0]["Requests"][0]) == {"Kind", "STATUS_NAME", "IN_TM", "OUT_TM"}
    for source in ("ZAIVKA", "ARH_ZAIVKA"):
        params = json.loads((tmp_path / f"data.json.{source}.params.json").read_text(encoding="utf-8"))
        assert params["since"] == report["WindowStart"] == "2030-06-10T00:00:00"
        assert params["until_time"] == report["WindowEnd"] == "2030-06-15T00:00:00"
    output = tmp_path / "шахматка.png"
    subprocess.run([sys.executable, str(GRID), str(output)], check=True,
                   input=json.dumps(report, ensure_ascii=False).encode("utf-8"), timeout=30)
    grid = runpy.run_path(str(GRID))
    colors = {k: ImageColor.getrgb(c) for k, (_, c) in grid["STYLES"].items()}
    with Image.open(output) as image:
        assert image.format == "PNG"
        x = image.width - grid["PAD"] - 1200  # пять дней, 10 пикселей на час
        y = grid["TOP"] + 14
        assert image.getpixel((x + 119, y)) == colors["Stay"]
        assert image.getpixel((x + 121, y)) == colors["Cleaning"]
        assert image.getpixel((x + 151, y)) == colors["Guest"]
        assert image.getpixel((x + 210, y)) == colors["Guest"]
        assert image.getpixel((x + 210, y + grid["TRACK"])) == colors["Blocked"]
        assert image.getpixel((x + 400, y)) != colors["Free"]  # вторая полоса всё ещё занята
        assert image.getpixel((x + 610, y)) == colors["Free"]
        assert image.getpixel((x + 1190, image.height - 56 - 58 - 15)) == colors["InternalStay"]
        assert image.getpixel((x + 1190, image.height - 56 - 15)) == colors["Free"]


def test_grid_moves_arrival_by_exactly_72_hours_without_moving_checkout(tmp_path):
    grid = runpy.run_path(str(GRID))
    color = ImageColor.getrgb(grid["STYLES"]["Guest"][1])

    def edges(arrival):
        report = city_report(tmp_path, [1, 2], [
            city_request(81, 1, "2030-06-10T00:00", "2030-06-14T00:00"),
            city_request(82, 2, arrival, "2030-06-14T12:00", "Резерв"),
        ], grid=True, apartment_ids=[2], until="2030-06-15")
        assert [u["ID"] for u in report["Apartments"]] == [2]
        image = grid["render"](report)
        line = [x for x in range(image.width) if image.getpixel((x, grid["TOP"] + 14)) == color]
        return min(line), max(line)

    early, end = edges("2030-06-10T09:30")
    late, same_end = edges("2030-06-13T09:30")
    assert late - early == 72 * 10
    assert end == same_end


def test_grid_does_not_infer_arrival_or_vacancy_from_unreliable_data(tmp_path):
    report = city_report(tmp_path, [1, 2, 3], [
        city_request(91, 1, "2030-06-10T23:00", "2030-06-12T12:00", "Подтверждена"),
        city_request(92, 2, "2030-06-10T19:00", "2030-06-11T12:00", "Особый статус"),
        city_request(93, 3, None, None),
    ], grid=True, db_time="2030-06-10T23:10")
    grid = runpy.run_path(str(GRID))
    image = grid["render"](report)
    x = image.width - grid["PAD"] - 1200 + 410
    for index, kind in enumerate(("Guest", "Unknown", "Unknown")):
        assert image.getpixel((x, grid["TOP"] + index * 58 + 14)) == ImageColor.getrgb(grid["STYLES"][kind][1])
    report["Apartments"][0]["Requests"].clear()
    with pytest.raises(ValueError, match="Неполный список заявок"):
        grid["render"](report)
    report["Apartments"].pop()
    with pytest.raises(ValueError, match="список квартир"):
        grid["render"](report)
    with pytest.raises(subprocess.CalledProcessError):
        city_report(tmp_path, [1], [], grid=True, apartment_ids=[1, 2])
    result = run("-City", "Тест", "-BookingGrid", "-ConfigPath", "absent.json")
    assert result.returncode != 0 and "HorizonDays" in result.stderr
    result = run("-City", "Тест", "-BookingGrid", "-HorizonDays", "5", "-ApartmentIds", "0", "-ConfigPath", "absent.json")
    assert result.returncode != 0 and "ApartmentIds" in result.stderr and "Resolve-Path" not in result.stderr


def test_three_nights_counts_and_transitions_follow_the_same_apartments(tmp_path):
    nights = city_report(tmp_path, range(1, 10), [
        city_request(21, 1, "2030-06-12T01:00", "2030-06-14T12:00"),
        city_request(22, 2, "2030-06-12T20:00", "2030-06-14T12:00",
                     status="Подтверждена", CHANNEL="Сотрудник компании", ZERO_CHARGE=0),
        city_request(23, 3, "2030-06-12T22:00", "2030-06-14T12:00"),
        city_request(24, 4, "2030-06-12T23:00", "2030-06-14T12:00"),
        city_request(25, 5, "2030-06-10T14:00", "2030-06-14T12:00", OTBOY="T"),
        city_request(26, 6, "2030-06-10T14:00", "2030-06-14T12:00", "Уборка прогнозная", STATUS_TYPE=4),
        city_request(27, 7, "2030-06-10T14:00", "2030-06-14T12:00", "Ремонт", STATUS_TYPE=6),
        city_request(28, 8, "2030-06-10T14:00", "2030-06-14T12:00", "Особый статус", KV_STATUS=None),
        city_request(29, 9, "2030-06-10T14:00", "2030-06-14T12:00", CHANNEL="Сотрудник компании", ZERO_CHARGE=1),
    ], events=[{"ID": 21, "FIRST_RESERVE_AT": "2030-06-08T16:45:00"}])["Nights"]
    assert [n["Counts"]["Free"] for n in nights] == [5, 4, 1]
    assert all(sum(n["Counts"].values()) == 9 for n in nights)
    assert all(n["Counts"][kind] == 1 for n in nights for kind in ("Cleaning", "Blocked", "Unknown", "InternalStay"))
    closed = [[booking for unit in n["Apartments"] for booking in unit["ClosedByBookings"]] for n in nights]
    assert [[(b["KV"], b["BOOKING_ID"]) for b in night] for night in closed] == [[], [(1, 21)], [(2, 22), (3, 23), (4, 24)]]
    assert closed[1][0]["FirstReserveAt"].startswith("2030-06-08T16:45")
    assert closed[2][0]["FirstReserveAt"] is None
    assert closed[1][0]["CHANNEL"] == "Тестовый канал"


def test_single_night_reads_previous_even_if_vacancy_count_is_unchanged(tmp_path):
    night, = city_report(tmp_path, [1, 2, 3], [
        city_request(31, 1, "2030-06-10T21:00", "2030-06-11T12:00"),
        city_request(32, 2, "2030-06-09T21:00", "2030-06-10T12:00"),
        city_request(33, 3, "2030-06-10T16:00", "2030-06-10T22:00"),
        city_request(34, 3, "2030-06-11T06:00", "2030-06-11T10:00"),
    ], until="2030-06-11", db_time="2030-06-11T01:00")["Nights"]
    assert night["Counts"]["Free"] == 2
    assert night["IsPartial"] is True
    assert [b["BOOKING_ID"] for u in night["Apartments"] for b in u["ClosedByBookings"]] == [31]
    assert [u["ID"] for u in night["Apartments"] if u["State"] == "Free"] == [2, 3]


def test_damaged_dates_keep_affected_nights_out_of_vacancy(tmp_path):
    bookings = [
        city_request(41, 1, "2030-06-10T23:00", "2030-06-10T22:30"),
        city_request(42, 1, "2030-06-11T18:00", "2030-06-12T12:00"),
        city_request(43, 2, None, "2030-06-11T01:00"),
        city_request(44, 3, "2030-06-11T23:00", None),
        city_request(45, 4, None, None),
        city_request(46, 5, "2030-06-10T22:00", "2030-06-10T22:00"),
        city_request(47, 6, None, None, OTBOY="T"),
        city_request(48, 7, "2030-06-13T12:00", "2030-06-08T18:00"),
        city_request(49, 8, None, "2030-06-09T22:00"),
        city_request(50, 9, "2030-06-12T06:00", None),
        city_request(51, 10, None, None, status="Новая", KV_STATUS=0),
    ]
    first, second = city_report(tmp_path, range(1, 11), bookings, until="2030-06-12")["Nights"]
    assert [u["ID"] for u in first["Apartments"] if u["State"] == "Unknown"] == [1, 2, 4, 5, 7]
    assert [u["ID"] for u in second["Apartments"] if u["State"] == "Unknown"] == [3, 4, 7]
    assert [first["Counts"]["Free"], second["Counts"]["Free"]] == [5, 6]
    assert second["Apartments"][0]["State"] == "Guest"
    assert not any(u["ClosedByBookings"] for night in (first, second) for u in night["Apartments"])

    # Выполняем оба настоящих SQL-запроса: подмена Read-Query сама не обнаружит потерю строк в WHERE.
    with closing(sqlite3.connect(":memory:")) as db:
        db.executescript("""
            create table KV(ID, CITY, PIPLE, TYPE_KV, VIS);
            insert into KV values (1, 7, 9, 1, 'T');
            create table ZAIVKA_STATUS(ID, NAME, T, OTBOY, KV_STATUS);
            create table REKLAMA(ID, NAME);
            create table ZAIVKA(ID, KV, SOST, REKLAMA, IN_TM, OUT_TM, D_REG, S, SM);
            create table ARH_ZAIVKA as select * from ZAIVKA;
        """)
        params = {"branch": 7, "owner": 9, "since": "2030-06-09T22:00", "until_time": "2030-06-12T06:00"}
        for table in ("ZAIVKA", "ARH_ZAIVKA"):
            db.executemany(
                f"insert into {table}(ID,KV,IN_TM,OUT_TM) values (?,1,?,?)",
                [(b["BOOKING_ID"], b["IN_TM"], b["OUT_TM"]) for b in bookings],
            )
            sql = (tmp_path / f"data.json.{table}.sql").read_text(encoding="utf-8")
            selected = {row[0] for row in db.execute(sql, params)}
            assert {41, 42, 43, 44, 45, 46, 48} <= selected
            assert selected.isdisjoint({49, 50})
            db.execute(f"delete from {table}")


def test_available_until_checks_daytime_gaps_and_future_nights(tmp_path):
    start, end = "2030-06-10T15:30:00", "2030-06-13T12:00:00"
    report = city_report(tmp_path, range(1, 9), [
        city_request(61, 1, "2030-06-11T12:00", "2030-06-11T18:00"),
        city_request(62, 2, "2030-06-10T14:00", start),
        city_request(63, 2, end, "2030-06-13T20:00"),
        city_request(64, 3, "2030-06-12T11:00", "2030-06-12T13:00", "Уборка прогнозная", STATUS_TYPE=4),
        city_request(65, 4, "2030-06-12T09:00", "2030-06-12T17:00", OTBOY="T"),
        city_request(66, 5, "2030-06-12T13:00", None),
        city_request(67, 6, "2030-06-12T18:00", "2030-06-12T12:00"),
        city_request(68, 7, "2030-06-10T12:00", "2030-06-10T15:29"),
        city_request(69, 8, "2030-06-13T09:00", "2030-06-13T10:00", "Ремонт", STATUS_TYPE=6),
    ], db_time=start, available_until=end)
    assert report == {
        "City": "Тест", "DB_TIME": start, "WindowStart": start, "WindowEnd": end,
        "ApartmentCount": 8, "FreeCount": 3,
        "FreeApartments": [{"ID": n, "Address": f"Учебная {n}"} for n in (2, 4, 7)],
        "UnknownCount": 2,
    }
    for source in ("ZAIVKA", "ARH_ZAIVKA"):
        params = json.loads((tmp_path / f"data.json.{source}.params.json").read_text(encoding="utf-8"))
        assert (params["since"], params["until_time"]) == (start, end)


def test_available_until_returns_empty_array_when_nothing_is_free(tmp_path):
    report = city_report(tmp_path, [1], [
        city_request(70, 1, "2030-06-12T12:00", "2030-06-12T13:00"),
    ], db_time="2030-06-10T15:30", available_until="2030-06-13T12:00")
    assert report["FreeCount"] == 0
    assert report["FreeApartments"] == []


@pytest.mark.parametrize(("extra_args", "message"), [
    ([], "требует город"),
    (["-City", "Тест", "-Until", "2030-06-13"], "не сочетается"),
])
def test_available_until_rejects_incompatible_modes_before_reading_config(extra_args, message):
    result = run("-AvailableUntil", "2030-06-13T12:00", "-ConfigPath", "absent.json",
                 "-ValidateOnly", *extra_args)
    assert result.returncode != 0
    assert message in result.stderr
    assert "Resolve-Path" not in result.stderr
