# CLAUDE.md

Guidance for AI assistants (Claude Code, Codex, etc.) working in this repository.

## What This Repository Is

`codex-team-skills` is a **public, read-only team registry of reusable AI
skills**, packaged as a single Codex plugin named `team-skills`. The same
skill folders are also synced into Claude Code, so one registry serves **two
runtimes**. It is a *workflow*, not just a file store: a colleague finds the
skill that fits their task, learns the plain-language phrase that triggers it,
sees the owner / boundaries / examples, and installs or updates it through the
native Git marketplace provided by Codex.

There are two roles to keep in mind:

- **User mode** — a non-engineer who never clones the repo. A new machine uses
  `START_HERE_CONNECT_CODEX_SKILLS.md` and native `codex plugin` commands. A
  legacy machine uses `START_HERE_RECONNECT_CODEX_SKILLS.md` and an
  evidence-gated local transition.
- **Author mode** — a contributor who adds or edits skills via a Pull Request:
  create a branch, add/fill a skill, run `python scripts/check_changed.py --base origin/main`, open a PR.

Most work an AI assistant does here is **author mode**.

## Language Contract (read this before editing any prose)

This is the single most important convention and it is enforced by CI
(`tests/test_language_policy.py`). Get it wrong and tests fail.

- **Human-facing text must be in Russian.** This includes: `README.md`,
  `catalog.md`, `quickstart.md`, `START_HERE_CONNECT_CODEX_SKILLS.md`,
  `admin-onboarding-guide.md`, `CONTRIBUTING.md`, `language-policy.md`,
  `docs/*.md` (including `docs/skill-exception-learning.md`),
  `.github/pull_request_template.md`, the `body` and `description` of every
  `SKILL.md`, every `examples/*.md`, human-readable strings in `plugin.json` /
  `marketplace.json` / `skill.yaml`, and any user-visible script
  messages.
- **Technical contract terms must stay stable (do not translate):** file names
  (`SKILL.md`, `plugin.json`, `skill.yaml`, `catalog.md`,
  `known-exceptions.yaml`); YAML/JSON keys (`owner`, `status`, `summary`,
  `use_cases`, `do_not_use_for`, `natural_triggers`, `example_files`,
  `last_reviewed`); status values (`draft`, `team-ready`, `deprecated`,
  `internal-only`); commands (`python -m pytest`, `codex plugin add`); paths,
  plugin/skill names, branch and repo names.
- The full policy lives in `language-policy.md`. The test also bans a list of
  specific old English UI phrases from returning (`FORBIDDEN_OLD_ENGLISH_PHRASES`
  in the test) — don't reintroduce English headings like "Quickstart",
  "Good Example", "Expected Behavior", "Input", etc. Skill prose may keep
  technical English terms but must stay majority-Russian (`min_ratio=0.7` for
  `SKILL.md`).

This `CLAUDE.md` file itself is **not** in the language-policy scope, so it is
intentionally written in English for AI assistants.

## Понятные Сообщения Пользователю

Все промежуточные комментарии и финальные ответы пишите простым языком для
человека, который не обязан знать устройство проекта.

Сообщайте только:

1. Что сейчас происходит.
2. Какой результат уже получен.
3. Нужно ли что-то сделать пользователю.

Перечисляйте внутренние файлы, тесты, команды, схемы, ветки и технические
термины после понятных пользователю формулировок и описаний, как иллюстрации и
конкретику.

Не используйте без объяснения слова вроде `scaffold`, `semver`, `logger`,
`reference`, `contract-test`, `runtime`, `scope`, `gate`, `workflow`.

Если техническая деталь необходима, сначала объясните её смысл простыми
словами, затем укажите точное название в скобках.

Плохо:

> Генератор создаст scaffold, canonical logger и reference-файлы, затем будет
> semver-bump.

Хорошо:

> Создаю новый навык, добавляю примеры и проверяю его работу. От вас сейчас
> ничего не требуется.

Перед отправкой проверьте: поймёт ли сообщение человек, который не видел код и
внутренние документы? Если нет — перепишите.

Каждое сообщение заканчивайте одной из двух форм:

- `От вас сейчас ничего не требуется.`
- `От вас нужен один шаг: ...`

## Repository Layout

```text
plugins/team-skills/
  .codex-plugin/plugin.json        # plugin manifest read by Codex
  .claude-plugin/plugin.json       # plugin manifest read by Claude Code (no version field)
  skills/<skill-name>/
    SKILL.md                       # instructions the model reads (YAML frontmatter + body)
    skill.yaml                     # team registry card (owner, status, triggers, examples)
    known-exceptions.yaml          # REQUIRED: known-failure memory for the skill
    examples/                      # good-*.md and anti-*.md evidence files
    references/                    # OPTIONAL: domain-playbook.md / heavier reference docs
    agents/openai.yaml             # OPTIONAL: UI name / short description / default prompt
    scripts/                       # skill-specific helper scripts; log_usage_feedback.py is
                                   #   REQUIRED (byte-identical copy of scripts/templates/)
catalog.md                         # human catalog of team-ready skills
README.md / quickstart.md          # entry docs (Russian)
START_HERE_CONNECT_CODEX_SKILLS.md # the file a colleague sends to Codex to onboard
START_HERE_RECONNECT_CODEX_SKILLS.md # evidence-gated legacy transition
admin-onboarding-guide.md          # internal guide for whoever runs onboarding
language-policy.md                 # the language contract (enforced by tests)
docs/                              # platform-overview.md, seed-skill-example.md,
                                   #   skill-exception-learning.md, claude-code-marketplace.md
scripts/                           # new_skill.py, pull-skills.sh, repo gates,
                                   # native marketplace smoke, and feedback template
tests/                             # pytest suite (see Testing & CI)
.agents/plugins/marketplace.json   # local marketplace entry pointing at the plugin (Codex)
.claude-plugin/marketplace.json    # native Claude Code marketplace entry (codex-team-skills)
.github/workflows/tests.yml        # CI: pytest, semver, OS marketplace smokes
pyproject.toml                     # Python project (requires-python >=3.11)
```

Use each skill's `skill.yaml` as the source of truth for its `status`.
The shared `catalog.md` lists all `team-ready` and `experimental` skills.
Entries for `draft` skills are optional. Avoid hardcoding the list here.
See `docs/seed-skill-example.md` for a walkthrough of the quality standard
using `razgrom-plana-na-naivnost`.

## Development Workflow

### Setup

```bash
python -m pip install ".[test]"   # installs PyYAML + pytest + openpyxl (Python >= 3.11)
```

`openpyxl` is needed because some skills (e.g. `smeta-remonta-do-dogovora`) ship
`scripts/` that build `.xlsx` output and have tests that exercise them.

### Adding or editing a skill

1. **Create the draft** with the generator (never hand-create the folder):

   ```bash
   python scripts/new_skill.py <skill-name> --owner @github-login --summary "Коротко: что делает skill"
   ```

   The name is normalized to `kebab-case` and must match the folder name. The
   name itself is Latin-script Russian words, not English terms: «имя латиницей
   из русских слов, чтобы по одному названию было ясно, что делает навык и в
   какой момент он нужен». Two to four hyphen-separated words (prepositions
   count); the first word is an action or result, followed by the object and a
   boundary marker (moment, channel or scenario) that separates it from the
   nearest neighbour skill; transliterate as in accepted names (ч → ch, ш → sh,
   й → y, ы → y, я → ya, ий → iy, ц → ts). Example: `otsev-replik-do-vstrechi`,
   not `remote-authenticity-probe`. Full rule: `CONTRIBUTING.md` § «Имя Skill».
   It applies to all skills: the one-off September 2026 rename of the legacy
   English names is recorded in `docs/skill-renames-2026-09.md`; do not rename
   again without an owner decision. Avoid
   generic names like `helper`, `workflow`, `assistant`. The generator scaffolds
   `SKILL.md` (including the `## Опрос После Использования` and
   `## Логирование Сбоев` sections), `skill.yaml`, an empty
   `known-exceptions.yaml` (`exceptions: []`), a copy of
   `scripts/templates/log_usage_feedback.py`, and five example stubs. If the
   skill already exists, edit it in place — do not re-run the generator (it
   refuses to overwrite).

2. **Fill in** `SKILL.md`, `skill.yaml`, and `examples/`. The `description` in
   `SKILL.md` frontmatter is the routing mechanism: it must include the natural
   trigger phrases so users don't need to remember the internal skill name
   (max 1024 chars, no `TODO`).

3. **Update `catalog.md`** with a row — required for any `team-ready` *and* any
   `experimental` skill (`tests/test_catalog.py` enforces both; an
   `experimental` skill is already shipped to the team, so it must be findable).
   The row must carry a real, non-empty "Первая фраза для Codex" cell (the
   phrase a colleague pastes to route to the skill) and link to the skill's
   `SKILL.md`.

4. **Run the checks** and fix the *cause* of any failure (never bypass a check):

   ```bash
   python scripts/check_changed.py --base origin/main
   ```

5. **Open a Pull Request** that answers the four mandatory questions inside the
   shared PR description format (see "PR description format" under
   `Git & PR Etiquette`, `CONTRIBUTING.md` § «Описание PR» and
   `.github/pull_request_template.md`):
   - What repeatable pain does this skill solve?
   - Who needs it?
   - When must it NOT be used?
   - Which examples prove it's useful?

### Skill statuses

The ladder into the team is `draft` → `experimental` → `team-ready`; a working
recipe does not have to reach `team-ready` before it is shared.

- `draft` — early; structure exists, team should not rely on it yet. It is
  explicit-only: a semantic match must not invoke it automatically, while a
  direct call runs immediately with the draft label and feedback `owner`.
- `experimental` — a working recipe without guarantees: shipped to the team, so
  it already needs a `catalog.md` row and no template placeholders / `TODO`
  (`tests/test_catalog.py`, `tests/test_skill_structure.py`). An unambiguous
  semantic match invokes it automatically; the notice must identify it as
  experimental and name the feedback `owner`.
- `team-ready` — has an owner, a `catalog.md` row, ≥3 `good-*` examples, ≥2
  `anti-*` examples, no template placeholders / `TODO`, and green tests.
  Promotion from `experimental` comes after colleague feedback or review. An
  unambiguous semantic match invokes it automatically with a short contextual
  notice that omits the author and `owner`.
- `internal-only` — useful but needs internal context or special limits.
- `deprecated` — must carry a `replacement` or `deprecation_reason` key.

The full ladder rationale lives in the «Лестница Статусов» section of
`CONTRIBUTING.md`; the allowed values are enforced by `tests/test_registry.py`.

### Native Codex plugin install

```text
codex plugin marketplace add kir-kopylov/codex-team-skills --ref main --json
codex plugin add team-skills@codex-team-skills --json
```

End users and authors use the native Codex marketplace. Local checkout smoke
tests may pass the repository path as the source inside an isolated
`CODEX_HOME`; that is a test path, not a second user installation protocol.

## Feedback-Learning System (known-exceptions + usage feedback)

This repo ships a lightweight v1 loop for teaching skills from their own
mistakes and from user feedback. The full design is in
`docs/skill-exception-learning.md`. The loop has now been run end-to-end once:
on 2026-09-20 all 82 private cards from one machine (76 failure cards, 6 survey
answers) were triaged — 49 failure cards became rules (49 new
`known-exceptions.yaml` entries across 18 skills), 1 survey wish became a
`SKILL.md` edit, 32 were refused with a reason.
Harvest is still manual: a human starts the run, an independent judge checks each
edit, and raw cards never enter the repo. There are two private channels:
model-observed failures (`exception-log.jsonl`) and an explicit post-use user
survey (`usage-feedback.jsonl`).

- **Every skill must have `known-exceptions.yaml`** next to `SKILL.md`
  (enforced by `tests/test_known_exceptions.py`). Minimal content is
  `exceptions: []`. Each entry, when present, requires the keys `symptom`,
  `root_cause`, `do_next_time`, `source_example` (all non-empty strings); the
  only allowed top-level key is `exceptions`.
- **Every `SKILL.md` must carry a `## Логирование Сбоев` section** that: tells
  the model to read `known-exceptions.yaml` before running, points raw failure
  cards at the private local log
  `~/.codex/skill-runs/<skill-name>/exception-log.jsonl`, and states
  `Raw logs не коммитить`. The generator emits this; do not delete it.
- **Every `SKILL.md` must carry a `## Опрос После Использования` section
  BEFORE `## Логирование Сбоев`** (enforced by `tests/test_usage_feedback.py`).
  Offering the survey is optional, at most once per session after the final
  task result. Never ask on a stop, opt-out, no-questions request or restricted
  format that excludes additions. Ask what was useful and what to improve
  (with a "пропустить" opt-out). Save only sanitized feedback, never refusals, to
  `~/.codex/skill-runs/<skill-name>/usage-feedback.jsonl` via the bundled
  `scripts/log_usage_feedback.py`. The honesty phrase
  «не делайте вид, что лог сохранён» and a "не коммитить" privacy clause are
  required strings. The timing sentence is per-skill; the rest is canonical.
- **Every skill must ship `scripts/log_usage_feedback.py`** as a byte-identical
  copy of `scripts/templates/log_usage_feedback.py` (enforced by
  `tests/test_usage_feedback.py`). The script derives the skill name from its
  folder — edit the template and re-copy it to all skills, never patch one copy.
- **Raw failure logs stay private** (outside the repo). Only sanitized
  knowledge is promoted into the repo: a cleaned `known-exceptions.yaml` entry,
  a `SKILL.md` edit, a `references/domain-playbook.md` patch, a synthetic
  good/anti example, or a regression test. Never commit raw logs, PII, private
  paths, tokens, client transcripts, or screenshots.
- Two skills operate this loop: `pravilo-iz-zhurnala-sboev` (turns sanitized
  failure cards AND usage-feedback cards into a patch *proposal* without
  applying it) and `kontrakt-navyka-do-sborki` (designs the skill contract up front).
  Survey wishes become `SKILL.md`/example edits in the proposal;
  `known-exceptions.yaml` entries are reserved for failures.

## references/ and domain playbooks

`references/` holds heavier per-skill docs that don't belong in the short
`SKILL.md` body — e.g. `dobavlenie-navyka-v-biblioteku/references/discovery-gate.md`,
`kontrakt-navyka-do-sborki/references/skill-methodology.md`,
`dopsoglasheniya-po-oplate/references/bloki-DS.md`.

For domain/interface-heavy skills, `references/domain-playbook.md` is the
short service memory. When present it **must** contain the sections
`# Domain Playbook`, `## Что Нельзя Потерять`, `## Что Надо Обезличить`,
`## Interface Mechanics`, `## Recovery And Edge Cases` (enforced by
`tests/test_domain_playbook.py`). Add it only when a failure exposes concrete
interface mechanics (URL patterns, selectors, paid/no-payment paths, local
language keys); a generic, interface-independent failure does not need one.

## Key Conventions & Hard Rules

### Transparent skill launch

**Every `SKILL.md` body must open with `## Запуск Навыка`, and it must be the
FIRST H2** — before the overview and before any working instruction (enforced
by `tests/test_skill_launch_policy.py`, which reads the section from that
heading to the next H2).

For `team-ready` and `experimental`, either an explicit call or an unambiguous
semantic match invokes the skill immediately. Before the first working step,
show one contextual notice of at most 30 words and continue in the same
response without waiting for user reaction. The notice names the additional
procedure or verifiable result for the current request without restating the
request, exposing the folder name, asking whether to use the skill, or
comparing two modes.

The canonical `team-ready` notice is:

`Применяю **«<понятное название>»**: <дополнительная процедура или проверяемый результат>; продолжаю без ожидания.`

It must not show `author_github`, `authors`, or `owner`. Preserve those fields
as authorship and maintenance metadata. `status: experimental` adds the
experimental label and feedback `owner`; a directly invoked `status: draft`
adds the draft label and feedback `owner`. Drafts are explicit-only.

Multiple compatible skills are reduced to the smallest useful set and one
notice. If approaches would produce incompatible results and the request does
not choose one, ask about the desired result rather than about skill use.

Skill launch does not expand authority. Complete the authorized safe work,
then ask only immediately before an external or state-changing action that has
not already been authorized. Do not repeat an authorization already granted or
duplicate a system approval prompt. The optional survey never blocks progress.

Do not add a generic `risk` field to `skill.yaml`: risk belongs to the concrete
action, not the skill name.

Do not reconstruct the wording from memory. The canonical templates and full
rules live in «Запуск Навыка» in `CONTRIBUTING.md` and
`docs/transparent-skill-launch.md`.

### Counterfactual question gate

Any skill that interviews the user or gathers several task inputs through a
sequence of questions must keep the following canonical gate next to that
working question loop. Evaluate it privately; do not show likely answers or the
decision map to the user.

```text
Перед любым вопросом проведи контрфактическую проверку:
Представь наиболее вероятные ответы пользователя.
Назови, какое решение, действие или часть результата изменит каждый ответ.
Если следующий шаг при всех ответах одинаков — вопрос запрещён.
Если пользователь уже зафиксировал выбор — запиши его, не открывай заново.
Если неизвестное техническое и его можно проверить самостоятельно — проверь, не спрашивай.
Задавай только ближайший вопрос, ответ на который реально меняет результат.
```

After every answer, recompute whether another question still changes the work.
This rule does not replace the launch notice, authority confirmation, or the
optional post-use survey. `tests/test_question_gate.py` keeps the canonical
text synchronized in the explicit set of question-driven skills.

- **`SKILL.md` frontmatter** may only contain these keys: `name`,
  `description`, `license`, `allowed-tools`, `metadata` (enforced by
  `tests/test_skill_structure.py`). `name` must equal the folder name, be
  `kebab-case` and follow the naming rule above (Latin-script Russian words,
  two to four of them). Keep the body short and procedural (`## Запуск Навыка`
  first, then overview, natural inputs, process, boundaries/safety,
  `## Опрос После Использования`, `## Логирование Сбоев`) — push long reference
  material into `references/`.
- **`skill.yaml` schema** requires: `owner` (starts with `@`, not a placeholder
  like `@owner`/`@github-login`), `status` (one of the allowed values),
  `summary`, `use_cases`, `do_not_use_for`, `natural_triggers`, `example_files`,
  `last_reviewed` (`YYYY-MM-DD`, a valid date). Every path in `example_files`
  must exist. Optional `authors` (human authorship, must NOT be `@`-handles) and
  `source_asset` go together — if you set `authors`, set `source_asset` too.
  Optional `author_github` is a separately confirmed GitHub account for the
  method author. Keep it as authorship metadata, but do not show it in the
  ordinary `team-ready` launch notice. It may equal `owner` only when the same
  person is both author and maintainer. Don't infer `author_github` from
  `owner`, and don't invent either handle; keep human attribution in
  `authors`/`source_asset`.
- **Examples** (`examples/*.md`) must each contain the sections `## Вход`,
  `## Ожидаемое Поведение`, `## Нельзя` (enforced by
  `tests/test_examples.py`). Good examples prove applicability; anti-examples
  show a boundary where the skill should refuse, ask, or defer.
- **Privacy** (`tests/test_privacy.py`): never commit API tokens, private keys,
  env-var assignments for secrets, personal absolute paths
  (`/Users/<name>/Downloads|Library|Desktop|Documents/...`), pasteboard/download
  paths, raw PII, or private client context. This repo is publicly readable.
  Caveat: the privacy test is regex-only — it does NOT catch real personal
  names (no NER detector) or relative `~/` paths, so a green `pytest` is not a
  privacy clearance; a human must still review before publishing.
- **`udalenie-prilozheniya-s-mac` scanner is scan-only**: its script must never contain
  deletion primitives (`rm -`, `.unlink(`, `rmtree`, `send2trash`, etc.) —
  enforced by `tests/test_udalenie_prilozheniya_s_mac.py`.
- **Plugin manifest**: two manifests, two rules. The Codex manifest
  (`.codex-plugin/plugin.json`, checked by `tests/test_plugin_manifest.py`) has
  `name` = `team-skills`, a semver `version`, `skills` = `./skills/`, and an
  `interface.defaultPrompt` list of 1–3 entries each ≤128 chars. The native
  Claude Code plugin manifest (`.claude-plugin/plugin.json`, checked by
  `tests/test_claude_manifest.py`) intentionally has **no** `version` field —
  Claude Code decides a plugin updated by `version` before git SHA, so a pinned
  version would stop `skills/` edits from reaching already-installed users.
  Don't "fix" the Claude manifest by adding a semver version.
- A skill should be triggerable by a normal human phrase, not just by
  `$skill-name`.

## Delivery Pipeline (two runtimes)

The same skill folders reach users two ways; both are covered by tests, so
changes here must keep the tests and the Russian user-facing messages intact.

- **Codex plugin** — the native Codex Git marketplace reads
  `.agents/plugins/marketplace.json` and installs `team-skills` from the public
  repository. Clean install, update, reinstall, and remove use only
  `codex plugin` commands. There are no user-facing downloaded executables,
  resident updaters, Scheduled Tasks, or LaunchAgents. Legacy artifacts are
  removed locally only after exact ownership checks. Any effective plugin
  change must increase the Codex manifest semver.
- **Claude Code sync** — `scripts/pull-skills.sh` copies the repo's skill
  folders into `~/.claude/skills/` (overridable via `CLAUDE_SKILLS_DIR` /
  `TEAM_SKILLS_SRC`; `TEAM_SKILLS_PULL=0` skips the network `git pull`). It is
  fail-closed on bad frontmatter, marks managed skills with a `.team-skill`
  sentinel, and prunes only its own orphans — never a colleague's local-only
  skill.

## Testing & CI

- For a bug fix, reproduce the failure on the original version when possible
  and repeat the same scenario after the fix. Verify that the check catches
  the reported failure before the fix and accepts the correct outcome after it.
  When relevant, try another affected example and a previously working case.
  If you cannot reproduce the failure, state what you verified and what
  remains unproven.
- Once the cause is known, check for similar failures only in directly related
  paths exposed to the same mechanism. Report findings outside the requested
  scope separately without fixing them.

- Run the affected checks locally before finishing a change:

  ```bash
  python scripts/check_changed.py --base origin/main
  ```

  Refresh the base through the normal Git workflow first. The command prints
  the resolved merge-base, reasons and test files. It considers committed,
  staged, unstaged and untracked changes independently, including both paths
  of a rename and deletions. A passing run describes the tested working tree;
  it does not certify different staged contents or a later commit.

  The explicit dependency map in `scripts/check_changed.py` selects whole
  per-skill test files and keeps all unmapped tests as shared validators.
  Cross-skill consumers are included. Catalog edits include their known
  consumers; a manifest version-only bump keeps manifest validators. A new
  skill/test, shared code/configuration, an unknown dependency, a missing base
  or missing mapped test triggers the full suite. Unresolved Git conflicts
  stop the command. Never maintain a hand-picked list of individual test IDs
  as the release gate. Update the map when adding a dependency to a mapped test.

  `--explain` shows the selection without running tests and is not a PASS.
  `--full` explicitly runs everything. After a targeted failure, fix the cause
  and repeat the selected run. Repeat a complete run only when a new change,
  failure, or unresolved concern requires it. Full CI remains mandatory for
  every PR, even if local checks passed. Do not add result caching yet: first
  measure the selected and full runs on the same state.

  Pytest configuration and coverage options live in `pyproject.toml`;
  selected runs disable partial coverage with `--no-cov`, while full runs
  retain the repository defaults. For local focused runs only, the selector
  passes `--local-sync-sample` to pytest. Initial Claude sync still copies all
  skills. Only repeat/update and name collision use two real skill folders.
  Delivery changes, full runs and CI exercise the entire library in all three
  scenarios. Shared helpers (`skill_dirs`,
  `load_frontmatter`, `load_registry`, `ROOT`, …) are in `tests/conftest.py`.

- The suite is organized by concern:
  - structure & registry: `test_skill_structure.py`, `test_registry.py`,
    `test_catalog.py`, `test_examples.py`, `test_known_exceptions.py`,
    `test_usage_feedback.py`, `test_domain_playbook.py`,
    `test_plugin_manifest.py`
  - safety & policy: `test_privacy.py`, `test_language_policy.py`,
    `test_udalenie_prilozheniya_s_mac.py`
  - per-skill behavior: `test_dopsoglasheniya_po_oplate.py`,
    `test_smeta_remonta_do_dogovora.py`, `test_perevod_smennyh_svodok.py`
  - delivery: `test_native_codex_delivery.py`,
    `test_plugin_version_bump.py`, `test_claude_sync.py`

- CI (`.github/workflows/tests.yml`) runs on every PR and on push to `main`:
  1. `pytest` (includes language-policy and privacy checks) on Python 3.11;
  2. requires a higher Codex plugin semver whenever `plugins/team-skills/`
     changes in a PR;
  3. installs Codex `0.144.4` on Windows and macOS and exercises local plus Git
     marketplace install, reinstall, update, list, and remove in an isolated
     `CODEX_HOME`;
  4. runs `claude-sync-smoke` for `scripts/pull-skills.sh`.

- If you touch Codex delivery, run the native marketplace smoke and the full
  suite. If you touch `scripts/pull-skills.sh`, also preserve the independent
  Claude sync contract.

## Git & PR Etiquette

- Develop on a feature branch; do not commit directly to `main`.
- Prefer separate PRs for changes that can be verified, accepted and reverted
  independently. Keep related parts of one fix together, including its tests
  and documentation.
- Commit only when asked; write clear, descriptive commit messages.
- Push with `git push -u origin <branch-name>`; retry transient network
  failures with exponential backoff.
- Push and opening a Pull Request are the normal completion of a change, not a
  step that waits for a separate publish request each time.
- Always show the scope of what will be sent before push - that is about
  transparency, not about asking permission.
- This repo has an automated `chatgpt-codex-connector[bot]` reviewer that
  comments on pull requests. Treat its comments as required triage, not
  optional noise: after opening or updating a PR, read what it posted. If you
  agree with a finding, fix it and push the fix. If you disagree, or you have
  a different read of the tradeoff, reply to the comment and explain your
  reasoning instead of silently ignoring it - do not just let it sit
  unanswered either way. The bot's own comments are exempt from the
  Russian-language PR-comment gate (`pr-language.yml`, sender-type check), but
  your replies are not: write them in Russian like any other human-facing PR
  comment, per `language-policy.md`.
- Before merging or recommending a merge, confirm that all started Codex
  reviews have finished and all material findings have been addressed.
  For each review type that ran (e.g. code or security), compare its latest
  reviewed revision with the current PR head if the SHAs differ. Get an
  updated review for any substantive changes it missed. An empty commit
  alone needs no new review. If you cannot verify a result or its coverage,
  state what remains unknown and leave merge readiness unconfirmed.

### PR description format

One format applies to every PR — skill or not — and to every author, human or
AI assistant in any harness. It is a shared rule, not a runtime contract: do
not fork it per runtime. A colleague must be able to name, without opening the
diff, the problem, the changed observable behavior, the boundaries of the
solution, and the evidence.

- Build the description in this order, keeping the Russian headings and field
  labels verbatim (they are technical contract terms): `## Проблема`
  (`Какую боль решает:`, `Для кого:`) → `## Что изменилось` (`Было:`,
  `Стало:`) → `## Границы` (`Когда не использовать:`, `Что не меняется:`) →
  `## Доказательства` (`Какие примеры доказывают полезность:`, `Проверки:`,
  and `Инвариант тестов:` only when tests changed). In the description each
  label is a plain list item as in the template (`- Когда не использовать: …`),
  without backticks or bold. The technical checklist comes after these sections
  and never replaces them.
- The four mandatory questions are the fields `Какую боль решает:`,
  `Для кого:`, `Когда не использовать:` and
  `Какие примеры доказывают полезность:`. `Когда не использовать:` stays
  mandatory for a non-skill PR too, and its exact label is parsed by
  `scripts/check_pr_governance.py` (CI job `pr-governance`), which fails a PR
  whose field is empty.
- Do not reconstruct the field-level rules from memory. The canonical Russian
  wording lives once in `CONTRIBUTING.md` § «Описание PR»;
  `.github/pull_request_template.md` is its fill-in form, kept in sync by
  `tests/test_pr_governance.py`.
