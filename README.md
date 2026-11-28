# CRM — комплект документации для Codex

Этот пакет содержит исходную документацию проекта внутренней CRM отдела продаж.

## Файлы

- `AGENTS.md` — постоянные инструкции для Codex.
- `docs/SPECIFICATION.md` — утверждённые требования к продукту.
- `docs/ARCHITECTURE.md` — техническая архитектура.
- `docs/DATABASE.md` — логическая модель PostgreSQL.
- `docs/API.md` — контракты REST API.
- `docs/DEVELOPMENT_PLAN.md` — последовательный Backlog CRM-001—CRM-324.

## Как использовать

1. Распакуйте пакет в корневую папку репозитория CRM.
2. Откройте именно корневую папку проекта в Codex/редакторе.
3. Убедитесь, что `AGENTS.md` находится в корне, а остальные документы — в `docs/`.
4. Попросите Codex прочитать всю документацию, проверить её согласованность и только потом начинать CRM-001.
5. Выполняйте Backlog последовательно. Отмечайте задачи `[x]` только после реализации и тестирования.

## Стартовый запрос

```text
Прочитай AGENTS.md и все документы в docs/. Проверь согласованность требований,
архитектуры, схемы БД, API и Backlog. Не начинай реализацию, пока не перечислишь
найденные противоречия и предложенные исправления. После проверки начни только
CRM-001 из docs/DEVELOPMENT_PLAN.md. Не переходи к следующей задаче автоматически.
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
каталоги `backend/`, `frontend/`, `nginx/` и `scripts/`; реализация приложений,
Docker Compose и конфигурация Nginx будут добавляться согласно Backlog.

Перед началом любой задачи необходимо ознакомиться с:

- `AGENTS.md`;
- `docs/SPECIFICATION.md`;
- `docs/ARCHITECTURE.md`;
- `docs/DATABASE.md`;
- `docs/API.md`;
- `docs/DEVELOPMENT_PLAN.md`.

## Локальная установка и запуск

### Требования

- Docker Desktop с Docker Compose v2;
- свободные порты `5173`, `8000` и `5433`.

### Первый запуск

1. Создайте локальную конфигурацию: `cp .env.example .env`.
2. В `.env` замените как минимум `APP_SECRET_KEY` и `POSTGRES_PASSWORD` на
   уникальные значения. Этот файл не попадает в Git.
3. Запустите окружение: `./scripts/start.sh`.
4. Откройте Frontend: <http://localhost:5173>.
5. Проверьте Swagger FastAPI: <http://localhost:8000/docs>.

PostgreSQL доступен на `localhost:5433`; его данные сохраняются в именованном
Docker volume `postgres_data`. На текущем этапе в базе ещё нет прикладной схемы
бизнес-модулей; Alembic содержит базовую ревизию 0001.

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
