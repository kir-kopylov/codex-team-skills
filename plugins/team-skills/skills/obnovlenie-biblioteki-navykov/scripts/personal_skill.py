"""Личное исключение для одного навыка через штатный Codex App Server."""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from threading import Timer

PLUGIN = "team-skills@codex-team-skills"
NAME = re.compile(r"team-skills:[a-z0-9]+(?:-[a-z0-9]+)*")


@contextmanager
def codex_session(executable):
    """Короткая локальная сессия. Диалоги и обращения к модели не создаются."""
    # Проверяем до resolve, иначе относительное имя станет путём внутри проекта.
    path = Path(executable)
    if not path.is_absolute():
        raise RuntimeError("Укажите проверенный абсолютный путь к Codex через --codex.")
    path = path.resolve(strict=True)
    if (path.parent == Path.cwd().resolve() or not path.is_file()
            or not os.access(path, os.X_OK) or (os.name == "nt" and path.suffix.lower() != ".exe")):
        raise RuntimeError("Нужна исполняемая штатная CLI вне рабочей папки.")
    with subprocess.Popen(
        [str(path), "app-server", "--stdio"], stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
    ) as proc:
        timer = Timer(30, proc.kill)
        timer.start()
        seq = 0

        def send(msg):
            proc.stdin.write(json.dumps(msg) + "\n")
            proc.stdin.flush()

        def call(method, **params):
            nonlocal seq
            seq += 1
            send({"id": seq, "method": method, "params": params})
            for line in proc.stdout:
                msg = json.loads(line)
                if msg.get("id") == seq and "method" not in msg:
                    if "error" in msg:
                        raise RuntimeError(f"Codex отклонил {method}. Проверьте версию и профиль.")
                    return msg["result"]
            raise RuntimeError(f"Нет ответа Codex на {method}.")

        try:
            call("initialize", clientInfo={"name": "team-skills", "version": "1"},
                 capabilities={"experimentalApi": True})
            send({"method": "initialized"})
            yield call
        finally:
            proc.stdin.close()
            proc.wait()
            timer.cancel()


def inventory(call):
    entry, = call("skills/list", cwds=[str(Path.cwd())], forceReload=True)["data"]
    if entry.get("errors"):
        raise RuntimeError("Codex сообщил об ошибке чтения навыков. Проверьте установку.")
    return [s for s in entry["skills"] if NAME.fullmatch(s["name"])]


def inspect(call, name):
    choices = [s for s in inventory(call) if s["name"] == name]
    if len(choices) != 1:
        raise RuntimeError("Нужна ровно одна установленная копия с этим полным именем.")
    skill = choices[0]
    path = Path(skill["path"])
    # В Codex 0.144.4 поле pluginId отсутствует. Проверяем источник по пути кэша.
    if (skill.get("pluginId", PLUGIN) != PLUGIN or len(path.parts) < 8
            or path.parts[-8:-4] != ("plugins", "cache", "codex-team-skills", "team-skills")
            or path.parts[-3:] != ("skills", name.split(":")[1], "SKILL.md")):
        raise RuntimeError("Источник навыка не подтверждён как командный плагин.")
    cfg = call("config/read", cwd=str(Path.cwd()), includeLayers=False)["config"]
    rules = (cfg.get("skills") or {}).get("config", [])
    if any(r.get("path") and Path(r["path"]).resolve() == path.resolve() for r in rules):
        raise RuntimeError("Для навыка есть правило по пути. Сначала разберите его отдельно.")
    named = [r["enabled"] for r in rules if r.get("name") == name]
    if len(named) > 1 or skill["enabled"] is not (named[0] if named else True):
        raise RuntimeError("Правила и фактическое состояние расходятся. Проверьте профиль.")
    return skill["enabled"]


def run(executable, action, name):
    with codex_session(executable) as call:
        if action == "list":
            return "\n".join(sorted(
                f"{s['name']} — {'включён' if s['enabled'] else 'выключен'}" for s in inventory(call)
            ))
        if action not in ("off", "on") or not NAME.fullmatch(name or ""):
            raise ValueError("Нужно полное имя team-skills:имя-навыка.")
        enabled = action == "on"
        if inspect(call, name) != enabled:
            call("skills/config/write", name=name, enabled=enabled)

    # Возвращённый effectiveEnabled не учитывает все пересечения правил.
    with codex_session(executable) as fresh:
        if inspect(fresh, name) != enabled:
            raise RuntimeError("Новый процесс Codex не подтвердил выбранное состояние.")
    return f"{name} — {'включён' if enabled else 'выключен'} в новом процессе Codex."


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["list", "off", "on"])
    parser.add_argument("name", nargs="?")
    parser.add_argument("--codex", required=True, help="Проверенный абсолютный путь к штатной CLI")
    args = parser.parse_args()
    if (args.action == "list") != (args.name is None):
        parser.error("list не требует имени. Для off и on укажите полное имя.")
    try:
        print(run(args.codex, args.action, args.name))
    except (OSError, KeyError, ValueError, TypeError, RuntimeError) as exc:
        detail = str(exc) if isinstance(exc, RuntimeError) else "Проверьте полное имя, профиль и штатную CLI."
        sys.exit(f"Состояние не подтверждено. {detail}")
