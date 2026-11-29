# Передача контекста CRM

Срез: 2026-11-29, Europe/Moscow. Реализовано согласованное расширение
AI-помощника Groq CRM-325—CRM-331, поверх Dashboard и предыдущих блоков.
Head=0013. В backlog 277 [x]: CRM-001—CRM-144, CRM-146—CRM-271, CRM-325—CRM-331.
CRM-145 остаётся открытой; следующий прежний этап начинается с CRM-272.

## 1. Как продолжить

Прочитать AGENTS.md и все шесть обязательных документов. Приоритет требований
не менялся; последующие исторические записи отражают прежние срезы, актуальное
состояние счетов и Dashboard описано здесь и в API/DATABASE/ARCHITECTURE.
Следующий ID — CRM-272 (этап полного тестирования), вне завершённого запроса;
не переходить автоматически без нового задания.
Не повторять работу CRM-196/207—249 и не запрашивать уже согласованные решения.

Решения владельца: SPECIFICATION §8.4, draft → issued → paid; отменять только
issued, с обязательной причиной. Повторные issue/paid/cancel идемпотентны.
paid отменять нельзя. Серверные даты, company IANA timezone, отдельные snapshots
клиента/компании, заполненные банковские поля РФ. Prefix-YYYY-NNNNNN, год компании.
Новые настройки NULL; admin заполняет название/timezone/prefix перед issue.
Документы хранятся бессрочно; sales архивирует документы своих сделок; менять
клиента сделки запрещено при любых документах либо счетах сделки.

## 2. Текущий блок: реализация, проверки и ограничения

### Автозапуск и сохранение первого admin (2026-11-29)

По прямому запросу владельца добавлен root start.sh и расширен scripts/start.sh:
Docker/Compose → отсутствующий .env со случайными секретами → build/up/wait →
alembic upgrade head → python -m app.bootstrap → Backend health → URL Frontend.
Существующий .env (включая GROQ_API_KEY) сохраняется. scripts/init_env.py запускается
host python3 либо Docker python:3.12-slim. Проверка Compose config не печатает секреты.

Первый admin по умолчанию admin@example.com / случайный token_urlsafe(32).
CRM_ADMIN_EMAIL/CRM_ADMIN_NAME задаются в окружении самого первого запуска.
Backend bootstrap использует users.service и lock43048/audit, интерактивный app.cli
сохранён. Пользователь sales с таким email не повышается. Существующий admin
означает skip без сброса пароля/нового файла с выдуманными учётными данными.

Учётные данные в backend/.local/first-admin.json, plaintext по явному запросу:
600, parent700, владелец UID хоста через docker exec --user UID:GID, .local в Git
исключён. Файл записывается полностью/fsync/exclusive link до commit; при прерванном
создании повтор использует тот же пароль. Symlink/public parent отвергаются.
JSON содержит начальный пароль и не обновляется после его ручной смены.
Пароль не в argv/stdout/log, .env не перезаписывается. Рабочую БД не запускали.

Проверки: полный PostgreSQL pytest **729 passed**, 1 прежний Starlette warning,
102.56s; 7 новых bootstrap-тестов (создание/повтор/private permissions, восстановление
после ошибки, symlink/публичный каталог, .env сохранение, shell порядок/путь с пробелами/
ошибка миграции, запрет повышения sales). Реальный app.bootstrap в отдельном процессе
на crm_test: создан admin, повтор сохранил файл, пароль не попал в вывод.
Оркестрация Docker start.sh проверена через mock docker, полный dev build/up не
запускался. sh -n, black --check (162 файла), git diff --check прошли.
Тестовый Compose остановлен, tmpfs/временные credentials удалены. Head=0013,
Frontend/API/схема БД и бизнес-ID не менялись, следующий прежний ID — CRM-272.


### Единый стиль Python — Black (2026-11-29)

По прямому запросу владельца приложение Backend, tests и migrations/env.py
отформатированы Black 26.10.1: 134 файла изменены, 26 уже соответствовали стилю.
13 применённых migrations/versions сохранены побайтно (AGENTS.md), force-exclude
закреплён в pyproject.toml. AST всех 173 Python-файлов до/после совпадает.
Никаких изменений бизнес-логики/API/схемы БД; head=0013.

Black закреплён как dev extra, line-length=88, target-version=py312,
required-version=26.10.1. Установка из корня:
`backend/.venv/bin/pip install -e 'backend[dev,test]'`.
Проверка `backend/.venv/bin/python -m black --check backend` — 160 файлов без
изменений, exit 0. Полный `CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests -q`:
**722 passed**, 1 прежний StarletteDeprecationWarning, 103.00s.
git diff --check — exit 0. Тестовый Compose остановлен, tmpfs удалён;
рабочая БД/.env/Frontend не менялись. Black — форматтер; отдельные Backend
линтер и typecheck по-прежнему не настроены. Backlog статусы не менялись,
следующая бизнес-задача — CRM-272, CRM-145 отдельно открыта.


### AI-помощник Groq CRM-325—CRM-331

- Прямое решение владельца: это Groq, ключ GROQ_API_KEY уже в .env, реализовать
  предложенные справки/анализ/аналитику/документы/черновики. Ключ не печатался и
  не копировался в код; .env не менялся. Новый блок после последнего ID 324.
- Модуль backend/app/modules/assistant: provider/prompts, schemas, router →
  service/tools/rag → repository и действующие бизнес-сервисы. Frontend
  modules/assistant/AssistantPage.jsx, services/assistant.js, route/nav и ссылки
  «Подготовить справку»/«Проанализировать сделку». Сначала заполняется форма,
  Groq вызывается пользователем. Все действия бизнес-данных read-only.
- Groq SDK, модель openai/gpt-oss-120b, reasoning_effort=high, JSON/Pydantic.
  Реальный Groq отклоняет JSON mode вместе с tools; tool-фаза завершает ответ
  function finalize, card context и последний шаг — JSON mode без tools.
  Не возвращать комбинацию response_format+tools: покрыто regression test.
  Инструмент search_address из примера владельца не относится к CRM и не подключён.
- /assistant/ask и /assistant/index — POST с cookie/CSRF. Allowlist инструментов,
  scope текущего actor, повторная аутентификация/роль/доступ к источникам до сети
  и перед возвратом. Изменений сущностей, SQL от модели, отправки сообщений нет.
  Источники — только server-generated URLs; цитаты из найденного текста.
  Модель может ошибаться в формулировках/числах, пользователь проверяет источники.
- Миграция 0013: assistant_document_indexes/chunks, TSVECTOR STORED/russian GIN.
  Это конфиденциальный производный текст, включать в защиту/backup БД. Бинарные
  файлы по-прежнему private storage. Поиск через текущий Document→Deal scope;
  смена owner не требует переиндексации. Архивные файлы не ищутся.
- RAG полнотекстовый, не embeddings. Подготовка до 3 файлов за нажатие, retry
  отдельных partial/empty/failed. 180000 символов, 400 единиц, chunks 1600/1400,
  отдельный killable process deadline15s/CPU12s; Linux AS1GiB, на macOS без лимита
  памяти. PDF/DOCX/XLSX, без OCR/макросов/вычисления формул. Полнота поиска
  ограничена подготовкой/парсингом/лексикой; warnings и coverage не скрываются.
- Каждый вопрос независим, последние 10 ответов только в состоянии страницы.
  Смена контекста remount/abort, mutation gcTime=0 и actor-check; 401 очищает
  сессию. У провайдера timeout60s/retry0; максимум5 шагов, 3 tool calls за шаг,
  контекст100000 символов. In-process лимит 1 запрос/user, 4/process, без
  распределённого rate limiter/бюджета. Полные контракты/ошибки — API §14.
- Полный `CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests -q`:
  **722 passed**, 1 прежний Starlette warning, 96.65s. Из них 25 новых AI-тестов:
  scope, owner/role/session change, tool/JSON/citations validation, реальные
  extractor PDF/DOCX/XLSX/subprocess, partial index, provider error mapping,
  migration roundtrip/alembic check. Тестовый provider не вызывает сеть.
- Полный frontend из frontend: `npm exec --yes --package=node@22 -- node node_modules/vitest/vitest.mjs run --reporter=dot --maxWorkers=4`:
  **184 passed** (5 новых AI-тестов). `npm run lint` без предупреждений,
  Vite build успешен, chunk warning 853.26kB/gzip252.19kB сохранён.
  git diff --check exit0, wheel собран, prompt включён в архив.
- Отдельный live smoke с настоящим ключом/SDK и синтетическими crm_test данными:
  успешная справка по сделке, затем чтение PDF/индекса и цитата предоплаты 50%
  со Страницей1 и URL документа. В браузере sales получил тот же RAG-ответ,
  проверены loading/подготовка/источники, переход из сделки, 320px без overflow,
  console error/warn нет. Рабочая БД/реальные данные провайдеру в smoke не отправлялись.
- Тестовые Vite/Uvicorn/Compose остановлены, tmpfs/seed/credentials удалены,
  browser tab закрыт, viewport сброшен. Рабочие миграции не применялись:
  перед использованием обновить зависимости Backend и выполнить upgrade head.
  Backend lint/typecheck не настроены. OCR/embeddings и production SLA не добавлены.

### Dashboard Frontend CRM-263—CRM-271

- /dashboard и пункт навигации SessionGate. modules/dashboard: DashboardPage.jsx,
  Charts.jsx, moneyGeometry.js; services/dashboard.js. Backend/схема не менялись.
  API бизнес-определения по-прежнему SPEC §9.1 / API §11.3.
- KPI/счета из summary, этапы из deals-by-stage, месяцы из revenue; только
  admin/manager получает sales-by-users. Для sales личный scope и нет командного
  блока/запроса. Валюты из каталога. Запросы/AbortSignal — общий API-client.
- Период и валюта RHF/Zod применяются кнопкой, живут в URL, browser history
  восстанавливает форму. Ошибочные URL не загружают агрегаты. Query keys содержат
  actor id/role/фильтры. При смене периода старые запросы отменяются, старые числа
  не подставляются. Loading/empty/error/retry и общий refresh; 401 очищает кэш.
- Графики — горизонтальные полосы по валютам, собственные шкалы. Деньги остаются
  строками, BigInt применяется только к геометрии столбца, в Number переводится
  ограниченное отношение. Никаких межвалютных сумм/FX/Frontend бизнес-расчётов.
  Подписи точные, есть keyboard-доступные details/таблицы. Таблицы прокручиваются
  локально. Это browser smoke, не аудит WCAG/production performance.
- Полный Frontend из frontend: `npm exec --yes --package=node@22 -- node node_modules/vitest/vitest.mjs run --reporter=dot --maxWorkers=4`:
  **179 passed** (15 файлов), из них 20 Dashboard. Проверены роли/URL/валидность,
  точные суммы/нулевые данные, loading/отмена старого запроса, per-block ошибки и
  retry/403/401/cache, таблица, AbortSignal/credentials/no-store.
- Backend Dashboard: `CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests/test_dashboard_api.py -q`:
  **62 passed**, 1 прежний Starlette warning. Полный Backend suite в этом
  Frontend-блоке не повторялся; предыдущий полный запуск — 697 passed.
- `npm run lint` — 0 warnings/errors; production build Vite через Node 22 успешен,
  предупреждение о JS chunk >500kB сохранено. `git diff --check` — exit 0.
- Browser: настоящие Vite/FastAPI + disposable PostgreSQL crm_test, данные взяты
  из fixture test_dashboard_api. Для 2026-02-01 admin/manager: клиенты 3/2 новых,
  активные 300.01 RUB; won 0.02 RUB и 500.00 USD; issued 66.66 EUR/55.55 RUB,
  paid 0.03 RUB/55.55 USD. Sales: клиенты 2/1, активные 100.01 RUB, won 0.02 RUB,
  issued/overdue 11.11 RUB, paid 0.03 RUB. Значения совпали с SQL-агрегатами и
  ожидаемыми данными fixture; у sales нет чужих/USD/client-only записей.
  Проверены EUR-фильтр, раскрытие таблицы, графики, logout/login трёх ролей,
  320/768/1280px; document.scrollWidth=viewport, console error/warn нет.
- Тестовая вкладка закрыта, viewport сброшен; серверы/Compose остановлены,
  временные credentials/seed/tmpfs удалены. Рабочие БД и .env не менялись.

### Dashboard CRM-250—CRM-262

- Новый modules/dashboard: schemas.py, router.py → service.py → repository.py;
  router подключён в app/api/v1/router.py. Реализованы summary/deals-by-stage/
  sales-by-users/revenue/invoices. Frontend не менялся; начинается с CRM-263.
- Владелец подтвердил определения в SPECIFICATION §9.1: issued — текущий issued,
  paid — paid; события периода created_at/closed_at/issue_date/paid_at; архивные
  сделки исключаются из воронки, счета сохраняются; sales — уникальные клиенты
  собственных сделок. Полный технический контракт/нулевые значения — API §11.3.
- Клиенты: неархивные, total за всё время, new в период; currency не фильтрует
  клиентов. Sales EXISTS собственной неархивной сделки. Для всех сделочных
  агрегатов архивные сделки исключены. Текущие owner/stage/amount, не исторический
  срез. Sales-by-users только admin/manager. Остальные endpoints персональны для sales.
- Период включительный в IANA timezone компании, без UTC fallback; до настройки
  409/COMPANY_NOT_CONFIGURED. Опциональные границы, неизвестные query поля запрещены.
  Суммы NUMERIC SUM отдельно по валютам, JSON-строки с 2 знаками; без общего итога/FX.
- Каждому endpoint нужны 2 SQL запроса: настройки и aggregate statement snapshot.
  Scope/период/валюта до GROUP BY; EXISTS клиентов не размножает их, invoice_items
  и связи договоров не загружаются. summary объединяет все KPI в одном statement.
  Между разными HTTP-запросами данные могут меняться; production p95 не измерялся.
- Миграций/новых таблиц/индексов нет, head=0012. Кэш/фоновые процессы не добавлялись.
- `CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests/test_dashboard_api.py -q`:
  **62 passed**, 1 прежний StarletteDeprecationWarning.
- Та же команда с `backend/tests -q`: **697 passed**, 1 прежний warning, 91.45s.
  Проверены точные суммы/превышение лимита одной сущности, все роли/disabled/401/403,
  исключение чужих и client-only счетов у sales, уникальность клиентов, архивы,
  смена owner, валидация/пустой результат, DST/границы суток/месяцы/события,
  согласованность endpoints и постоянный бюджет read-only SQL без N+1.
- `git diff --check` — exit 0. Backend lint/typecheck не настроены. Frontend,
  сборка и браузер в этом Backend-блоке не запускались. Тестовый Compose остановлен,
  его tmpfs удалён; dev/prod БД не затрагивались.

### Предыдущий блок счетов


- Backend invoices/workflow.py: блокировки, Decimal-пересчёт, numbering UPSERT,
  snapshots, приватный PDF Document, audit и commit; переходы/overdue/history.
  PDF отдаётся после проверки scope, без повторного рендера.
- Settings router/service/repository/schemas и CompanySettings: admin GET/PATCH,
  реквизиты, банк, валюта, IANA timezone и префикс; миграция 0012 добавляет поля
  настроек и invoices.company_snapshot/cancel_reason. Старые миграции сохранены.
- CRM-217 заменена эквивалентным ReportLab шаблоном (владелец разрешил альтернативы):
  A4, встроенные Liberation Sans/Cyrillic, лицензия включена в wheel, длинные строки,
  повторяемая шапка таблицы и многостраничность. Нативный браузер рендеру не нужен.
- Frontend modules/invoices и services/invoices.js: список/URL-фильтры/пагинация,
  RHF/Zod формы и позиции, server preview, создание из сделки/валюта, карточка,
  подтверждённые финансовые действия, история, PDF Blob, договорные связи,
  вкладка клиента; admin CompanyPage. Кэш привязан к сессии, AbortSignal/CSRF.
- Полный Backend: `CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests -q`:
  **635 passed**, 1 прежний StarletteDeprecationWarning. Без этой переменной
  PostgreSQL-тесты пропускаются (не считать такой запуск полной проверкой).
- Полный Frontend из frontend: `npm exec --yes --package=node@22 -- node node_modules/vitest/vitest.mjs run --reporter=dot --maxWorkers=4`:
  **159 passed**. Ограничение workers предотвращает конкуренцию CPU между suites;
  сложному RHF/lookup сценарию дан timeout 15s. Assertions сохранены.
  После ссылки скачивания в PDF-диалоге повторены 17 тестов экрана счетов.
- `npm run lint`: 0 warnings/errors. Сборка Vite (Node 22) успешна;
  остаётся предупреждение chunk >500kB (832.98kB, gzip 247.05kB).
  `git diff --check` — exit 0. Backend lint/typecheck не настроены.
- Миграции: полная цепочка на пустой БД, 0011→0012, downgrade/upgrade,
  alembic check и сохранение draft проверены pytest. Конкурирующие issue и
  paid/cancel проверены независимыми реальными PostgreSQL-транзакциями.
- Wheel собран через `pip wheel --no-deps --wheel-dir /tmp/crm05-own-wheel ./backend`;
  оба шрифта и LICENSE присутствуют в архиве.
- Browser smoke: реальная изолированная crm_test, admin settings, создание из
  EUR-сделки, 2.500 × 1234.56 = 3086.40, issue и нумерация, paid/cancel, пустая
  причина не принимается, история, вкладка клиента, sales scope, paid-фильтр.
  Скачанный PDF побайтно равен private object, кириллица/банк/суммы извлечены pypdf.
  Poppler визуальная QA: обычный счёт и 9 страниц с длинными позициями.
  На 320/768px document.scrollWidth равен viewport; console error/warn нет.
- Ограничение просмотра: встроенный браузер не показал PDF iframe; загрузка
  успешна. В диалоге есть явная ссылка скачивания и инструкция для браузера без
  PDF viewer. Сами PDF проверены отдельно, просмотр зависит от браузерного viewer.
- БД и файловая система не образуют ACID: компенсация при обычном rollback
  удаляет новый файл. Неоднозначный COMMIT при потере соединения сохраняет PDF,
  пишет invoice_commit_uncertain, повтор issue безопасен. Crash/ошибка удаления
  могут оставить orphan; автоматической очистки нет. Сверять с метаданными БД.

Далее — решения и результаты предыдущих блоков; указания «issue/PDF ещё впереди»
в исторических описаниях заменены текущим срезом выше.

## 3. Отложенные задачи и зависимости

Владелец явно согласовал отсрочку CRM-070—CRM-072 до появления моделей, затем
попросил физически переместить CRM-071 и CRM-072 в соответствующие этапы.
ID и отметки [ ] сохранены; порядок размещения важнее числового ID:

| ID | Где и когда выполнить |
|---|---|
| CRM-071 | Выполнена в текущем блоке через общую защищённую выборку CRM-160; отдельного дублирующего repository нет. |
| CRM-072 | Выполнена с реальными Invoice и scope; клиентский список счетов доступен через API. |
| CRM-088 | Выполнена в блоке CRM-177—CRM-191: реальный защищённый список документов клиента. |
| CRM-089 | Выполнена: реальная вкладка счетов клиента с пагинацией/scope. |

Ранее перенесённая CRM-102 завершена после появления модели/связей Deal.
Проверяются все сделки, включая архивные; отказ STAGE_IN_USE содержит число.
Блокировки назначения/деактивации проверены на независимых соединениях.

CRM-070/087 больше не отложены: защищённый клиентский endpoint и вкладка готовы.
Остальные отсрочки не блокируют следующие доступные задачи. Другие незавершённые
бизнес-задачи не разрешено выполнять заранее без запроса владельца.

CRM-076—CRM-080 используют действующий GET /api/v1/clients. Сортировка/поиск/
фильтры применяются сервером до total/page; Frontend не фильтрует текущую страницу.
Параметры лежат в URL и query key, история браузера восстанавливает их. Поиск
применяется кнопкой или Enter. Фильтр/сортировка/размер страницы сбрасывают page=1.
Устаревшие запросы отменяются через AbortSignal; приватный кэш очищается при
выходе/401 списка и перед сменой пользователя. SessionGate проверяет /auth/me.
Автоматического refresh нет: после истечения сессии требуется вход.
Обращения через браузер требуют credentials и корректный FRONTEND_ORIGIN;
для auth-мутаций сервис получает /auth/csrf перед каждым запросом.
VITE_API_BASE_URL используется в services/api.js; по умолчанию localhost:8000/api/v1.
CRM-090—CRM-092 завершены для всех доступных клиентских экранов;
перенесённые вкладки и отсутствующие бизнес-модули в эту приёмку не входят.
Текущие формы и карточка уже используют единый service и Query. Новые маршруты:
/clients/new/company, /clients/new/individual, /clients/:clientId, /clients/:clientId/edit.
В карточке доступны общая информация, контакты, сделки и документы; вкладки будущих модулей
не подменены пустыми ответами. Технические правила форм/PATCH — ARCHITECTURE.md.
Даты в карточке пока не показываются до источника timezone компании; поля времени
и их UTC-хранение на Backend не менялись.

Текущий блок этапов: GET /deal-stages с пагинацией/фильтром активности;
include_inactive=true и все изменения — только admin. POST создаёт обычный
этап; PATCH меняет только name; reorder принимает полную перестановку обычных,
включая неактивные, terminal stages остаются won/lost в конце. code/flags/position
не редактируются PATCH; DELETE нет. Активация/деактивация сохраняет тип этапа.
Миграция 0005 создаёт пять начальных строк автоматически; runtime CLI seed
идемпотентен, не восстанавливает неполный справочник молча. Детали — API.md.

В предыдущем блоке владелец подтвердил зависимый порядок: выполнить
CRM-161—CRM-168, CRM-174/176, оставить CRM-169—CRM-173 и CRM-175 открытыми.
CRM-169 требует CRM-192—CRM-195; CRM-170—CRM-173 также CRM-202—CRM-203 и invoice
service/DTO/scope. CRM-175 — CRM-209 и CRM-217—CRM-227 (сохранение PDF — CRM-225).
В текущем блоке зависимость счетов и CRM-169—CRM-173 уже реализованы.
CRM-175 закрыта в новом блоке issue/PDF; API-заглушек нет.

## 4. Решения и причины

Подробности действующих правил не дублируются: см. разделы Backend/Auth/Clients
в ARCHITECTURE.md и API.md. Причины выбора:

- Синхронный SQLAlchemy 2 + psycopg 3: простой модульный монолит для 5–20 пользователей.
  Сессия на запрос; service делает commit, закрытие Session откатывает незавершённое.
  UUID4 генерируется при INSERT приложением, UTC/TIMESTAMPTZ и серверные defaults.
- Серверные cookie-сессии: отзыв/истечение проверяются по БД, наружу не выдаются
  хеши паролей или токены в JSON. Refresh ротирует токен вместо бесконечного
  продления от любого чтения. Блокировка/смена роли/пароля отзывают сессии.
- Argon2id; новые пароли 12–1024 символа. CLI спрашивает пароль дважды скрыто,
  не передаёт его аргументом и не сбрасывает существующего admin.
  Последнего активного admin нельзя отключить/понизить.
- Общий каталог клиентов/контактов доступен всем ролям, автор не является владельцем.
  Архивирование admin/manager. Проверки будущих сделок используют владельца сделки,
  а не created_by клиента/документа.
- Дубликаты — предупреждение, не уникальный ключ клиента и не автоматическое слияние.
  Поэтому совпадения допускаются после осознанного подтверждения в импорте.
- PostgreSQL unique partial index защищает основного контакта; сервис меняет прежний
  и новый флаги вместе, чтобы не оставлять два основных или терять контакт.
- Advisory transaction locks 43048 (пользователи/сессии) и 67069 (контакты):
  простая сериализация согласованных изменений, затем row locks. Для текущего
  масштаба выбрано вместо распределённой инфраструктуры.
- Импорт stateless и ограничен: preview по умолчанию, повторная проверка перед apply,
  один commit вместе с аудитом. Нет хранения загруженных таблиц и черновиков импорта.
- PostgreSQL хоста использует 5433, поскольку 5432 был занят. В Docker порт 5432.
  Тестовая БД вынесена на 5434 и tmpfs для независимости от данных разработчика.

Решения владельца при первоначальном аудите, которые нужно сохранить для будущих этапов:

| Решение | Текущий статус |
|---|---|
| Просрочка уже в день due_date: issued + due_date <= текущей даты + paid_at=NULL. | Финансового кода нет; исправлена формула в DATABASE.md. Источник бизнес-даты в timezone компании ещё определить. |
| Каждую строку счёта округлять ROUND_HALF_UP до 2 знаков; total — сумма округлённых строк. | Уточнено в архитектуре; внедрить с тестами на этапе счетов. |
| Банковские реквизиты — структурированный формат РФ. | Нет полей/миграции/UI; имена полей, валидацию и snapshot согласовать перед settings/PDF (CRM-223). |
| Загруженный файл contract может быть черновиком без карточки contracts. | Исправлено прежнее жёсткое правило DATABASE.md; Бессрочное хранение без автоматической очистки, обычный scope документа (решение 2026-11-29). |
| Сброс пароля admin — временный пароль с обязательной сменой на следующем входе. | Не реализован: нет reset endpoint, флага обязательной смены или миграции. Назначить явную задачу перед реализацией; не считать это CRM-044. |
| Для sales не вводить дополнительные permissions; импорт запрещён, документы без своей сделки недоступны; разрешённая валюта выбирается в своих сделках/черновиках. | Импорт/общие политики реализованы; Deal.currency и валютный справочник готовы. Scope и выбор поддерживаемой валюты подключены к API сделок и черновиков счетов; issue/PDF ещё впереди. |

Решения владельца для CRM-103—CRM-111:

- archived_at у Deal, единообразно с остальными архивируемыми сущностями;
  SPECIFICATION.md приведена в соответствие.
- Минимальный singleton company_settings(id=1, default_currency=RUB, timestamps)
  разрешён как зависимость CRM-109; реквизиты/timezone/API редактирования позже.
  Источник default — БД через crm_default_currency(), env его не подменяет.
- Принадлежность контакта клиенту защищена составным FK; перенос используемого
  контакта возвращает CONTACT_IN_USE вместо ошибки БД. Редактирование остальных
  полей контакта не затронуто. API сделок дополнительно валидирует и блокирует связи.
- Архивирование и повторное открытие terminal → обычный этап — только admin/manager
  (последний прямой ответ владельца для CRM-112—CRM-125). Sales закрывает свои
  сделки, но не архивирует и не открывает их повторно; /stage очищает даты/причину
  при разрешённом возврате, сохраняя прежнюю причину в истории и аудите.

Решение владельца для Frontend: до полных company_settings.timezone время
истории/закрытия показывается явно UTC, без локальной зоны браузера.
Валюту по умолчанию UI читает из БД через read-only /deals/options; автоматический
выбор при создании не посылает currency. Ответственные — /deals/options/owners
только admin/manager, только id/full_name активных пользователей.

Предпочтение владельца: существующий README не заменять целиком; дополнять и
исправлять устаревшие части. Бизнес-требования самостоятельно не менять.

## 5. Карта кода и изменений

Точный список файлов каждого блока: git show --stat <commit>.
Ниже — точки входа; перечисление endpoint и DTO остаётся в API.md.

| Файлы/модули | Назначение / основные коммиты |
|---|---|
| docker-compose.yml, docker-compose.test.yml, scripts/start.sh и stop.sh, Dockerfiles, .env.example, .gitignore | Окружение; 6fb382e, 6875774, a9e29b9; последующие блоки расширяли Compose/env. |
| backend/app/core, shared/models.py, api/v1, main.py | Настройки, DB, миксины, ошибки/логи/health, политики; 526882c, 463f084, 33578ec. |
| backend/app/modules/auth, users, audit; app/cli.py | Авторизация и пользователи; 588aca7, 35f7856. AuditLog не предоставляет HTTP чтения. |
| modules/clients/models.py, schemas.py | Client, Contact и DTO; e134e3b. |
| modules/clients/router.py, service.py, repository.py, duplicate_rules.py | API карточек и поиска; 15b4c3d, c013aef; нормализация выделена в 5bb2f1f. |
| modules/clients/contact_* | API контактов; a2bdb15. |
| modules/clients/transfer_* | CSV/XLSX; 5bb2f1f. |
| modules/deals/models.py, stage_*, seed.py; migrations/versions/0005_deal_stages.py; test_deal_stages/test_stage_concurrency/test_stage_migration | Этапы, API, транзакции, seed, миграционные и конкурентные проверки. |
| modules/deals/models.py, schemas.py, validation.py; modules/settings; shared/currencies.py; migrations/versions/0006_deals_currency.py | Модель сделки, связи, Decimal, default из настроек, валютный справочник и защита назначения этапа. |
| modules/deals/router.py, service.py, repository.py; migrations/versions/0007_deal_stage_history.py | API сделок, SQL scope, фильтры, блокировки, workflow и история с аудитом. |
| frontend/src/modules/deals, services/deals.js; clients/ClientDetailPage; backend deals options/views и clients router | Воронка/таблица/формы/история/клиентская вкладка; ограниченные read-only справочники, подписи связей с eager JOIN и обновлением после мутации FK. |
| backend/tests | 26 test_*.py плюс conftest.py: foundation/API/auth/users/permissions/scope, models/schemas/migrations, client/contact/transfer. |
| frontend/src/App.jsx, main.jsx, modules/auth, modules/clients, services, test; vitest.config.js; package*.json | React SPA: сессии, список, создание/редактирование, карточка и контакты. ClientFormPage/ClientDetailPage/ContactsPanel, схемы forms.js, FormField, общий useSessionError. |
| docs и README | Контракты/решения/отметки; 274934a переносит CRM-071/072. |

Цепочка Alembic: 0001 baseline без бизнес-таблиц → 0002 users/user_sessions →
0003 audit_logs → 0004 clients/contacts → 0005 deal_stages с пятью начальными строками
→ 0006 deals/company_settings, composite FK и функции/триггер
→ 0007 deal_stage_history.
Фактические девять прикладных таблиц плюс alembic_version перечислены в DATABASE.md.
Не изменять применённые миграции, новые модели импортировать в migrations/env.py.

## 6. Исторические проверки предыдущих блоков

Проверки блока CRM-126—CRM-144/087 (+ зависимость CRM-070), 2026-11-29:

- Frontend: **112 passed в 10 файлах** (Vitest/RTL, финальный прогон Node 22 через
  npx --package=node@22 node frontend/node_modules/vitest/vitest.mjs run --root
  frontend --reporter=dot). HTTP boundary, строковые деньги, RHF/Zod, URL/back,
  ролевые ограничения, клиентская вкладка, DnD/keyboard button, закрытие/lost reason,
  CSRF, cache invalidation/401, no optimistic move, ошибки/черновик/pending проверены.
- npm --prefix frontend run lint и npm --prefix frontend run build — exit 0.
  Сборка предупреждает об общем JS chunk >500 kB; порог не отключён. Новых
  зависимостей/lock-изменений нет, разбиение bundle можно рассмотреть отдельно.
- Backend: **404 passed, 1 warning** (прежний Starlette/httpx), 14 новых сценариев
  test_deal_ui_options: минимальные ролевые справочники, валюта БД, CRM-070 scope
  до count/page, неизвестный/архивный клиент и актуальные подписи после смены FK.
  alembic check — нет новых операций; head остаётся 0007, миграции не менялись.
- Реальный browser smoke на временной PostgreSQL crm_test и отдельных портах
  8001/5174: вход manager, Kanban (663×741), карточка, проигрыш с причиной,
  успешное закрытие/актуальная подпись/история UTC, вкладка клиента и создание
  с суммой 9999999999999.99 и default RUB, возврат и выход. Браузер выявил stale
  eager-loaded stage_name после мутации: исправлено expire связей и покрыто
  регрессией. Полный браузерный прогон всех ролей/размеров — CRM-145, не выполнен.
- git diff --check — exit 0. Тестовые серверы и Compose остановлены, tmpfs с
  временными UI-записями удалён. Dev/prod данные не затрагивались.

Исторические проверки блока CRM-112—CRM-125, 2026-11-29:

- Полный Backend: CRM_TEST_DATABASE_URL=... backend/.venv/bin/python -m pytest
  backend/tests -q — **390 passed, 1 warning** (прежний Starlette/httpx).
  Добавлены 79 сценариев в test_deal_api/test_deal_history_migration/
  test_deal_writes. Проверены три роли, SQL scope/count/page, чужой=несуществующий
  404, фильтры и сортировка/экранирование q, точные суммы, default/явная валюта,
  связи и архивные/неактивные цели, PATCH allowlist/NULL/CSRF, закрытие/проигрыш,
  обязательная причина, no-op/история, права архива/повторного открытия, аудит rollback.
- Миграции: пустая схема → head, 0006 → 0007 с сохранением прежней сделки,
  повторный upgrade, downgrade до 0006 и повторный upgrade; старые сделки не
  получают вымышленную историю. alembic check — нет отличий metadata от БД.
- Реальные конкурентные соединения: два разных перехода образуют цепочку истории,
  одинаковый переход сохраняется один раз, создание против деактивации даёт
  согласованный результат, actor перечитывается после ожидания user lock.
- Frontend не менялся; браузер, Frontend tests/lint/build не запускались.
  Backend линтер/type checker не настроены. Dev/prod БД не изменялись.
- git diff --check — exit 0; отдельный тестовый Compose остановлен после проверок.

Исторические проверки блока CRM-103—CRM-111 + CRM-102, 2026-11-29:

- Полный Backend: CRM_TEST_DATABASE_URL=... backend/.venv/bin/python -m pytest
  backend/tests -q — **311 passed, 1 warning** (прежний Starlette/httpx),
  50 новых сценариев в test_deal_models/test_currencies/test_deal_migration/
  test_deal_concurrency. Проверены FK/NULL/контакт другого клиента, CONTACT_IN_USE,
  точность и отрицательные/NaN/overflow/float суммы, default БД для ORM и SQL,
  явная валюта, сохранность старых сделок, UTC, роли/401 и пагинация валют.
- Пустая схема → head, 0005 → 0006, повторный upgrade, downgrade до 0005
  и повторный upgrade; сохранены прежние пользователи/клиенты/контакты/этапы.
  Проверены удаление функций при downgrade и alembic check.
- Конкурентные проверки с независимыми соединениями и наблюдением блокировки
  pg_blocking_pids: вставка сделки первой → деактивация получает STAGE_IN_USE;
  деактивация первой → вставка получает deal_stage_must_be_active. Никакого
  неактивного этапа у новой сделки. Счётчик учитывает архивные записи.
- CLI seed проверен в отдельном процессе (0 новых строк), без импорта app.main.
- Frontend не менялся; его тесты/сборка и браузер не запускались.
  Backend линтер/type checker не настроены. Dev/prod БД не изменялись.
- git diff --check — exit 0; тестовый Compose crm-tests остановлен после проверок.

Исторические проверки блока CRM-093—CRM-101, 2026-11-29:

- Полный Backend pytest на отдельной PostgreSQL crm-tests: **261 passed,
  1 warning** (прежний Starlette TestClient/httpx). Добавлен 51 сценарий,
  включая три роли, CSRF, валидацию/конфликты, no-op, rollback аудита,
  сохранение seed-настроек и отказ при частичном справочнике.
- Проверены миграции с пустой схемы, downgrade/upgrade, отдельно переход
  0004 → 0005 с сохранением пользователей/клиентов, повторный upgrade и
  alembic check. Первоначальные этапы не дублируются.
- Конкурентные операции — реальные независимые PostgreSQL-соединения:
  два создания, один code, создание против перестановки, seed на пустой таблице.
  Позиции уникальны/непрерывны, конечные этапы остаются в конце; повтор code
  даёт доменный конфликт, параллельный seed создаёт пять строк ровно один раз.
- CLI python -m app.modules.deals.seed запущен дважды на тестовой базе после
  миграции: оба раза 0 новых строк; отдельный alembic check — exit 0.
- Frontend не менялся, UI этапов не добавлялся; браузер и Frontend suite в этом
  Backend-блоке не запускались. Backend линтер/type checker пока не настроены.
- git diff --check — exit 0. После проверки Compose crm-tests остановлен,
  tmpfs удалён. Dev/prod БД не изменялись.

Исторические проверки CRM-090—CRM-092, 2026-11-29:

- Frontend: **78 passed** в 7 файлах (Vitest/RTL); финальный прогон Node 22,
  lint и build — exit 0. Новые clientServices/ClientStates проверяют общую HTTP-
  границу, CSRF, URI/параметры, состояния и keyboard/ARIA/focus; остальные
  клиентские тесты сохранены; временный сбой refetch сохраняет черновик редактирования. Системные Node/npm не менялись.
- Backend: **210 passed, 1 warning** на отдельной PostgreSQL crm-tests;
  прежнее предупреждение Starlette TestClient/httpx. Миграционные проверки
  входят в suite. Backend/схема/права не изменялись, новых миграций нет.
- Реальный браузер + Vite/FastAPI + disposable crm_test: login sales,
  список/поиск, карточка, создание компании/физлица, PATCH с очисткой email,
  создание контакта, пустой список, сообщение успеха/закрытие, 404 и logout.
- Размеры: 1280×800 — список; 768×1024 — список, карточка и форма физлица;
  390×844 — контакты; 320×740 — диалог контакта, создание/редактирование
  клиента и карточка. Проверены длинные значения: document.scrollWidth равен
  ширине viewport, таблицы прокручиваются локально. Исправлены переносы шапки,
  действий и диалога; локальный viewport override после проверки сброшен.
- Клавиатура: Enter поиска без потери фокуса, ссылка на карточку, ArrowRight/Enter
  вкладок, ArrowRight прокручивает таблицу; skip-link фокусирует main; ошибка
  формы фокусирует поле с aria-invalid; диалог возвращает фокус на кнопку.
  Заголовок после сохранения находится в viewport. В финальной проверке
  консоли нет React warnings. Это проверка keyboard/DOM/AX и визуального layout,
  не сертификация WCAG или ручная проверка VoiceOver/NVDA всех браузеров.
- Vite по-прежнему предупреждает о JS chunk ~727 kB (~223 kB gzip); предупреждение не скрыто.
  Состояния ошибок/повтора проверяются дополнительно изолированными HTTP-тестами.
- git diff --check — exit 0. Тестовые серверы и Compose crm-tests остановлены,
  tmpfs удалён. Dev/prod данные не затронуты.

Исторические проверки CRM-081—CRM-086, 2026-11-28:

- Backend: **210 passed, 1 warning**, отдельная PostgreSQL crm-tests; предупреждение
  Starlette/httpx прежнее. Миграционные тесты входят в suite, новых миграций нет.
- Frontend: **53 passed** (5 файлов Vitest/RTL), lint и сборка — exit 0.
  Проверены создание обоих типов, PATCH с null, ошибки 422/401/403/404/409,
  дубликаты, сохранение черновика при ошибке, отмена, повторная отправка,
  refetch без перезаписи посторонних полей, контакты/основной/архив/пагинация.
- Реальный браузер + локальные Vite/FastAPI + disposable PostgreSQL:
  sales создаёт компанию и физлицо, редактирует клиента с очисткой email,
  создаёт и редактирует контакт, назначает другого основным; список обновляется.
  Сохранённые значения и аудит дополнительно сверены в тестовой БД.
- Vite предупреждает о JS chunk ~725 kB (~223 kB gzip); предупреждение
  не подавлялось. Полного E2E-стека и общей приёмки CRM-092 пока нет.
- git diff --check — exit 0. После проверок локальные тестовые серверы
  остановлены, Compose crm-tests и tmpfs удалены. Dev/prod данные не затронуты.

Исторические проверки CRM-076—CRM-080, 2026-11-28:

- Полный Backend pytest на отдельной PostgreSQL crm-tests: **210 passed,
  1 warning** (существующее предупреждение Starlette TestClient/httpx).
- Frontend: чистый `npm ci` по lock-файлу, **20 passed** (Vitest + RTL),
  `npm run lint` и `npm run build` — exit 0. Итоговый Vitest запущен Node 22.23.5
  через временный npm exec, поскольку системный Node 23 вне engines Vitest.
- Vite предупреждает о JS chunk ~672 kB (~209 kB gzip); предупреждение
  не подавлялось, дальнейшее разделение сборки возможно в отдельном улучшении.
- Реальный браузер + локальные Vite/FastAPI + изолированная тестовая БД:
  вход существующим временным sales-пользователем, список 25 записей,
  переход на вторую страницу, поиск, сочетание поиска/фильтра, сортировка,
  выход с возвратом к форме входа. Проверен перенос панели фильтров на узком
  экране; это smoke, не полный E2E/аудит доступности CRM-092.
- Браузерные данные созданы только в disposable crm_test. После проверки
  тестовые серверы остановлены и тестовый Compose удалён вместе с tmpfs.
  Dev/prod БД и реальные пользователи не изменялись.
- `git diff --check` — exit 0. Новых миграций нет, head остаётся 0004.

Исторические проверки 2026-11-28 на коде HEAD 274934a (до CRM-076—CRM-080):

- Полный Backend pytest с реальной изолированной PostgreSQL: **210 passed, 1 warning**.
  Предупреждение Starlette: TestClient с httpx deprecated, предлагается httpx2.
  Это не исправлено подавлением warning.
- Frontend npm run lint (Oxlint): exit 0. npm run build: exit 0, Vite 8.3.5, 17 modules.
- git diff --check: exit 0; тогда изменялись только документы.
- Миграционные тесты в pytest выполняют downgrade до base, upgrade через
  0001/0002/0003 до head, повторный upgrade и alembic check. Отдельно проверяется
  сохранение пользователя при переходе с 0003 на 0004.
- Backend API проверяется in-process через TestClient; PostgreSQL реальная.
  Scope будущих модулей проверяется на временных таблицах и тестовых маршрутах.
  Нет доказательства готовности несуществующих production-модулей.
- В предыдущем блоке подготовки (коммит a9e29b9) запускались три dev контейнера:
  Frontend HTTP, Swagger 200, pg_isready. В передаче контекста dev-стек не поднимали
  и проверку браузером не повторяли. Backup/restore, p95 и E2E не проверены.

Воспроизведение из корня, Python 3.12+ и Docker Compose v2:

    python3 -m venv backend/.venv
    backend/.venv/bin/pip install -e "backend[test]"
    docker compose -p crm-tests -f docker-compose.test.yml up -d --wait
    CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests -q
    docker compose -p crm-tests -f docker-compose.test.yml down

Frontend, из frontend: npm ci, npm test, npm run lint, npm run build.
Рекомендуется Node.js 22 LTS; установленный на хосте Node 23 вне engines Vitest,
поэтому итоговый тестовый прогон выполнен также через временный Node 22.
Системные Node/npm не обновлялись. Установка через npm 10 столкнулась с
Arborist edgesOut; зависимости разрешены временным npm 11, npm ci с lock работает.
Тесты могут удалять/откатывать схему: **не использовать рабочую БД**.
Фикстура требует имя crm_test, но одно имя не доказывает изоляцию; используйте
отдельный Compose crm-tests. Без CRM_TEST_DATABASE_URL DB-тесты skip,
такой прогон нельзя выдавать за полный успешный результат.

.env, .venv, node_modules, dist и кэши локальные/игнорируемые, не часть Git-переноса.
Наличие реального dev-admin, секреты, состояние dev/prod БД не проверялись.
Нельзя рассчитывать на локальные артефакты или копировать секреты в документацию.
После повторных проверок тестовая PostgreSQL остановлена и tmpfs удалён.
Рабочие данные dev/prod в этой задаче не изменялись.

Проверки CRM-146—CRM-160/071, 2026-11-29:

- `CRM_TEST_DATABASE_URL=... backend/.venv/bin/python -m pytest backend/tests -q`:
  **465 passed, 1 warning**, реальная отдельная PostgreSQL crm-tests.
  Предупреждение Starlette/httpx прежнее; Backend lint/type checker не настроены.
- Suite включает downgrade base/upgrade head, повтор upgrade, alembic check,
  отдельно 0007 → 0008 с сохранением клиента и обратный переход; ограничения БД,
  загрузку/скачивание/архивирование всех ролей, scope до пагинации, изменение
  владельца, MIME/содержимое/size, traversal/symlink, ошибки storage/аудита/commit.
- Три конкурентных сценария на независимых соединениях PostgreSQL:
  смена клиента/архивирование сделки перед upload и upload перед сменой клиента.
- `docker compose config -q`, `git diff --check` — exit 0. Frontend/браузер
  не запускались: задача Backend, Frontend не менялся.
- После проверки тестовый Compose остановлен, tmpfs удалён; dev/prod данные
  не затрагивались. Новые локальные файлы тестов создавались в pytest tmp_path.

Реализация CRM-146—CRM-160/071:

- Модель/миграция 0008 с типами, FK clients/deals/users, CHECK, UNIQUE и индексами;
  invoice_id первоначально UUID/UNIQUE без FK; FK добавлен позже миграцией 0010. System invoice
  PDF ещё не реализован; карточки contracts добавлены следующим блоком CRM-162—CRM-168.
  Ручной invoice upload запрещён.
- DTO не раскрывает storage_key. SQL scope применяется до total/page и ко всем
  чтениям/архивированию. Sales получает 404 для чужих/client-only документов;
  upload без сделки запрещён. Владелец сделки определяет доступ после назначения.
- Роли, доступ и ссылки перепроверяются под 43048 → 71093 → row locks.
  Смена клиента сделки с документами запрещена. Реальные независимые PostgreSQL-
  соединения проверяют гонки upload против смены клиента и archive сделки.
- FileStorage Protocol + LocalStorage: случайный плоский UUID key, root 0700,
  файл 0600, no-follow/exclusive/dir_fd, fsync. PDF парсится pypdf,
  Office — bounded ZIP/CRC/XML через defusedxml. ASGI ограничивает multipart
  с Content-Length и без него, файл проверяется отдельно по max size.
- Upload/metadata/audit — один commit БД, новый файл компенсируется при ошибке.
  При падении процесса/неоднозначном commit нужна сверка volume/БД; автоматической
  очистки нет. Это ограничение двух независимых хранилищ, не общая ACID-транзакция.
- CRM-148 выполнена выбором защищённого серверного volume; production deployment
  и backup/restore не выполнялись. S3 adapter отсутствует, s3 конфигурация — 503.
  Compose передаёт file settings и монтирует private_storage только Backend.
- Подробные API, пределы, retention и схема backup — API.md/ARCHITECTURE.md.

Реализация и проверки CRM-161—CRM-168/174/176:

- Contract/миграция 0009: FK Document/Client/Deal/User, UNIQUE document_id,
  nullable номер/даты, CHECK номера/периода, timestamps/archive и индексы.
  Тип contract и контекст проверяются сервисом под существующими блокировками;
  SQL trigger не добавлен. Номер/даты редактируются, файл/client/deal закреплены
  при создании. DTO/API и ограничения — API.md/DATABASE.md.
- GET/POST /contracts, GET/PATCH /contracts/{id}, клиентский/сделочный списки;
  SQL scope через исходный Document → Deal до count/page. Изменение owner сделки
  меняет доступ к карточке/файлу. Client-only доступен admin/manager.
- Архивный контекст читается, но не редактируется. Архивирование Document не
  меняет contract.archived_at; отдельного Contract archive endpoint нет.
  Карточка и аудит фиксируются вместе; сбой не удаляет исходный документ/файл.
- Поиск документов: буквальная подстрока title, тип, client/deal, включительные
  UTC-даты created_at. Инъекция фильтров не расширяет scope.
- Полный `CRM_TEST_DATABASE_URL=... backend/.venv/bin/python -m pytest backend/tests -q`:
  **521 passed, 1 warning**. Старая Starlette/httpx deprecation не подавлена.
  Backend lint/type checker не настроены, Frontend/браузер не запускались.
- В suite проверены пустая схема/полный upgrade, 0008 → 0009 с сохранением
  Document и обратный переход, повторный upgrade/Alembic check, FK/UNIQUE/CHECK,
  все роли/CSRF/foreign scope, nullable/даты/no-op, rollback аудита и гонки:
  два создания карточки одного файла и archive файла перед созданием карточки.
- `docker compose config -q`, `git diff --check` — exit 0. По завершении тестовый
  Compose остановлен, tmpfs удалён; рабочие dev/prod БД не изменялись.
- CRM-176 покрывает существующие файлы/карточки; N:M и invoice PDF ещё не
  реализованы в том блоке; N:M и их тесты добавлены текущим блоком. PDF ждёт CRM-175.

Основа счетов и разблокировка связей, 2026-11-29:

- Выполнены CRM-192—CRM-195, CRM-197—CRM-206, CRM-211/072 и CRM-169—CRM-173/228.
  Модели Invoice/InvoiceItem/InvoiceSequence; миграция 0010 создаёт таблицы и FK
  documents.invoice_id → invoices.id. 0011 создаёт ContractInvoiceLink с UNIQUE,
  FK без каскадных удалений и индексами. Нумерация (CRM-196) ещё не реализована.
- Доступны создание/чтение/PATCH черновиков, from-deal, общие/клиентские/сделочные
  списки. Decimal, ROUND_HALF_UP на строке, сумма округлённых строк, local precision
  40, строгий NUMERIC диапазон. Items заменяются только в draft; no-op сохраняет
  UUID/аудит. Старый снимок позиций остаётся в audit. Налогов/FX/сумм разных валют нет.
- Валюта ручного счёта из company_settings, счёта со сделкой — из сделки;
  явная RUB/EUR/USD разрешена по scope. Изменение источника не меняет счёт.
- Scope Invoice — JOIN Deal.owner_user_id, client-only только admin/manager.
  Связь договора/счёта требует доступа к обеим сторонам и совпадения клиента.
  Дочерний scope применяется до count/page независимо от доступа к родителю.
  Link add/remove идемпотентны, удаляют только связь. Нельзя сменить клиента
  связанного счёта или клиента сделки со счетами. Строгий non-draft PATCH guard
  проверен для issued/paid/cancelled, подготовленных только тестовым SQL.
- API не создаёт issued/paid/cancelled; поля модели не означают готовый workflow.
  InvoiceSequence пока хранит данные, но не выдаёт номер. Снимки, issue, оплата,
  отмена с причиной, просрочка и PDF — открытые задачи, CRM-175 также [ ].
- Полный `CRM_TEST_DATABASE_URL=... backend/.venv/bin/python -m pytest backend/tests -q`:
  **595 passed, 1 warning** на реальной отдельной PostgreSQL. Предупреждение
  Starlette/httpx прежнее; Backend lint/type checker не настроены. Frontend не запускался.
- Проверены пустая схема, 0009 → 0010 → 0011 и обратные переходы с сохранением
  договоров, повтор upgrade и Alembic check, FK/UNIQUE/CHECK, Decimal/overflow/
  rounding, все роли/CSRF/оба scope до count/page, сохранение файлов при unlink,
  rollback invoices/items/links/audit. Независимые PostgreSQL соединения проверяют
  add-link vs client change в обоих порядках и повторное создание одной связи.
- `docker compose config -q`, `git diff --check` — exit 0. По завершении тестовый
  Compose остановлен, tmpfs удалён; dev/prod данные не изменялись.

Frontend документов CRM-177—CRM-191/088, 2026-11-29:

- Новый modules/documents: DocumentsPage, UploadPage, DocumentDetailPage,
  ContractDetailPage/ContractMetadataForm, ContractInvoices, ContextDocuments,
  DocumentTable и shared. Services/documents.js использует общий request,
  теперь поддерживающий FormData и blob. Routes/App, SessionGate nav, Lookup,
  ClientDetailPage и DealDetailPage подключены к реальным endpoints.
- Загрузка договора сохраняет Document до карточки, при ошибке повторяет только
  карточку. CONTRACT_EXISTS восстанавливает переход к уже созданной записи.
  Приватные object URL отзываются, download отменяется при unmount, результат
  после смены сессии не скачивается. Файлы не имеют публичного URL.
- RHF/Zod: номера/даты/client/deal/file и выбор счёта. PATCH реквизитов включает
  только изменения/null; после своего сохранения меняет baseline. Временный refetch
  сбой сохраняет черновик с ошибкой, 401/403/404 скрывают доступ. Финансы выводятся
  строками, без Number/FX/Frontend-расчётов. Состояния loading/empty/error/retry/success.
- Связанные счета с пагинацией, read-only диалогом позиций, выбором счёта клиента,
  подтверждением unlink. Архивный контекст читается, link/редактирование скрыты,
  unlink остаётся доступен по Backend-проверке. Фокус после успеха — заголовок.
- Клиент tab=documents/documents_page; сделка — contract/commercial_offer выборки
  с contracts_page/offers_page. Обратные ссылки и выбранный контекст загрузки сохранены.
- Backend change: GET /contracts дополнен document_id, проверяет доступ к файлу,
  SQL filter/scope до count/page. Схема/роли/миграции/бизнес-ТЗ не менялись.
- Frontend: **139 passed** в 12 файлах Vitest/RTL, финальный прогон Node 22;
  lint/build exit 0. Осталось обычное предупреждение Vite ~796 kB/~239 kB gzip.
- Backend: **596 passed, 1 warning** на отдельной PostgreSQL crm-tests; прежняя
  Starlette/httpx deprecation. В suite включены миграции и concurrency предыдущих
  модулей, новый позитивный/негативный document_id scope. Backend lint/type checker
  не настроены. Команды — README/приведённый выше воспроизводимый test workflow.
- Браузер с настоящими Vite/FastAPI/disposable crm_test: manager загрузил PDF
  предложения и договора через chooser, создал карточку, скачал файл; download
  побайтно совпал с исходником. Клиентская вкладка/разделы сделки показывают записи.
  Link/view/unlink проверены; БД подтвердила 1 created/1 removed аудит, Invoice,
  Contract и файлы сохранены. Admin создал client-only предложение; sales не видит
  его в списке и получает 404 по прямой ссылке. В консоли финальной проверки нет
  React errors/warnings. Это browser smoke, не полный E2E или сертификация WCAG.
- Проверены viewport 320/390/768 px: таблицы прокручиваются локально, scrollWidth
  страницы равен innerWidth. Временный viewport override сброшен, тестовая вкладка
  закрыта. Тестовые серверы/Compose остановлены, tmpfs и файлы smoke удалены,
  включая созданный тестом download. Dev/prod данные не затрагивались.
- `git diff --check` — exit 0. CRM-145, CRM-175 и полный Frontend счетов вне блока.

## 7. Оставшиеся вопросы и технический долг

Подтверждённые ограничения:

- API.md и DATABASE.md содержат целевые модули наряду с реализованными; наличие
  строки в таблице документа не означает готовый endpoint или SQL-таблицу.
- Frontend интегрирован с клиентами, контактами, auth, сделками, документами и договорами;
  полный UI счетов реализован в CRM-207—CRM-249/089.
  Vitest/RTL настроены, Playwright E2E-стека нет. Русский lang и динамические title установлены,
  шаблонный favicon отключён. Таблица имеет горизонтальную прокрутку на узком экране.
- Rate limiter локален одному процессу; для multi-worker нужен общий предел.
  APP_SECRET_KEY/cookies не заменяют production HTTPS/proxy.
- Dockerfiles и Compose — dev: reload, bind mounts; Backend image без mount
  не содержит migrations/alembic.ini. Production/backup/monitoring — задачи этапа 10.
- Зависимости Python заданы диапазонами без lock-файла; воспроизводимость разрешения
  версий ограничена. Frontend package-lock.json отслеживается.
- Settings приложения содержит будущие storage поля; company timezone реализована, валюта сделки уже читается
  из минимальной company_settings, DEFAULT_CURRENCY env не применяется к ней.
  Не все .env.example поля передаются
  Backend через Compose; перед использованием сверить явный environment mapping.
  При изменении пароля PostgreSQL синхронизировать DATABASE_URL; уже существующий
  volume не меняет пароль от одной правки POSTGRES_PASSWORD.
- Миграции не выполняются start.sh автоматически; seed этапов входит в upgrade 0005. Начальный admin — только CLI;
  известные seed-пароли не добавлять. Полное локальное воспроизведение — README.
- Логи запросов очищены от query/body/cookies; необработанные ошибки логируют тип,
  не полный stack trace. Полноценная диагностика и мониторинг ещё впереди.
- Предупреждение дубликатов эвристическое, не уникальное ограничение. Одновременные
  записи могут не увидеть друг друга; allow_duplicates=true сознательно разрешает копии.
- CSV безопасно экранирует формулоподобные значения апострофом; он остаётся при
  повторном импорте. Для сохранения текста использовать XLSX. Лимиты и отличия
  импорта от backup описаны в API.md; preview-отчёт может быть HTTP 200 без записи.
- Нет автоматической очистки истёкших сессий и истории аудита. Файлы документов
  сохраняются бессрочно по решению владельца; фоновой очистки нет.

Существенные вопросы до соответствующего бизнес-модуля:

- Company settings и IANA timezone реализованы; начальные реквизиты заполняет admin.
  RUB/EUR/USD готовы; расширение набора требует
  новой миграции CHECK. Выбор валюты в API сделок и черновиков счетов готов.
- CRM-112—CRM-125 реализуют серверные проверки и workflow сделок. В будущих
  связанных списках/файлах/счетах сохранить SQL scope до count/page и атомарность
  аудита. Для мутаций сделок соблюдать порядок 43048 → 71093 → row locks.
  Документы и черновики счетов сделки реализованы; комментарии ещё впереди. Frontend сделок готов
  в пределах CRM-126—CRM-144; общая приёмка CRM-145 впереди.
- Системные конечные этапы должны быть единственными и среди неактивных;
  реализованы DealStage/миграция 0005 и unique partial indexes без is_active.
- Юрисдикция и юридическая значимость PDF не проверены; налоги по-прежнему вне MVP.

Это список нерешённых работ, не разрешение реализовать их в текущем задании.

## 8. Требования для дальнейшей работы

Соблюдать AGENTS.md, SPECIFICATION и зависимости backlog. Особенно:

- Три роли, внутренний однокомпанейный модульный монолит; никаких задач/календаря
  или новых интеграций. Frontend — JavaScript, выбранный стек не менять на TypeScript.
- Проверки на Backend для каждого защищённого запроса. Для будущих связанных
  записей scope владельца сделки применять до count/page, файлы отдавать защищённо.
  Новые изменяющие endpoints подключают CSRF; не хранить токены в localStorage.
- Финансы — только Decimal/NUMERIC, валюта отдельно, без FX и сумм разных валют.
  Использовать согласованное округление; не вводить налоговые поля.
- Изменение и аудит — одна транзакция; секреты/токены/пароли не писать в audit/log/Git.
  Архивировать вместо физического удаления важных сущностей.
- Перед отметкой [x] реализовать, проверить и обновить соответствующие документы.
  Сохранять пользовательские изменения и коммитить логически законченный блок.
  Ссылки на тесты в этом файле не заменяют запуск проверок нового изменения.

При следующей передаче обновлять этот срез, а не создавать параллельные
STATUS/HANDOFF-v2 файлы. Не копировать сюда целиком контракты из API.md.
