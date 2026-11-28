# CRM — внутренняя CRM отдела продаж

Репозиторий содержит Backend CRM, React Frontend с клиентами и контактами и документацию проекта.
Для продолжения в новом чате начните с [docs/HANDOFF.md](docs/HANDOFF.md),
затем прочитайте обязательные документы из AGENTS.md.

## Файлы

- `AGENTS.md` — постоянные инструкции для Codex.
- `docs/SPECIFICATION.md` — утверждённые требования к продукту.
- `docs/ARCHITECTURE.md` — техническая архитектура.
- `docs/DATABASE.md` — логическая модель PostgreSQL.
- `docs/API.md` — контракты REST API.
- `docs/DEVELOPMENT_PLAN.md` — последовательный Backlog CRM-001—CRM-324.
- `docs/HANDOFF.md` — состояние реализации, проверки и контекст для нового агента.

## Как использовать

1. Клонируйте репозиторий CRM.
2. Откройте именно корневую папку проекта в Codex/редакторе.
3. Убедитесь, что `AGENTS.md` находится в корне, а остальные документы — в `docs/`.
4. Попросите Codex прочитать обязательные документы и HANDOFF.md, сверить код и найти следующую доступную задачу.
5. Выполняйте Backlog последовательно. Отмечайте задачи `[x]` только после реализации и тестирования.

## Стартовый запрос

```text
Прочитай AGENTS.md, обязательные документы и docs/HANDOFF.md.
Сверь git status, код и DEVELOPMENT_PLAN.md; не повторяй завершённые задачи.
Следующая доступная задача на момент передачи контекста — CRM-090.
Подготовь краткий план её реализации. Следующие ID выполняй только по запросу.
```

## Важные договорённости

- Роли: admin, manager, sales.
- Клиенты: компания или физическое лицо.
- В карточке клиента нет веб-сайта, страны и ответственного менеджера.
- Ответственный назначается на сделку.
- Начальные этапы сделок: Новая сделка, Переговоры, Коммерческое предложение, Успешно закрыта, Проиграна.
- Администратор управляет промежуточными этапами.
- Валюта по умолчанию RUB; сделка и счёт имеют собственную валюту.
- Документы: договоры, счета (PDF из CRM), коммерческие предложения.
- Один договор может быть связан с несколькими счетами и наоборот.
- Задачи и календарь не входят в MVP.

## Начальная подготовка проекта

Репозиторий подготовлен для поэтапной разработки CRM. Текущая структура включает
каталоги `backend/`, `frontend/`, `nginx/` и `scripts/`.
Backend пользователей/клиентов/контактов и development Compose работают;
Frontend содержит список клиентов, формы, карточки и контакты. Nginx и production ещё не настроены.

Перед началом любой задачи необходимо ознакомиться с:

- `AGENTS.md`;
- `docs/SPECIFICATION.md`;
- `docs/ARCHITECTURE.md`;
- `docs/DATABASE.md`;
- `docs/API.md`;
- `docs/DEVELOPMENT_PLAN.md`;
- `docs/HANDOFF.md`.

## Локальная установка и запуск

### Требования

- Docker Desktop с Docker Compose v2;
- свободные порты `5173`, `8000` и `5433`.

### Первый запуск

1. Создайте локальную конфигурацию: `cp .env.example .env`.
2. В `.env` замените как минимум `APP_SECRET_KEY` и `POSTGRES_PASSWORD` на
   уникальные значения и синхронно обновите логин/пароль в DATABASE_URL
   (спецсимволы пароля должны быть URL-encoded). Для Compose хост — postgres:5432.
   Этот файл не попадает в Git. Изменение POSTGRES_PASSWORD не меняет пароль
   уже инициализированного PostgreSQL volume автоматически.
3. Запустите окружение: `./scripts/start.sh`.
4. Откройте Frontend: <http://localhost:5173>.
5. Проверьте Swagger FastAPI: <http://localhost:8000/docs>.

PostgreSQL доступен на `localhost:5433`; его данные сохраняются в именованном
Docker volume `postgres_data`. Миграции не запускаются автоматически:
`docker compose exec backend alembic upgrade head`.
Текущая head — 0004: users, user_sessions, audit_logs, clients, contacts.

### Остановка

Выполните `./scripts/stop.sh`. Контейнеры удаляются, данные PostgreSQL сохраняются.

### Backend: миграции и проверки

Из каталога backend: установите зависимости `pip install -e ".[test]"`.
Для запуска вне Docker задайте DATABASE_URL с адресом localhost:5433;
в Docker имя сервера — postgres:5432. Пароль должен совпадать с POSTGRES_PASSWORD.
Применение миграций: `alembic upgrade head`. Новая ревизия:
`alembic revision --autogenerate -m "description"`; сгенерированные операции
нужно проверять вручную. При добавлении моделей импортируйте их в migrations/env.py.

Тесты: `python -m pytest tests` из backend. Для полного прогона из корня:

```sh
docker compose -p crm-tests -f docker-compose.test.yml up -d --wait
CRM_TEST_DATABASE_URL=postgresql+psycopg://crm_test:test-only-password@localhost:5434/crm_test backend/.venv/bin/python -m pytest backend/tests
docker compose -p crm-tests -f docker-compose.test.yml down
```

Тестовая БД использует tmpfs; остановка удаляет тестовые данные. Без
CRM_TEST_DATABASE_URL интеграционные тесты пропускаются. Фикстуры применяют
миграции и откатывают данные каждого теста. Рабочую БД для тестов не используйте.
Проверка доступности запущенного Backend: `curl -f http://localhost:8000/api/v1/health`.

### Первый администратор

После сборки Backend и применения миграций:

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend python -m app.cli --email admin@example.com --full-name "Администратор"
```

CLI дважды запросит пароль без отображения (12–1024 символа).
Не передавайте пароль в аргументах командной строки. Повторное создание первого
admin запрещено; команда не меняет существующий пароль.
Других пользователей создаёт admin через API /api/v1/users.

### Импорт и экспорт клиентов

Минимальный CSV (UTF-8):

```csv
client_type,display_name,email
company,ООО Пример,info@example.com
individual,Иван Петров,ivan@example.com
```

Импорт доступен admin/manager. С действующей сессией и CSRF-токеном:

```sh
curl -b /tmp/crm-cookies.txt -H "X-CSRF-Token: <token>" -F "file=@clients.csv;type=text/csv" "http://localhost:8000/api/v1/clients/import?dry_run=true"
```

Проверьте errors/warnings, затем повторите запрос с dry_run=false.
При осознанном создании дубликатов добавьте allow_duplicates=true.
HTTP 200 не означает запись: проверьте imported_count/can_import.
Все роли могут скачать /api/v1/clients/export?format=csv или format=xlsx;
поддерживаются те же фильтры, что в списке. Формат и лимиты — в docs/API.md.

### Frontend: список клиентов и проверки

После применения миграций и создания пользователя откройте
[список клиентов](http://localhost:5173/clients). Без сессии показывается форма
входа. Входите существующей учётной записью; аккаунтов с известными паролями нет.
Поиск применяется кнопкой «Найти» или Enter. Фильтры, сортировка и пагинация
сохраняются в URL; сортировка/поиск выполняются Backend. Доступны создание компаний/физических лиц, редактирование, карточка клиента
и контактные лица с формами. Следующая задача — CRM-090.

Для локального Frontend из `frontend`: `npm ci`, `npm test`, `npm run lint`,
`npm run build`, `npm run dev`. Рекомендуется Node.js 22 LTS (как в Dockerfile).
`VITE_API_BASE_URL` — полный префикс API, по умолчанию
`http://localhost:8000/api/v1`. Backend FRONTEND_ORIGIN должен точно совпадать
с origin Frontend; используйте одинаковое имя хоста (например localhost) для
cookie-сессии. После изменения зависимостей пересоберите frontend-контейнер
и его node_modules volume: `docker compose up -d --build --renew-anon-volumes frontend`.
Frontend-тесты изолированы и подменяют HTTP; они не заменяют Backend pytest.


Формы создания доступны из списка клиентов; нажатие на название открывает
карточку с вкладками общей информации и контактов. Есть переход к редактированию,
создание/редактирование контакта и выбор основного контакта. Архивные записи
доступны для чтения; архивирование и перенос контактов через UI пока не добавлены.
Связанные вкладки сделок/документов/счетов отложены к этапам 5–7 по решению
владельца, поскольку их Backend отсутствует. Сервер и миграции этого блока
не изменялись.
