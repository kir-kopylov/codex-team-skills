"""Закрытая страница согласования одной версии. Работает на компьютере с исходником."""

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
from collections import Counter
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from table import count_lesson, image_png, load, normalize, require, unique_fields, validate_lesson

PAGE = Path(__file__).resolve().parents[1] / "assets/review.html"
EMPTY = dict(choice=None, text="", note="", omit=None, voice=None)
MAX_AUDIO = 6 * 1024**2


def dump(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


class Review:
    def __init__(self, path, trim=False):
        folder = path.resolve().parent
        self.db = folder / "review.sqlite3"
        data, frames, _ = load(path)
        self.mode = "trim" if trim else "full"
        self.version, self.rows, self.images = data["version"], {}, {}
        opts = folder / "options.json"
        extras = json.loads(opts.read_text(encoding="utf-8"), object_pairs_hook=unique_fields) if opts.exists() else {}
        require(isinstance(extras, dict), "Проверьте параметры карточек.")
        for item in data["rows"]:
            row = item.copy()
            n = row["id"]
            extra = extras.pop(str(n), {})
            require(isinstance(extra, dict) and extra.keys() <= {"detail", "alternatives", "omit"},
                    f"№ {n} — неизвестный параметр карточки.")
            self.images[f"frame/{n}"] = image_png(frames.pop(n), n)
            if "detail" in extra:
                require(isinstance(extra["detail"], str), f"№ {n} — нужен путь к детали.")
                name = Path(extra["detail"])
                photo = (folder / name).resolve()
                require(not name.is_absolute() and photo.is_relative_to(folder) and photo.is_file(),
                        f"№ {n} — нужен снимок детали внутри папки версии.")
                self.images[f"detail/{n}"] = image_png(photo.read_bytes(), n)
            first = row.pop("lesson")
            more = extra.get("alternatives", [])
            require(isinstance(more, list) and len(more) <= 4 and (first or not more),
                    f"№ {n} — к основной реплике можно добавить до четырёх вариантов.")
            choices = ([first] if first else []) + more
            for opt in more:
                validate_lesson(opt, n)
            for field in ("caption", "key"):
                require(len({normalize(x[field]) for x in choices}) == len(choices),
                        f"№ {n} — повтор варианта.")
            omit = extra.get("omit", False)
            require(type(omit) is bool, f"№ {n} — проверьте отметку исключения.")
            self.rows[str(n)] = dict(row, detail="detail" in extra, options=choices, omit=omit)
        require(not extras, "Параметры относятся к отсутствующему номеру.")
        catalog = dump([self.version, self.mode, self.rows,
                        {k: hashlib.sha256(v).hexdigest() for k, v in self.images.items()}])
        self.digest = hashlib.sha256(catalog.encode()).hexdigest()
        require(not self.db.is_symlink(), "Выберите отдельную закрытую папку версии.")
        with closing(sqlite3.connect(self.db)) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS source (id INTEGER PRIMARY KEY, catalog TEXT);
                CREATE TABLE IF NOT EXISTS history (rev INTEGER PRIMARY KEY, state TEXT, parent INTEGER);
                CREATE TABLE IF NOT EXISTS voice (rev INTEGER PRIMARY KEY, mime TEXT, body BLOB);
            """)
            db.execute("INSERT OR IGNORE INTO source VALUES (1,?)", (catalog,))
            require(db.execute("SELECT catalog FROM source WHERE id=1").fetchone()[0] == catalog,
                    "Состав таблицы, режим или кадры изменились. Нужна новая папка версии.")
            state = dict(rev=0, answers={}, last=None, approved=False)
            db.execute("INSERT OR IGNORE INTO history VALUES (0,?,NULL)", (dump(state),))

    @staticmethod
    def current(db):
        raw, parent = db.execute("SELECT state,parent FROM history ORDER BY rev DESC LIMIT 1").fetchone()
        return json.loads(raw), parent

    def plan(self, state):
        seen, counts, result = set(), Counter(), []
        for k, row in self.rows.items():
            answer = state["answers"].get(k, EMPTY)
            explicit = answer["choice"]
            omit = row["omit"] if answer["omit"] is None else answer["omit"]
            choice = int(bool(row["options"])) if explicit is None else explicit
            caption = None
            if not omit and choice:
                if choice == "custom":
                    caption = answer["text"].strip()
                    require(caption, f"№ {k} — допишите свою реплику или выберите «Без текста».")
                    key = ("caption", normalize(caption))
                    require(key not in seen, f"№ {k} — повтор реплики.")
                    seen.add(key)
                else:
                    lesson = row["options"][choice - 1]
                    count_lesson(lesson, row["group"], row["id"], seen, counts)
                    caption = lesson["caption"]
            result.append(dict(row, answer=answer.copy(), excluded=omit, caption=caption))
        return result

    def apply(self, db, state, parent, req):
        require(isinstance(req, dict) and type(req.get("rev")) is int, "Нужна версия ответа.")
        if req["rev"] != state["rev"]:
            raise Conflict("В другой вкладке уже есть изменения. Обновите страницу.")
        rev = state["rev"] + 1
        if req.keys() == {"rev", "action"} and req["action"] == "approve":
            self.plan(state)
            state["approved"] = True
        elif req.keys() == {"rev", "action"} and req["action"] == "undo":
            require(parent is not None, "Нечего отменять.")
            raw, parent = db.execute("SELECT state,parent FROM history WHERE rev=?", (parent,)).fetchone()
            state = dict(json.loads(raw), approved=False)
        else:
            require(req.keys() == {"rev", "id", "changes"} and type(req["id"]) is int
                    and str(req["id"]) in self.rows, "Неизвестная карточка.")
            k, edit = str(req["id"]), req["changes"]
            fields = {"omit"} if self.mode == "trim" else {"choice", "text", "note", "omit", "audio"}
            require(isinstance(edit, dict) and edit and edit.keys() <= fields, "Неверная правка.")
            answer = state["answers"].setdefault(k, EMPTY.copy())
            answer.update(edit)
            choice = answer["choice"]
            require(choice is None or choice == "custom" or
                    (type(choice) is int and 0 <= choice <= len(self.rows[k]["options"])), "Нет такой реплики.")
            require(answer["omit"] is None or type(answer["omit"]) is bool, "Проверьте переключатель.")
            for field, limit in (("text", 1000), ("note", 3000)):
                require(isinstance(answer[field], str) and len(answer[field]) <= limit, "Проверьте длину текста.")
            if "audio" in answer:
                audio = answer.pop("audio")
                require(isinstance(audio, str), "Не удалось прочитать запись.")
                header, _, encoded = audio.partition(",")
                match = re.fullmatch(r"data:(audio/(?:webm|mp4|ogg|wav))(?:;codecs=[\w.\-]+)?;base64", header)
                require(match, "Формат записи не поддерживается.")
                body = base64.b64decode(encoded, validate=True)
                require(0 < len(body) <= MAX_AUDIO, "Пустая запись или превышен лимит 6 МБ.")
                db.execute("INSERT INTO voice VALUES (?,?,?)", (rev, match[1], body))
                answer["voice"] = rev
            parent = state["rev"]
            state.update(last=req["id"], approved=False)
        state["rev"] = rev
        db.execute("INSERT INTO history VALUES (?,?,?)", (rev, dump(state), parent))
        return state, parent

    def api(self, req=None):
        with closing(sqlite3.connect(self.db)) as db, db:
            if req is not None:
                db.execute("BEGIN IMMEDIATE")
            state, parent = self.current(db)
            if req is not None:
                state, parent = self.apply(db, state, parent, req)
            else:
                state.update(rows=list(self.rows.values()), version=self.version, mode=self.mode)
            state["undo"] = parent is not None
            answers = state["answers"]
            state["answers"] = {k: dict(answers.get(k, EMPTY), voice=bool(answers.get(k, {}).get("voice")))
                                for k in self.rows}
            return state

    def voice(self, key):
        with closing(sqlite3.connect(self.db)) as db:
            state, _ = self.current(db)
            rev = state["answers"].get(key, {}).get("voice")
            return db.execute("SELECT mime,body FROM voice WHERE rev=?", (rev,)).fetchone()

    def export(self, folder):
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            state, _ = self.current(db)
            require(state["approved"], "Текущая версия ещё не утверждена.")
            rows = self.plan(state)
            folder.mkdir(mode=0o700)
            for row in rows:
                if rev := row["answer"]["voice"]:
                    mime, body = db.execute("SELECT mime,body FROM voice WHERE rev=?", (rev,)).fetchone()
                    name = f"{row['id']}.{mime.split('/')[1]}"
                    (folder / name).write_bytes(body)
                    row["answer"]["voice"] = name
            result = dict(version=self.version, rev=state["rev"], mode=self.mode, digest=self.digest, rows=rows)
            (folder / "approved.json").write_text(dump(result), encoding="utf-8")


class Conflict(ValueError):
    pass


class Page(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # Не писать адрес страницы в журнал.

    def send(self, code, body, mime="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self' 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; media-src 'self' blob:; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(body)

    def route(self, write):
        s = self.server
        if self.headers.get("Host") != s.host or not self.path.startswith(s.prefix):
            return self.send(404, b"")
        key = self.path.split("?", 1)[0][len(s.prefix):]
        try:
            if write:
                if (key != "api" or self.headers.get("Origin") != "http://" + s.host
                        or self.headers.get_content_type() != "application/json"):
                    return self.send(403, b"")
                size = int(self.headers.get("Content-Length", "0"))
                require(0 < size <= 9 * 1024**2, "Проверьте размер запроса.")
                req = json.loads(self.rfile.read(size), object_pairs_hook=unique_fields)
                require(isinstance(req, dict), "Неверная правка.")
                return self.send(200, dump(s.review.api(req)).encode())
            if key == "":
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if key == "api":
                return self.send(200, dump(s.review.api()).encode())
            if key in s.review.images:
                return self.send(200, s.review.images[key], "image/png")
            if key.startswith("voice/") and (audio := s.review.voice(key[6:])):
                return self.send(200, audio[1], audio[0])
            self.send(404, b"")
        except ValueError as error:
            self.send(409 if isinstance(error, Conflict) else 400, dump(dict(error=str(error))).encode())
        except (OSError, sqlite3.Error):
            self.send(500, dump(dict(error="Ошибка записи или чтения. Проверьте папку версии.")).encode())

    def do_GET(self):
        self.route(False)

    def do_POST(self):
        self.route(True)


def serve(review):
    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    server.review = review
    server.host = f"127.0.0.1:{server.server_port}"
    server.prefix = "/" + secrets.token_hex(24) + "/"
    return server


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description="Согласовать остановки на этом компьютере.")
    parser.add_argument("input", type=Path)
    parser.add_argument("--trim", action="store_true", help="Только оставить или убрать остановки")
    parser.add_argument("--export", type=Path, help="Выгрузить утверждённые решения в новую папку")
    args = parser.parse_args()
    try:
        review = Review(args.input, args.trim)
        if args.export:
            review.export(args.export)
        else:
            with serve(review) as server:
                print("http://" + server.host + server.prefix, flush=True)
                server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"Не удалось открыть согласование. {error}\n")
