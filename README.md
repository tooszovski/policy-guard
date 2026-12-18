# Policy Guard

A plugin for Claude Code that reminds you of the Anthropic policies when you automate work with Claude: headless runs, cron, CI, scripts that touch tokens.

- **Skill `automation-policy-check`**: risk markers, a flag format, a stop rule for high risk, links to the official pages.
- **Bash hook**: asks for confirmation before commands with explicit high-risk markers (a subscription OAuth token on the command line, reading a stored login, a direct API call with a Bearer token, account rotation in a loop, changes to the Claude Code binary). Local, no network.
- **`guarded-headless` wrapper**: does not start a headless run in quiet hours or above a 5-hour usage threshold.
- **Circuit breaker**: a `StopFailure` hook writes a local marker after a usage limit or an account hold, and `guarded-headless` refuses to start while the marker is active (exit code 77).

```text
/plugin marketplace add tooszovski/policy-guard
/plugin install policy-guard@policy-guard-tools
```

Not an official Anthropic product and not legal advice. The official policy texts are the authority. Documentation below is in Russian.

---

# Policy Guard: проверки на политики Anthropic для автоматизаций с Claude

Плагин для Claude Code. Напоминает о правилах Anthropic, когда вы автоматизируете работу с Claude: headless-запуски, cron, CI, скрипты с токенами.

Это не официальный продукт Anthropic и не юридическая консультация. Плагин подсказывает, а не гарантирует соответствие. Первоисточник всегда текст политик.
## Что внутри

1. **Скил `automation-policy-check`.** Подключается сам, когда задача про автоматизацию, которая запускает Claude или трогает его учётные данные. Даёт маркеры риска, формат предупреждения, правило остановки при высоком риске и ссылки на первоисточники. Вручную: `/policy-guard:automation-policy-check`.
2. **Хук на Bash.** Если в команде есть явный маркер высокого риска (OAuth-токен подписки в командной строке, чтение сохранённого логина, прямой вызов API с Bearer-токеном, перебор аккаунтов в цикле), Claude Code спросит подтверждение и покажет причину. Остальные команды хук не трогает. Работает локально, без сети, команды никуда не записывает.
3. **Обёртка `guarded-headless`** для headless-запусков. Не стартует в тихие часы и при высокой доле 5-часового лимита.

## Установка

Нужны Claude Code, `git` и `python3`.

В сессии Claude Code:

```text
/plugin marketplace add tooszovski/policy-guard
/plugin install policy-guard@policy-guard-tools
```

Или из терминала:

```bash
claude plugin marketplace add tooszovski/policy-guard
claude plugin install policy-guard@policy-guard-tools
```

Полный URL тоже подходит: `https://github.com/tooszovski/policy-guard.git`.

Обновление: `/plugin marketplace update policy-guard-tools`. Автообновление включается в `/plugin` → Marketplaces.

## Хук: чего ждать

- Запрос подтверждения помечен `[plugin:policy-guard]`. Это вопрос, а не запрет: решаете вы.
- В `claude -p`, где ответить некому, такая команда будет отклонена, а Claude увидит причину.
- Хук видит только текст команды. Содержимое скрипта, который команда запускает, он не читает.
- В режиме `--bare` хуки плагинов не работают.
- Windows без Git Bash не поддерживается.

## guarded-headless

Обёртка передаёт все аргументы в `claude` без изменений:

```bash
guarded-headless -p "Собери сводку по README.md" --allowedTools Read
```

Внутри сессии Claude Code команда доступна сразу. Для cron и терминала скопируйте файл `plugins/policy-guard/bin/guarded-headless` из клона репозитория в каталог из `PATH`, например `~/.local/bin/`. После обновления плагина скопируйте заново.

| Переменная | По умолчанию | Что делает |
|---|---|---|
| `GUARDED_HEADLESS_QUIET_HOURS` | `01:00-07:00` | Тихие часы по местному времени. `off` отключает проверку |
| `GUARDED_HEADLESS_USAGE_FILE` | не задана | Файл со снимком расхода лимита. Не задана: проверка пропускается, в stderr пишется заметка |
| `GUARDED_HEADLESS_USAGE_MAX_PERCENT` | `90` | Порог доли 5-часового лимита, в процентах |
| `GUARDED_HEADLESS_USAGE_STRICT` | не задана | `1`: не запускать, если файл задан, но данных в нём нет |

Коды выхода: `75` тихие часы, `76` порог расхода, `77` выключатель, `64` ошибка настройки. В остальных случаях возвращается код самого `claude`.

Снимок расхода пишет ваш собственный status line. Пример: `plugins/policy-guard/examples/statusline-usage-snapshot.sh` (нужен `jq`). Данные о лимите есть только у подписок и обновляются, пока открыта интерактивная сессия. Обёртка сама в сеть не ходит и учётные данные не читает.

Обёртка только снижает нагрузку. Она не делает запрещённое использование разрешённым. Лимиты подписок рассчитаны на обычное индивидуальное использование. Для продуктов, общих сервисов и постоянной фоновой автоматизации нужен API-ключ из Claude Console.

## Выключатель (circuit breaker)

Хук `StopFailure` пишет локальный файл-маркер, когда сессия закончилась ошибкой `rate_limit`, `account_on_hold`, `authentication_failed` или `oauth_org_not_allowed`. Другие значения `error` маркер не создают. Пока маркер активен, `guarded-headless` не запускает `claude` и выходит с кодом `77`.

- `rate_limit`: маркер активен `GUARDED_HEADLESS_BACKOFF_MIN` минут (по умолчанию 60), потом запуск снова разрешён.
- `account_on_hold`, `authentication_failed`, `oauth_org_not_allowed`: маркер активен, пока человек не удалит файл. Обёртка печатает путь и команду удаления.
- Повреждённый файл маркера тоже даёт `77`: его нужно удалить вручную.
- Файл: `${XDG_STATE_HOME:-$HOME/.local/state}/guarded-headless/breaker.json`, путь меняется через `GUARDED_HEADLESS_BREAKER_FILE`. Внутри только категория ошибки и время. Текста сессии, промптов, токенов и данных аккаунта там нет.
- Как снять маркер: `rm -- <путь из сообщения>`.
- Хук не блокирует и не ломает сессию: при любой ошибке он молча завершается с кодом 0. Сети нет. Автоматического перезапуска по времени сброса и смены аккаунта нет.

Ограничение: выключатель не доказывает, что риск блокировки стал ниже. Он только не даёт скрипту сразу запускать следующий headless-прогон после такой ошибки.

## Первоисточники

- Claude Code, Legal and compliance: https://code.claude.com/docs/en/legal-and-compliance
- Anthropic Usage Policy: https://www.anthropic.com/legal/aup
- Consumer Terms: https://www.anthropic.com/legal/consumer-terms
- Commercial Terms: https://www.anthropic.com/legal/commercial-terms

## Отключение и удаление

Из терминала:

```bash
claude plugin disable policy-guard@policy-guard-tools
claude plugin uninstall policy-guard@policy-guard-tools
```

В сессии то же самое делается в `/plugin` на вкладке Installed.

## Лицензия

MIT, см. [LICENSE](LICENSE).

Claude, Claude Code и Anthropic — товарные знаки Anthropic PBC. Проект с Anthropic не связан и ею не одобрен.
