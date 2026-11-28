# Архитектура CRM

**Версия:** 1.0  
**Стиль:** модульный монолит  
**Основной принцип:** один Backend, одна PostgreSQL, отдельные функциональные модули и единый REST API.

## 1. Архитектурное решение

Для внутренней CRM на 5–20 пользователей используется модульный монолит. Микросервисы, брокер сообщений и сложная распределённая инфраструктура на старте не нужны.

Компоненты:

- React SPA — пользовательский интерфейс;
- FastAPI — REST API и бизнес-логика;
- PostgreSQL — транзакционные данные;
- SQLAlchemy 2 — ORM;
- Alembic — миграции;
- файловое хранилище — исходные файлы и PDF;
- Nginx — reverse proxy и раздача production-сборки;
- Docker Compose — запуск окружения.

Redis и Celery не обязательны для MVP. Добавлять их только при возникновении реальной потребности в фоновых задачах.

## 2. Общая схема

```text
Пользователь / браузер
        |
        v
React + Vite (SPA)
        |
        | HTTPS / REST JSON / multipart upload
        v
Nginx (production reverse proxy)
        |
        v
FastAPI /api/v1
        |
        +--> Auth & Permissions
        +--> Users & Settings
        +--> Clients & Contacts
        +--> Deals & Deal Stages
        +--> Documents & Contracts
        +--> Invoices
        +--> Dashboard & Audit
        |
        +--> Service layer
        |       |
        |       v
        |   Repository / SQLAlchemy
        |       |
        |       v
        |   PostgreSQL
        |
        +--> File Storage Adapter
                |
                v
          Local volume (dev) / private S3 (production)
```

## 3. Структура репозитория

```text
crm/
├── AGENTS.md
├── README.md
├── CHANGELOG.md
├── .gitignore
├── .env.example
├── docker-compose.yml
├── docs/
│   ├── SPECIFICATION.md
│   ├── ARCHITECTURE.md
│   ├── DATABASE.md
│   ├── API.md
│   └── DEVELOPMENT_PLAN.md
├── backend/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   │   ├── config.py
│   │   │   ├── database.py
│   │   │   ├── security.py
│   │   │   ├── permissions.py
│   │   │   ├── logging.py
│   │   │   └── exceptions.py
│   │   ├── api/v1/
│   │   │   ├── router.py
│   │   │   └── endpoints/
│   │   ├── modules/
│   │   │   ├── auth/
│   │   │   ├── users/
│   │   │   ├── settings/
│   │   │   ├── clients/
│   │   │   ├── deals/
│   │   │   ├── documents/
│   │   │   ├── contracts/
│   │   │   ├── invoices/
│   │   │   ├── dashboard/
│   │   │   └── audit/
│   │   └── shared/
│   ├── migrations/
│   ├── tests/
│   ├── alembic.ini
│   ├── pyproject.toml
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── app/
│   │   ├── assets/
│   │   ├── components/
│   │   ├── layouts/
│   │   ├── modules/
│   │   │   ├── auth/
│   │   │   ├── dashboard/
│   │   │   ├── clients/
│   │   │   ├── deals/
│   │   │   ├── documents/
│   │   │   ├── contracts/
│   │   │   ├── invoices/
│   │   │   ├── users/
│   │   │   └── settings/
│   │   ├── services/
│   │   ├── hooks/
│   │   ├── utils/
│   │   └── styles/
│   ├── package.json
│   ├── vite.config.js
│   └── Dockerfile
├── nginx/
│   └── nginx.conf
└── scripts/
```

Названия каталогов можно адаптировать, но функциональные границы и разделение ответственности сохранять.

## 4. Backend: слои

Базовая реализация: синхронный SQLAlchemy 2 + psycopg 3.
Конфигурация читается через Pydantic Settings из environment и локального .env.
Environment имеет приоритет; секрет и URL БД обязательны.
Фабрика get_db выдаёт отдельную Session на запрос, закрывает её и откатывает
незавершённую транзакцию. Commit выполняет service; repository не делает commit.
PostgreSQL-соединения работают в UTC, используется pool_pre_ping.
Alembic запускается из backend: alembic upgrade head.
Первая ревизия 0001 фиксирует пустую основу до появления бизнес-моделей.

### API layer

FastAPI routers принимают HTTP-запросы, проверяют параметры и вызывают сервисы. Здесь не должно быть сложной бизнес-логики или повторяющихся SQL-запросов.

### Service layer

Сервисы реализуют сценарии: создание клиента, перевод сделки на этап, выставление счёта, связь договора со счётом. Здесь проверяются бизнес-правила и организуются транзакции.

### Repository / data access

Репозитории инкапсулируют запросы SQLAlchemy. Для простых приложений допустимо не создавать искусственный repository для каждой модели, но SQL и правила выборки не должны размазываться по роутерам.

### Models и schemas

Модели Client и Contact, фиксированные ClientType/ClientStatus находятся
в modules/clients/models.py; DTO создания, частичного обновления и ответа —
в modules/clients/schemas.py. Contact входит в модуль клиентов.
Их таблицы и индексы создаёт миграция 0004. Создание ORM metadata не заменяет
миграции; модели явно импортированы в migrations/env.py для autogenerate/check.

Базовые операции клиентов реализованы в modules/clients/router.py → service.py →
repository.py. Общий каталог не использует ownership_filter: все активные роли
читают/создают/редактируют карточки, архивируют только admin/manager.
Создание/изменение/архивирование и аудит фиксируются одним commit в service.
Для PATCH/archive запись блокируется SELECT FOR UPDATE; повторный archive
и PATCH без изменений не создают лишних событий. Архивные карточки доступны
для чтения и включены в общий список, но не редактируются.

- SQLAlchemy models — структура таблиц и связи;
- Pydantic schemas — входные и выходные DTO;
- service — бизнес-правила;
- router — HTTP-контракт.

## 5. Frontend: структура

- React Router — маршрутизация;
- TanStack Query — серверное состояние, кэш и мутации;
- React Hook Form + Zod — формы и валидация;
- Material UI — базовые компоненты интерфейса;
- Axios или fetch wrapper — единая настройка HTTP, cookies и ошибок.

Функциональные модули не должны напрямую обращаться к базе данных или содержать серверные правила. Любые изменения данных отправляются через API.

## 6. Аутентификация и безопасность

Выбраны серверные сессии в cookie crm_session: HttpOnly, SameSite=Lax, Path=/,
без Domain; Secure задаётся COOKIE_SECURE и обязателен в production.
Токен — token_urlsafe(32), в PostgreSQL только SHA-256.
SESSION_TTL_MINUTES задаёт срок с момента входа/явного refresh (по умолчанию 480).
Refresh меняет токен и отзывает предыдущую сессию атомарно; активности без refresh
недостаточно для продления. Проверяется is_active пользователя.
Пароли хешируются argon2-cffi (Argon2id), при входе устаревший хеш обновляется.

CSRF: /auth/csrf возвращает HMAC-SHA256 от cookie-привязки и APP_SECRET_KEY.
До входа используется случайная HttpOnly cookie crm_csrf_binding (10 минут),
после входа — токен сессии. Изменяющие auth-запросы требуют X-CSRF-Token;
если Origin передан, он должен совпадать с FRONTEND_ORIGIN.
После смены токена нужен новый CSRF-токен. Будущие защищённые изменяющие
маршруты должны подключать verify_csrf.
CORS разрешает credentials только для FRONTEND_ORIGIN.

Вход ограничен 10 запросами в минуту с IP; лимитер в памяти одного процесса,
ограничен 10000 ключами. Для многопроцессного production нужен общий лимитер
на reverse proxy; X-Forwarded-For приложением не используется.

Backend должен:

- проверять активность пользователя;
- получать пользователя из проверенной сессии;
- проверять роль;
- проверять доступ к конкретной сделке/документу/счёту;
- ограничивать частоту попыток входа;
- хешировать пароли Argon2id;
- не раскрывать внутренние пути файлов и stack trace в production.

Общие политики CRM-049—CRM-050 находятся в core/permissions.py.
check_roles проверяет активного пользователя с UUID и допустимую роль;
require_roles в auth/dependencies.py подключает ту же проверку через current_user.
admin_user — специализация require_roles(admin); users service повторяет
проверку после получения транзакционной блокировки.

require_record_access получает owner_user_id, разрешённый сервером из записи
сделки: admin/manager видят все, sales только свои. Для документа/договора/счёта
владелец разрешается через связанную сделку; created_by и client_id не дают доступ.
Записи без сделки недоступны sales. Несуществующая запись проверяется сервисом
отдельно; чужая запись для sales возвращает тот же 404.
Для списков repository применяет ownership_filter(user, owner_column) в SQL
до count/сортировки/пагинации; для связанных записей через JOIN со сделкой.
Эти политики не заменяют ограничения действий по ролям (например, выставление
счёта разрешено только admin/manager) и не ограничивают общий каталог клиентов.
Нельзя передавать в проверку владельца из тела запроса вместо сохранённой записи.

Модели и API сделок/документов ещё не реализованы. Политики проверены через
тестовые HTTP-маршруты с реальными cookie-сессиями и временными таблицами
PostgreSQL в независимой metadata; production-маршруты для тестов не создаются.
При реализации бизнес-модулей нужно подключать политики к каждому чтению,
изменению, скачиванию и списку.

## 7. Транзакции и финансовая целостность

Управление пользователями идёт через users router → service → repository;
доступ проверяется admin_user, текущий пользователь — current_user.
Для смены роли/блокировки обязательна запись аудита в той же транзакции.
Изменения пользователей и сессий сериализуются advisory transaction lock 43048
для согласованного отзыва сессий и проверки последнего активного администратора.
Смена пароля требует текущий пароль и отзывает все сессии.
CLI python -m app.cli создаёт первого admin через скрытый двойной ввод пароля;
повторный запуск при наличии admin завершается без изменения записи.
Минимальная длина новых паролей — 12 символов, максимальная — 1024.

Выставление счёта — транзакционный use case. Номер счёта выделяется с блокировкой строки последовательности (`SELECT ... FOR UPDATE` или эквивалент), фиксируются реквизиты и суммы, создаётся неизменяемая версия PDF и запись документа. Ошибка любого обязательного шага не должна оставлять счёт частично выставленным.

Для денежных вычислений использовать Python `Decimal` и PostgreSQL `NUMERIC`. Округление должно быть единообразно определено и покрыто тестами. Не использовать двоичную плавающую точку.

## 8. Файловое хранилище

Создать интерфейс/адаптер хранения файлов. В разработке допускается private local volume. В production предпочтительно private S3-compatible storage или защищённый серверный volume с регулярным backup.

Сохранять:

- случайный storage key, не исходное имя как путь;
- исходное имя файла отдельно;
- MIME type;
- размер;
- автора и дату загрузки.

Скачивание идёт через API после проверки доступа. Проверять расширение, MIME и сигнатуру/содержимое файла. Ограничить размер и имена; запретить path traversal.

## 9. Время, валюта и локализация

- PostgreSQL хранит timestamps в `TIMESTAMPTZ`.
- Backend хранит/передаёт даты-время в UTC/ISO 8601.
- Интерфейс показывает даты во временной зоне из настроек компании.
- Валюта хранится ISO 4217, три символа.
- Значение по умолчанию — RUB.
- Для каждой суммы показывать её валюту.
- Dashboard группирует суммы по валюте; FX-конвертация отсутствует.

## 10. Конфигурация и окружения

Разделить `development`, `test`, `production`. Все секреты передавать через environment variables/secret manager. `.env` не коммитить. `.env.example` содержит только безопасные имена и примерные несекретные значения.

Минимальные переменные:

- `APP_ENV`
- `APP_SECRET_KEY`
- `DATABASE_URL`
- `FRONTEND_ORIGIN`
- `COOKIE_SECURE`
- `SESSION_TTL_MINUTES`
- `COMPANY_TIMEZONE`
- `DEFAULT_CURRENCY=RUB`
- `FILE_STORAGE_BACKEND`
- `LOCAL_STORAGE_PATH`
- `MAX_UPLOAD_SIZE_BYTES`
- параметры S3 при выборе S3-хранилища.

## 11. Тестирование и качество

Роутер app/api/v1/router.py подключается с /api/v1. Обработчики в core/handlers.py
приводят ошибки к общей схеме; API не раскрывает входные значения и внутренние исключения.
Логгер crm пишет JSON в stdout: UTC timestamp, level, event, method, route template,
status, duration_ms. Не пишет URL query, body, cookies, authorization или текст
необработанного исключения; для ошибки сохраняется exception_type.
Стандартный access-log Uvicorn отключён в Docker, чтобы не дублировать сырые URL.

Тестовый Compose docker-compose.test.yml запускается отдельно с project crm-tests:
PostgreSQL crm_test доступна на localhost:5434, данные в tmpfs.
Фикстура db_engine применяет миграции; db_session использует внешнюю транзакцию
и savepoint, внешний rollback после теста очищает также изменения после Session.commit.
db_client подменяет get_db этой сессией. Интеграционные тесты без
CRM_TEST_DATABASE_URL пропускаются; имя БД обязательно crm_test.

Backend: pytest, тестовая PostgreSQL, тесты сервисов/API/permissions. Frontend: Vitest и React Testing Library. Сквозные критические сценарии можно покрывать Playwright.

Минимум для каждого модуля: позитивный сценарий, валидация, отказ в доступе, отсутствие/неверная сущность, архивное/финальное состояние.

## 12. Развёртывание

Development: Docker Compose с frontend dev server, FastAPI и PostgreSQL. Production: Nginx, собранный React, FastAPI, PostgreSQL и приватное файловое хранилище. База и файлы должны иметь независимые резервные копии. Регулярно проверять восстановление.

## 13. Принципы будущего расширения

Новые модули (задачи, календарь, телефония, email, склад) добавлять отдельными пакетами/модулями, не превращая приложение в набор микросервисов без доказанной необходимости. Не реализовывать их в MVP.
