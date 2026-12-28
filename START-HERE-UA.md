# TensorShift · Як почати розробку

У комплекті вже є план і налаштування Codex. Код сервісу ще попереду. Основний напрям — **Predictive, Hardware-Aware LLM Routing**. Спочатку TensorShift навчиться перевіряти відповіді, далі — прогнозувати перевантаження й вибирати пристрій для нових запитів. Почни з прототипу **M01**. Його можна буде перевірити без ключів, платних моделей і PostgreSQL. На цьому етапі з’явиться команда `tensorshift demo`. Вона покаже, чому відповідь на 1251 цент проходить перевірку формату, але є хибною для замовлення на 1250 центів.

## Як відкрити проєкт

1. Якщо працюєш із ZIP, розпакуй його повністю. Якщо відкриваєш готову локальну папку, пропусти розпакування.
2. У Codex відкрий саме папку `tensorshift`, де поруч лежать `AGENTS.md`, `STATUS.md` та `START_TENSORSHIFT_EN.md`. Збережи приховану папку `.agents`. У Finder її можна побачити за допомогою `⌘⇧.`.
3. Створи новий чат Codex у цій папці. Вибери **один** англомовний запит нижче й надішли його в чат. Термінал і глобальні налаштування для цього не потрібні.

Загалом є **15 етапів і 75 завдань**. Порядок виконання — M00–M09 → R01 → R02 → R03 → M10 → M11. Дослідницькі завдання TS-061–075 виконуються перед TS-051–060. Усі ключі прогресу з попереднього плану збережені. Щоб перенести позначки зі старого HTML, натисни «Експорт» у ньому та «Імпорт» у новому. Стан виконання в `STATUS.md` потребує окремих технічних доказів.

## Перший запуск до прототипу

```text
Read AGENTS.md, STATUS.md, SKILLS.md and START_TENSORSHIFT_EN.md. Execute the development prompt through M01 inclusive (TS-001 through TS-010). Start with the first unverified task. Implement, test and document both milestones. Verify the wheel outside the checkout and run the ten-order demo twice. Use offline mocks only. Keep everything local and communicate in Ukrainian.
```

Якщо хочеш почати з одного короткого етапу, використай цей запит замість попереднього.

```text
Execute START_TENSORSHIFT_EN.md through M00 only. Implement TS-001 through TS-005, verify the installed CLI in a clean environment and update STATUS.md. Explain the result in Ukrainian. Stop before M01.
```

## До офлайн-MVP

```text
Follow AGENTS.md and execute START_TENSORSHIFT_EN.md through M08 inclusive. Resume from the first unverified task in STATUS.md. Use the relevant project skills. Complete all prerequisites, tests, fixes and evidence through the three-policy offline benchmark and replay. Keep external inference and publication disabled. Report in Ukrainian.
```

## До результату дослідження R03

Цей варіант доводить розробку до порівняння чотирьох стратегій під навантаженням. Потрібен один реальний локальний запуск M09. Віддалену NVIDIA та хмарний API можна відтворити на локальному стенді.

```text
Execute START_TENSORSHIFT_EN.md through R03 inclusive. Follow AGENTS.md, SKILLS.md and STATUS.md in build order. Finish the prerequisites through M09, then implement R01, R02 and R03 using docs/predictive.md. Measure local resource usage, verify five-minute forecasts against mature observations and compare the four routing policies on matched steady, burst and sustained-overload traces. Separate simulations from real evidence. Use local inference and isolated emulators only. Record negative results and report in Ukrainian. Stop before M10.
```

## Повна локальна v1.0

```text
Execute START_TENSORSHIFT_EN.md through M11 inclusive, from the first unverified prerequisite to the locally staged v1.0 candidate. Follow AGENTS.md, SKILLS.md and STATUS.md. Follow M00–M09, then R01–R03, then M10–M11. Implement Predictive, Hardware-Aware LLM Routing using docs/predictive.md. Verify forecasts and the effect of routing separately. Check energy boundaries and locality. Continue across milestones, verify each result and record evidence. Require real local inference at M09 and an actual isolated restore at M11. Keep external inference, paid calls, publication and live policy promotion disabled. Communicate in Ukrainian.
```

## Продовження в новому чаті

```text
Resume the implementation target recorded in STATUS.md. Read AGENTS.md, SKILLS.md and START_TENSORSHIFT_EN.md. Check the current files and prior evidence. Continue from the earliest unfinished or invalidated task through that target in docs/BUILD.md order, including R01–R03 after M09 whenever in scope. Preserve unrelated work and keep the original permissions. Report progress in Ukrainian.
```

Якщо в `STATUS.md` ціль ще не записана, скористайся одним із запитів із конкретним етапом. Для v0.1 обери M03, для v0.2 — M05, для v0.4 — M10.

## Перевірка без змін

```text
Inspect the current project instructions, list the TensorShift skills available in this folder, and identify the first unverified task with its acceptance check. Answer in Ukrainian. Do not edit files or start implementation.
```

## Де що лежить

| Файл | Призначення |
|---|---|
| [START_TENSORSHIFT_EN.md](START_TENSORSHIFT_EN.md) | Повний англомовний промпт із завданнями та критеріями завершення |
| [AGENTS.md](AGENTS.md) | Постійні правила роботи в цьому проєкті |
| [SKILLS.md](SKILLS.md) | Дев’ять локальних скілів і чотири додаткові скіли з плагінів |
| [STATUS.md](STATUS.md) | Стан реалізації, виконані перевірки й точка продовження |
| [docs/predictive.md](docs/predictive.md) | Правила вимірювання, прогнозування та порівняння стратегій |
| [docs/TensorShift-Uniqueness-UA.md](docs/TensorShift-Uniqueness-UA.md) | Аналіз конкурентів із 25 посиланнями |
| [docs/PLAN-UA.md](docs/PLAN-UA.md) | Технічний план українською |
| [docs/PLANNER-UA.html](docs/PLANNER-UA.html) | Особистий планер, який відкривається в браузері |

Якщо серед доступних скілів бракує назви, відкрий посилання на відповідний `SKILL.md` у `SKILLS.md`. Там є повна процедура для агента. Позначки в HTML-планері ведуться окремо від доказів у `STATUS.md`.

Розміщення файлів відповідає документації OpenAI про [проєктні інструкції](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md) і [локальні скіли](https://learn.chatgpt.com/docs/build-skills.md).
