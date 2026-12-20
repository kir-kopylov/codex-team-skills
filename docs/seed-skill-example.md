# Как устроен командный навык

На примере [разбора плана](../plugins/team-skills/skills/razgrom-plana-na-naivnost/SKILL.md)
видно, как проверить пользу навыка до его передачи команде.

1. Найдите задачу в [каталоге](../catalog.md). Скопируйте первую фразу и приложите план.
2. [Инструкция](../plugins/team-skills/skills/razgrom-plana-na-naivnost/SKILL.md)
   задаёт порядок разбора. В [карточке](../plugins/team-skills/skills/razgrom-plana-na-naivnost/skill.yaml)
   указаны владелец, статус, примеры и границы применения.
3. Сверьте результат с [примером](../plugins/team-skills/skills/razgrom-plana-na-naivnost/examples/good-01-ai-automation-pitch.md).
   Найдите конкретный тезис, скрытое допущение и способ проверить его.
   [Контрпример](../plugins/team-skills/skills/razgrom-plana-na-naivnost/examples/anti-02-personal-attack.md)
   показывает границу между разбором идеи и нападками на автора.
4. [Известные ошибки](../plugins/team-skills/skills/razgrom-plana-na-naivnost/known-exceptions.yaml)
   помогают распознать повторный сбой и выбрать проверку.

Общая библиотека `codex-team-skills` содержит плагин `team-skills`.
Пример выше — один из навыков этого плагина. У каждого навыка есть собственная
задача и проверяемый результат.
