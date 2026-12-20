# Быстрый Старт

Для обычного подключения можно передать Codex файл [START_HERE_CONNECT_CODEX_SKILLS.md](START_HERE_CONNECT_CODEX_SKILLS.md). Ниже — те же команды для уверенного пользователя терминала.

## Проверить Codex

```powershell
codex --version
codex plugin --help
```

Нужен Codex `0.144.4` или новее. Если `codex plugin` отсутствует, сначала обновите Codex; не переходите к скачиванию установочных скриптов.

## Установить

```powershell
codex plugin marketplace add kir-kopylov/codex-team-skills --ref main --json
codex plugin add team-skills@codex-team-skills --json
```

## Обновить

```powershell
codex plugin marketplace upgrade codex-team-skills --json
codex plugin add team-skills@codex-team-skills --json
```

## Личный выбор навыков

В Codex найдите задачу в [общем каталоге](catalog.md). Достаточно одной фразы.
Подставьте нужную задачу вместо проверки брони.

| Что нужно | Что сказать |
| --- | --- |
| Посмотреть свой список | Покажи отключённые навыки Team Skills. |
| Убрать из активных | Отключи для меня командный навык проверки брони. |
| Вернуть | Верни мне командный навык проверки брони. |

Просмотр ничего не меняет. Отключение и возврат касаются одного навыка в вашем
профиле Codex. Проверьте результат в новом чате. В открытом диалоге может
сохраниться прежняя инструкция. Файлы и права доступа остаются на месте.

Если нужен точный вызов или вы отключили сам навык обслуживания, попросите
Codex выполнить одну из команд из [папки навыка](plugins/team-skills/skills/obnovlenie-biblioteki-navykov).
В проверенной копии библиотеки выберите одну команду. Нужен установленный
Python 3. До запуска [проверьте происхождение Codex](plugins/team-skills/skills/obnovlenie-biblioteki-navykov/references/codex-cli-preflight.md).
Замените `<полный путь к Codex>` абсолютным путём к штатной программе вне проекта.
В Windows укажите файл `.exe`. Параметр `--codex` обязателен для всех трёх действий.

Показать установленные навыки, включая отключённые

```bash
python3 plugins/team-skills/skills/obnovlenie-biblioteki-navykov/scripts/personal_skill.py list --codex "<полный путь к Codex>"
```

Отключить проверку брони

```bash
python3 plugins/team-skills/skills/obnovlenie-biblioteki-navykov/scripts/personal_skill.py off team-skills:proverka-broney-i-izmeneniy --codex "<полный путь к Codex>"
```

Вернуть её

```bash
python3 plugins/team-skills/skills/obnovlenie-biblioteki-navykov/scripts/personal_skill.py on team-skills:proverka-broney-i-izmeneniy --codex "<полный путь к Codex>"
```

Для самого обслуживания полное имя — `team-skills:obnovlenie-biblioteki-navykov`.
Список берётся у Codex, включая выключенные навыки. Скрипт использует
[штатное правило по имени](https://learn.chatgpt.com/docs/config-file/config-reference)
в личном профиле. При `off` Codex сохраняет исключение, при `on` снимает его.
Имя сохраняется при смене версии, если сам навык не переименован и остаётся
в пакете. Не смешивайте это с меню `/skills` в терминале Codex. В проверенных
версиях оно сохраняло путь с номером версии. При конфликте скрипт останавливается
до записи. Сначала проверьте прежнее правило и область его действия.

Для Claude Code проверьте [способ подключения](docs/claude-code-marketplace.md).

## Удалить

```powershell
codex plugin remove team-skills@codex-team-skills --json
codex plugin marketplace remove codex-team-skills --json
```

После установки, обновления или удаления полностью перезапустите Codex. Проверяйте runtime по списку skills новой сессии, а не только по файлам на диске.

Если на компьютере осталась старая локальная установка или фоновая задача, не удаляйте её по совпадению имени. Используйте [START_HERE_RECONNECT_CODEX_SKILLS.md](START_HERE_RECONNECT_CODEX_SKILLS.md).

## Claude Code

Для Claude Code действует отдельный нативный marketplace:

```text
/plugin marketplace add kir-kopylov/codex-team-skills
/plugin install team-skills@codex-team-skills
```

Подробности — в [docs/claude-code-marketplace.md](docs/claude-code-marketplace.md).

## Добавить Новый Skill

```bash
python scripts/new_skill.py my-skill --owner @yourname --summary "Коротко: что делает скилл"
python scripts/check_changed.py --base origin/main
```

Локальная команда сама выбирает связанные и общие проверки; неизвестные изменения включают полный прогон. В CI для каждого PR сохраняется полный `python -m pytest`. `--explain` показывает выбор без запуска; `--full` запускает всё явно.

Обычное изменение skill требует повышения patch-версии Codex plugin. Перед статусом `team-ready` обновите `catalog.md` и откройте Pull Request.
