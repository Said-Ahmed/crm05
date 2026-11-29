# REST API CRM

**Версия API:** `/api/v1/`  
**Формат:** JSON, кроме загрузки/скачивания файлов  
**Документация:** OpenAPI/Swagger генерируется FastAPI

Статус реализации на 2026-11-29: подключены health, auth, users, clients, contacts, deal-stages, currencies, deals, stage-history, documents, contracts, invoices с жизненным циклом/PDF/историей, contract-invoice links и настройки компании.
Dashboard реализован в CRM-250—CRM-262. Общий GET /audit-logs и reset-password ещё не реализованы.
Таблицы будущих endpoint ниже описывают целевой контракт, а не наличие маршрутов.
Текущий срез и согласованные нерешённые вопросы: [HANDOFF.md](HANDOFF.md).

## 1. Общие правила

- Все защищённые endpoints требуют действующую сессию.
- Аутентификация использует secure HttpOnly cookies; для изменяющих запросов включена CSRF-защита.
- Проверка ролей и доступа к записи выполняется на Backend.
- UUID передаются в URL как строки.
- Даты передаются ISO 8601; timestamps с часовым поясом, хранение UTC.
- Списки поддерживают `page`, `page_size`, `sort_by`, `sort_order` и согласованные фильтры.
- Максимальный `page_size` должен быть ограничен конфигурацией.
- Денежные суммы передаются как десятичные строки, например `"1250.00"`, чтобы избежать потери точности JSON/JavaScript. Backend валидирует Decimal.
- Валюта передаётся ISO 4217 кодом (`RUB`, `EUR`, `USD`).
- Ошибки имеют единый формат.

### Формат ошибки

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Проверьте переданные данные",
    "details": [{"field": "email", "message": "Некорректный адрес"}]
  }
}
```

Рекомендуемые HTTP-статусы: 400 — бизнес-ошибка/невалидное действие; 401 — не авторизован; 403 — нет прав; 404 — ресурс не найден или недоступен; 409 — конфликт/дубликат/неподходящее состояние; 422 — ошибка схемы; 500 — внутренняя ошибка без раскрытия stack trace.

## 2. Аутентификация

### Служебный endpoint

`GET /api/v1/health` доступен без аутентификации и проверяет PostgreSQL через SELECT 1.
200: `{"status":"ok"}`; 503: ошибка с code `DATABASE_UNAVAILABLE`.
Детали подключения и исключения не возвращаются.
Swagger доступен по /docs, JSON-схема — /openapi.json; тег health описывает проверку.

Ошибки валидации возвращают 422/VALIDATION_ERROR; details содержит field
(например body.count) и безопасное message без входного значения.
HTTP-ошибки используют UNAUTHORIZED, FORBIDDEN, NOT_FOUND, METHOD_NOT_ALLOWED,
CONFLICT либо HTTP_ERROR. Необработанные ошибки — 500/INTERNAL_ERROR.
Доменные исключения передают явно заданные безопасные code/message/status.
Для всех ошибок details — массив, в том числе пустой.

| Метод | Endpoint | Назначение |
|---|---|---|
| POST | `/auth/login` | Вход; устанавливает session cookies |
| POST | `/auth/logout` | Завершение сессии |
| POST | `/auth/refresh` | Продление с ротацией токена и отзывом предыдущей сессии |
| GET | `/auth/me` | Текущий пользователь и роль |
| POST | `/auth/change-password` | Смена собственного пароля |
| POST | `/auth/csrf` | Получение CSRF-токена для cookie-привязки |

Реализованы login, csrf, refresh, logout, me и change-password.
Сначала POST /auth/csrf (200, {"csrf_token":"..."}), затем передавайте
X-CSRF-Token и cookies при login/refresh/logout.
login принимает {"email":"sales@example.com","password":"..."}.
login и refresh возвращают 200, {"expires_at":"ISO 8601 UTC"}, и HttpOnly
cookie crm_session с Max-Age=SESSION_TTL_MINUTES*60.
logout возвращает 204, отзывает текущую сессию и очищает cookies.
После входа/refresh получите новый CSRF-токен. Пароль и токен сессии в JSON
не возвращаются. Email сопоставляется без учёта регистра.
401 INVALID_CREDENTIALS — неверные реквизиты, неизвестный либо заблокированный
пользователь; 401 UNAUTHORIZED — истёкшая/отозванная/неизвестная сессия.
403 CSRF_FAILED — неверный токен/Origin; 429 RATE_LIMITED — лимит входа
(10 запросов за минуту с IP); 422 — неверная схема.

GET /auth/me возвращает текущего активного пользователя: id, email, full_name,
role, is_active, last_login_at, created_at, updated_at. Нет сессии — 401.
POST /auth/change-password принимает current_password и new_password
(12–1024 символа), требует CSRF и действующую сессию.
Успех — 204, все сессии пользователя отозваны, cookies очищены; нужен новый вход.
Неверный текущий пароль — 400/INVALID_PASSWORD. Пароли в ответах отсутствуют.

## 3. Пользователи (admin)

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/users` | Список пользователей |
| POST | `/users` | Создать пользователя |
| GET | `/users/{user_id}` | Карточка пользователя |
| PATCH | `/users/{user_id}` | Изменить имя/email и разрешённые поля |
| PATCH | `/users/{user_id}/role` | Назначить роль |
| PATCH | `/users/{user_id}/status` | Активировать/заблокировать |
| POST | `/users/{user_id}/reset-password` | Инициировать безопасный сброс/временный пароль |

Доступ: только admin, за исключением `/auth/me` и смены собственного пароля.

Реализованы GET/POST /users, GET/PATCH /users/{user_id} и PATCH role/status.
reset-password пока не реализован и не входит в CRM-043—CRM-048.
POST /users: email, full_name (1–200 символов), password (12–1024), role
(admin/manager/sales, по умолчанию sales). Возвращает 201 с карточкой пользователя.
PATCH /users/{id} принимает только email/full_name, без null;
PATCH role — {"role":"manager"}, PATCH status — {"is_active":false}.
Изменяющие запросы требуют CSRF. Ответы содержат те же поля, что /auth/me.
Список: {"items":[...],"total":0,"page":1,"page_size":20};
page >= 1, page_size 1–100 и не выше MAX_PAGE_SIZE (по умолчанию 100).
sort_by: created_at/email/full_name, sort_order: asc/desc.
409/EMAIL_EXISTS — повтор email без учёта регистра; 404 — неизвестный UUID;
409/LAST_ADMIN — попытка отключить или понизить последнего активного admin.
Блокировка и смена роли отзывают все сессии целевого пользователя.
manager/sales получают 403; неавторизованный запрос — 401.

## 4. Настройки компании и валюты

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/settings/company` | Получить настройки компании |
| PATCH | `/settings/company` | Обновить реквизиты, timezone, default_currency, invoice prefix |
| GET | `/currencies` | Список разрешённых валют и отображаемых символов |

Изменение настроек компании — admin. `default_currency` по умолчанию `RUB`. Валютный код проверяется на Backend.

Реализован только GET /api/v1/currencies: действующая сессия любой из трёх
ролей; без сессии или с отозванной сессией — 401. page >= 1, page_size 1–100
и не выше MAX_PAGE_SIZE; неверные параметры — 422/VALIDATION_ERROR.
Ответ 200: items/total/page/page_size. Элемент: code, name, symbol.
Порядок: RUB («Российский рубль», ₽), EUR («Евро», €), USD («Доллар США», $).
Это централизованный поддерживаемый набор ISO 4217, без конвертации.
GET/PATCH /settings/company реализованы (admin). GET /deals/options читает
company_settings и возвращает default_currency для формы сделки.

## 5. Клиенты

### Клиенты

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/clients` | Поиск, фильтры, сортировка и пагинация |
| POST | `/clients` | Создать клиента |
| POST | `/clients/check-duplicates` | Проверить вероятные дубликаты до сохранения |
| GET | `/clients/{client_id}` | Карточка клиента |
| PATCH | `/clients/{client_id}` | Изменить клиента |
| POST | `/clients/{client_id}/archive` | Архивировать клиента |
| GET | `/clients/{client_id}/contacts` | Контакты клиента |
| GET | `/clients/{client_id}/deals` | Сделки, доступные текущему пользователю |
| GET | `/clients/{client_id}/documents` | Документы с проверкой видимости |
| GET | `/clients/{client_id}/contracts` | Договоры с проверкой видимости |
| GET | `/clients/{client_id}/invoices` | Счета с проверкой видимости |
| POST | `/clients/import` | Импорт CSV/XLSX (только admin/manager) |
| GET | `/clients/export` | Экспорт доступных записей |

Параметры списка: `q`, `client_type`, `status`, `page`, `page_size`, `sort_by`, `sort_order`.

В CRM-058—CRM-062 реализованы POST/GET /clients, GET/PATCH /clients/{client_id}
и POST /clients/{client_id}/archive. Контакты реализованы в CRM-067—CRM-069;
связанные бизнес-списки отложены; импорт/экспорт реализованы в CRM-073—CRM-074.

POST принимает ClientCreate, возвращает 201/ClientMutationResponse; created_by
назначается текущим пользователем. GET карточки возвращает 200/ClientResponse,
PATCH — 200/ClientMutationResponse (карточка с дополнительным duplicate_warning).
PATCH принимает ClientUpdate: пропуск сохраняет поле, null очищает nullable-поле.
Пустой PATCH или передача прежних значений — 200 без изменения записи и аудита.
Создание, чтение и редактирование доступны всем трём ролям для любых клиентов.
Архивирование — только admin/manager; sales получает 403 независимо от автора.
Все изменения требуют действующую cookie-сессию и X-CSRF-Token.

Текущий GET /clients принимает page >= 1 (default 1), page_size 1–100
(default 20), не выше MAX_PAGE_SIZE. Ответ:
{"items":[ClientResponse],"total":0,"page":1,"page_size":20}.
Список включает все статусы, в том числе архивные, без ограничения по created_by.
По умолчанию порядок created_at ASC, id ASC; total считается до пагинации.
На странице за пределами списка items=[], total сохраняется.

Поиск q (до 320 символов) — подстрока без учёта регистра по display_name,
company_name, first_name, last_name, полному имени «имя фамилия», phone, email,
tax_id. Пробелы по краям удаляются; пустой q не ограничивает выборку.
Символы %, _ и обратная косая черта трактуются буквально.
client_type: company/individual; status: potential/active/regular/inactive/archived.
Условия q, client_type и status сочетаются через AND и применяются до total/page.
sort_by: created_at, updated_at, display_name, client_type, status, company_name,
first_name, last_name, email, phone, tax_id, city; sort_order: asc/desc.
При равных значениях вторичная сортировка — id ASC; NULL всегда в конце.
Неизвестные поля сортировки, направление и значения фильтров возвращают 422.

POST /clients/check-duplicates требует сессию любой роли и X-CSRF-Token.
Тело: необязательные display_name, email, phone, tax_id и exclude_client_id UUID.
Ответ 200: {"items":[{"id":"UUID","display_name":"...","matched_fields":["email"]}],"total":1}.
Возвращаются до 20 кандидатов в порядке created_at ASC, id ASC; total — общее
число совпадений, до ограничения. exclude_client_id исключает саму карточку
при редактировании. Пустой запрос возвращает items=[], total=0.

Достаточно одного точного совпадения после нормализации:
display_name/email — нижний регистр и схлопывание пробелов; phone — только
цифры 0–9; tax_id — нижний регистр без пробелов. Пустые нормализованные значения
не участвуют в сравнениях. Проверка включает архивных клиентов и оба типа.
Она не выполняет нечёткий поиск, преобразование кодов страны или объединение.

ClientMutationResponse добавляет duplicate_warning=null, если совпадений нет,
или объект той же формы items/total. Предупреждение вычисляется по итоговой
карточке после создания/PATCH с исключением её ID. Сохранение не блокируется,
автоматического объединения/удаления нет. Предупреждение не хранится в БД
и не гарантирует обнаружение одновременно создаваемых записей.

Архивирование возвращает 200/ClientResponse, атомарно задаёт status='archived'
и archived_at UTC, не удаляет клиента или контакты. Повторный запрос возвращает
прежнюю карточку без изменения времени и повторного аудита. Архивная карточка
остаётся доступной для чтения, PATCH возвращает 409/CLIENT_ARCHIVED.
Восстановление не реализовано. Неизвестный UUID — 404/NOT_FOUND,
неверный UUID/схема/пагинация — 422; без сессии — 401,
без CSRF для изменения — 403/CSRF_FAILED.

### Импорт и экспорт клиентов

POST /clients/import: multipart поле file, query dry_run=true (default),
allow_duplicates=false (default). Требуются admin/manager, сессия и CSRF.
Preview не сохраняет файл или карточки; для применения отправьте файл снова
с dry_run=false. Файл всегда проверяется заново.
Поддерживаются UTF-8 CSV с BOM или без него (запятая/точка с запятой) и XLSX
с одним листом. MIME CSV: text/csv, application/csv, text/plain,
application/vnd.ms-excel; XLSX — стандартный MIME XLSX.
Имя и MIME проверяются вместе с содержимым. Формулы, макросы, внешние ссылки
и XML-сущности XLSX не принимаются.

Заголовок: обязательные client_type, display_name; опциональные company_name,
first_name, last_name, legal_name, tax_id, phone, email, city, address, notes, status.
Повторные/неизвестные/серверные колонки запрещены. Пустая ячейка — пропуск поля.
Статус archived допустим в импорте admin/manager, archived_at задаётся текущим UTC.
UUID, автор и timestamps всегда новые; существующие записи не обновляются.
Номера и телефоны в XLSX следует хранить текстом, чтобы Excel заранее не удалил нули.

Ответ 200/ImportReport: dry_run, total_rows, valid_rows, imported_count,
can_import, requires_duplicate_confirmation, errors, warnings.
errors: [{"row":3,"field":"email","message":"Некорректное значение"}].
row — номер логической строки, начиная с заголовка 1.
warnings: [{"row":3,"existing":{"items":[DuplicateCandidate],"total":1},"file_rows":[2]}].
Совпадения проверяются в базе и среди предыдущих валидных строк файла по CRM-066.
При ошибках запись всего пакета запрещена; при дубликатах нужно allow_duplicates=true.
Заблокированное применение также возвращает 200, но can_import=false,
imported_count=0. Успешное применение фиксирует все карточки и client.created
одним commit. Повторное применение с allow_duplicates=true создаёт новые записи:
автоматического объединения или идемпотентности нет.

MAX_UPLOAD_SIZE_BYTES — размер файла (default 10 MiB);
CLIENT_TRANSFER_MAX_ROWS — строки (default 1000, пустые учитываются в пределе
чтения, но пропускаются при валидации). XLSX: до 1000 ZIP-элементов и
20 MiB суммарного распакованного содержимого; ячейка CSV — до 20 MiB.
400/INVALID_IMPORT_FILE — повреждённый/неподдерживаемый файл или лимит строк;
413/UPLOAD_TOO_LARGE — лимит байтов; 422 — неверный multipart/query;
401/403 — сессия/роль/CSRF. Значения ошибочных ячеек в сообщениях не повторяются.

GET /clients/export?format=csv|xlsx (default csv) разрешён всем ролям.
Фильтры и сортировка совпадают с GET /clients. Экспортируется вся доступная
отфильтрованная выборка, включая архивные карточки, без пагинации.
Ответ — файл с Content-Disposition и Cache-Control: no-store.
Колонки совпадают с входными, без UUID/автора/timestamps: это перенос карточек,
не резервная копия БД. При превышении CLIENT_TRANSFER_MAX_ROWS —
400/EXPORT_TOO_LARGE, без молчаливого усечения.
CSV: UTF-8 BOM, запятая, стандартные кавычки; опасные префиксы формул
(=,+,-,@, управляющие пробелы) защищаются апострофом. Импорт его не удаляет.
XLSX сохраняет значения как текст без выполнения формул. Поля длиннее 32767
символов или с недопустимыми XML-символами дают 400/INVALID_EXPORT_VALUE:
используйте CSV.

### Контактные лица — схемы и маршруты

Схемы данных подготовлены в CRM-057; API контактов реализован в CRM-067—CRM-069.
ClientCreate требует client_type (company/individual) и
display_name (1–250 символов). status по умолчанию potential; разрешены также
active, regular, inactive. Остальные поля карточки опциональны и nullable:
company_name/legal_name до 250, first_name/last_name/city до 120,
tax_id до 100, phone до 50, email до 320 с проверкой формата, address и notes.
ContactCreate требует first_name (1–120), остальные поля опциональны:
client_id UUID или null, last_name до 120, position до 150, phone до 50,
email до 320; is_primary по умолчанию false.

ClientUpdate/ContactUpdate предназначены для PATCH: пропущенные поля
не меняются, null очищает только nullable-поля. client_type/display_name/status,
first_name контакта и is_primary не принимают явный null.
Все входные схемы запрещают неизвестные и серверные поля: id, created_by,
timestamps, archived_at. Архивный статус не задаётся через обычный create/PATCH,
а через отдельную операцию архивирования. website/country/owner_user_id
в карточке клиента отсутствуют. Строки очищаются от пробелов по краям.
ClientResponse/ContactResponse включают UUID и серверные timestamps с часовым
поясом; ClientResponse также содержит created_by, полный status и archived_at.

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/contacts` | Поиск контактов |
| POST | `/contacts` | Создать контакт |
| GET | `/contacts/{contact_id}` | Получить контакт |
| PATCH | `/contacts/{contact_id}` | Изменить контакт |
| POST | `/contacts/{contact_id}/archive` | Архивировать контакт |

Backend проверяет, что контакт, выбранный в сделке, принадлежит тому же клиенту.

Контакты входят в общий каталог: создание, чтение и PATCH доступны admin,
manager и sales, архивирование — admin/manager (политика архивирования клиентов).
Изменения требуют cookie-сессию и X-CSRF-Token.
POST /contacts принимает ContactCreate, возвращает 201/ContactResponse.
GET /contacts/{id} и PATCH /contacts/{id} возвращают 200/ContactResponse.
PATCH использует ContactUpdate; пропуск поля сохраняет его, null очищает
nullable-поле. client_id=null отвязывает контакт без удаления.
Если контакт связан хотя бы с одной сделкой (включая архивную), смена client_id
или отвязка запрещена: 409/CONTACT_IN_USE; остальные поля можно редактировать.
GET /contacts принимает page/page_size (1–100, не выше MAX_PAGE_SIZE),
необязательные client_id и q (до 320 символов, подстрока без учёта регистра
по имени/фамилии/телефону/email, LIKE-метасимволы экранируются).
GET /clients/{id}/contacts принимает page/page_size.
Оба списка включают архивные контакты, упорядочены created_at ASC, id ASC
и возвращают items/total/page/page_size. Неизвестный client_id — 404.

Назначение is_primary=true при создании/PATCH атомарно снимает признак
с прежнего активного основного контакта того же клиента. При переносе
основного контакта к другому клиенту прежний основной у получателя снимается;
источник может остаться без основного. Для client_id=null уникальность
основного не применяется. Автоматического выбора нового основного нет.
POST /contacts/{id}/archive возвращает 200, ставит archived_at UTC и
is_primary=false; повторный вызов не меняет дату и аудит.
Архивные контакты читаются, PATCH возвращает 409/CONTACT_ARCHIVED.
Создание/редактирование контакта у архивного клиента (включая перенос от него)
возвращает 409/CLIENT_ARCHIVED; чтение и архивирование контакта разрешены.
Неизвестный контакт/клиент — 404, неверные данные — 422, запрещённая роль —
403, отсутствие сессии — 401. Состоявшиеся изменения и аудит атомарны;
пустой PATCH или прежние значения не создают новых событий.

Списки сделок, документов и счетов клиента (CRM-070—CRM-072) отложены владельцем
до реализации соответствующих моделей; production-маршруты пока не добавлены.

## 6. Этапы сделок

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/deal-stages` | Получить активные этапы (admin может запросить и неактивные) |
| POST | `/deal-stages` | Создать промежуточный этап (admin) |
| PATCH | `/deal-stages/{stage_id}` | Переименовать/изменить свойства в пределах правил (admin) |
| PATCH | `/deal-stages/reorder` | Изменить порядок (admin) |
| POST | `/deal-stages/{stage_id}/activate` | Активировать (admin) |
| POST | `/deal-stages/{stage_id}/deactivate` | Деактивировать этап без привязанных сделок (admin) |

Нельзя через API создавать вторые `is_won`/`is_lost` этапы, менять терминальные флаги или удалять системные конечные этапы. Операции администратора валидируются на Backend.

Реализовано CRM-093—CRM-101. Миграция 0005 автоматически создаёт пять начальных
активных системных этапов. GET /deal-stages доступен всем активным ролям:
page >= 1 (default 1), page_size 1–100 (default 20), не выше MAX_PAGE_SIZE;
include_inactive=false по умолчанию. include_inactive=true разрешён только admin,
manager/sales получают 403. Ответ 200: {items:[StageResponse],total,page,page_size}.
total считается после фильтра активности, до пагинации. Порядок — position ASC,
id ASC; позиции учитывают и неактивные этапы. На странице за пределами — items=[].
StageResponse: id UUID, code, name, position, is_active, is_won, is_lost,
is_system, created_at/updated_at UTC. Отдельного GET /deal-stages/{id} нет.

Все изменения требуют admin, действующей cookie-сессии и X-CSRF-Token:

- POST /deal-stages: {"code":"qualification","name":"Квалификация"}, 201/StageResponse.
  code — 1–50 символов, lowercase ASCII [a-z][a-z0-9_]*; name — 1–120 символов
  после trim. Создаётся активный обычный несистемный этап после всех обычных,
  перед won/lost; позиции конечных этапов сдвигаются атомарно.
- PATCH /deal-stages/{id}: только обязательное name; 200/StageResponse.
  Можно переименовать и системный этап; code и тип остаются неизменными.
  Прежнее имя не создаёт нового аудита и не меняет updated_at.
- PATCH /deal-stages/reorder: {"stage_ids":["UUID",...]}. Передать полную
  перестановку обычных этапов, включая неактивные; won/lost не передавать.
  200 — массив всех StageResponse в новом порядке. Обычные этапы получают
  позиции 1..N, затем won, lost. Прежний порядок — без дополнительного аудита.
- POST activate/deactivate: без тела, 200/StageResponse. Повторный запрос
  идемпотентен. Активация/деактивация не меняет позицию, code или terminal flags;
  это относится и к системным этапам. DELETE не предоставляется (405).

409/STAGE_CODE_RESERVED — попытка создать код new/negotiation/commercial_offer/
won/lost; 409/STAGE_CODE_EXISTS — занятый пользовательский code.
409/STAGE_ORDER_CONFLICT — неполная/устаревшая перестановка, неизвестный UUID
или конечный этап в stage_ids. Повтор UUID в перестановке — 422.
Неизвестный UUID этапа в операции — 404/NOT_FOUND; неверный UUID/поля/пагинация —
422/VALIDATION_ERROR. Неизвестные поля DTO, включая position/is_system/is_won/
is_lost/is_active в PATCH, запрещены. Отсутствие сессии — 401, запрещённая роль —
403, неверный CSRF/Origin — 403/CSRF_FAILED. Изменения и аудит — один commit.

CRM-102 выполнена после модели сделки: деактивация занятого этапа возвращает
409/STAGE_IN_USE с числом блокирующих сделок в message. Учитываются все сделки,
включая архивные. Этап и аудит при отказе не меняются. Назначение этапа и его
деактивация согласованы блокировками PostgreSQL; неактивный этап нельзя назначить.

## 7. Сделки

CRM-103—CRM-111 реализуют модель/миграцию, связи, Decimal и валютную валидацию,
DealResponse (сумма — десятичная строка; timestamps с поясом; archived_at).
CRM-112—CRM-125 подключают создание/чтение/PATCH/archive/stage/stage-history.
Документы сделки реализованы в CRM-160. Списки договоров сделки реализованы в CRM-162—CRM-168. Счета сделки доступны для чтения; комментарии сделки пока не реализованы.

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/deals` | Список доступных сделок |
| POST | `/deals` | Создать сделку |
| GET | `/deals/{deal_id}` | Карточка сделки |
| PATCH | `/deals/{deal_id}` | Изменить разрешённые поля |
| PATCH | `/deals/{deal_id}/stage` | Перевести на другой этап |
| GET | `/deals/{deal_id}/stage-history` | История этапов |
| GET | `/deals/{deal_id}/documents` | Документы сделки |
| GET | `/deals/{deal_id}/contracts` | Договоры сделки |
| GET | `/deals/{deal_id}/invoices` | Счета сделки |
| POST | `/deals/{deal_id}/comments` | Добавить комментарий |
| GET | `/deals/{deal_id}/comments` | Получить комментарии |
| POST | `/deals/{deal_id}/archive` | Архивировать сделку по правилам |

Параметры списка: `q`, `client_id`, `owner_user_id`, `stage_id`, `currency`, `date_from`, `date_to`, `amount_min`, `amount_max`, `page`, `page_size`, `sort_by`, `sort_order`.

При переводе в проигранный этап требуется `lost_reason`. Backend выставляет `closed_at` и записывает `deal_stage_history` и `audit_logs`. Для успешного закрытия аналогично фиксируется дата закрытия.

### Пример создания сделки

```json
{
  "title": "Поставка оборудования",
  "client_id": "UUID",
  "contact_id": "UUID",
  "owner_user_id": "UUID",
  "stage_id": "UUID",
  "amount": "250000.00",
  "currency": "RUB",
  "expected_close_date": "2026-12-15",
  "description": "Описание сделки"
}
```

Если `currency` не передана, Backend использует `company_settings.default_currency`, первоначально RUB.

### Реализованный контракт CRM-112—CRM-125

Все маршруты требуют активную cookie-сессию; изменения — X-CSRF-Token.
Admin/manager видят и редактируют все сделки, sales — только собственные.
Для карточки, PATCH, stage и истории чужой записи sales получает такой же
404/NOT_FOUND, как для отсутствующей. SQL scope применяется до count/page;
фильтр чужого owner_user_id возвращает пустой список. Архивирование и повторное
открытие закрытой сделки доступны только admin/manager (решение владельца).

POST /deals возвращает 201/DealResponse. Обязательны title (1–250, trim),
client_id. По умолчанию owner_user_id — текущий пользователь, stage_id — new,
amount — "0.00", currency — настройка БД. Явный null для owner/stage/currency
запрещён; contact_id/expected_close_date/description nullable.
Admin/manager могут выбрать любого активного ответственного; sales при создании
может указать только себя, при PATCH поле owner_user_id ему запрещено.
Клиент/контакт должны существовать и быть неархивными, контакт — принадлежать
выбранному клиенту, ответственный — быть активным, этап — активным.
Создание сразу на won/lost устанавливает closed_at; lost требует lost_reason.
Непустая lost_reason на другом этапе запрещена.

PATCH /deals/{id} возвращает 200/DealResponse. Допускаются title, client_id,
contact_id, owner_user_id, amount, currency, expected_close_date, description.
Пропуск сохраняет значение; null очищает только nullable-поля. При смене клиента
проверяется и сохранённый контакт: его нужно явно очистить/заменить, если он
не относится к новому клиенту. Серверные поля id/created_by/timestamps/archived_at,
stage_id, closed_at, lost_reason и неизвестные поля запрещены (422).
Архивную сделку нельзя редактировать/перемещать (409/DEAL_ARCHIVED), но карточка,
список и история доступны по обычному scope. Список включает архивные записи.
Повторный PATCH без изменений не создаёт аудит.

PATCH /deals/{id}/stage принимает {"stage_id":"UUID","lost_reason":"Причина"}.
При переходе на lost причина обязательна после trim, closed_at ставится сервером;
на won closed_at ставится без причины; на обычный этап closed_at/lost_reason
очищаются. Возврат с terminal на обычный этап — только admin/manager.
Повторный тот же этап — no-op: closed_at, история и аудит сохраняются; сменить
причину без перехода нельзя (409/STAGE_UNCHANGED). Повторное открытие — отдельный
вызов /stage, обычный PATCH его не допускает. Каждый реальный переход и создание
сделки добавляют историю (при создании previous_stage_id=null) и аудит атомарно.
История до миграции 0007 не выдумывается: существующие сделки сохраняются без
ретроспективных строк.

POST /deals/{id}/archive — admin/manager, 200/DealResponse с archived_at UTC;
повтор сохраняет дату и не создаёт новый аудит. DELETE и восстановление из архива
не реализованы. Архивирование не меняет этап/closed_at и не удаляет историю.

GET /deals и GET /deals/{id}/stage-history возвращают items/total/page/page_size,
page>=1, page_size 1–100 и не выше MAX_PAGE_SIZE. История: id, deal_id,
previous_stage_id, new_stage_id, changed_by, reason, changed_at; порядок
changed_at ASC/id ASC; API изменения/удаления истории нет.
Список: q — буквальная подстрока title без учёта регистра (%/_ экранируются),
UUID-фильтры client_id/owner_user_id/stage_id, currency из RUB/EUR/USD;
date_from/date_to — включительные UTC-даты created_at, без подстановки timezone
компании. amount_min/amount_max — включительные Decimal-границы NUMERIC(15,2).
Обе нижние границы должны быть <= верхних, иначе 422/VALIDATION_ERROR.
sort_by: created_at/updated_at/title/amount/currency/expected_close_date;
sort_order asc/desc, по умолчанию created_at DESC; id ASC разрешает равенства,
NULL сортируются последними. Суммы разных валют не агрегируются и не конвертируются.

Ошибки: 401 — нет действующей сессии; 403/FORBIDDEN — запрет роли/назначения/
повторного открытия; 403/CSRF_FAILED — CSRF/Origin; 404/NOT_FOUND — неизвестные
ссылки/запись или чужая сделка; 409/DOCUMENT_CLIENT_MISMATCH — смена клиента сделки с любыми документами, включая архивные;
409/INVOICE_CLIENT_MISMATCH — смена клиента сделки с любыми счетами;
409/OWNER_INACTIVE, CLIENT_ARCHIVED,
CONTACT_ARCHIVED, CONTACT_CLIENT_MISMATCH, STAGE_INACTIVE, DEAL_ARCHIVED —
неподходящие связи/состояние; 422/LOST_REASON_REQUIRED, LOST_REASON_NOT_ALLOWED —
причина проигрыша; остальные ошибки схемы/фильтров — 422/VALIDATION_ERROR.
Деньги в ответах — десятичные строки. Float/bool/NaN/Infinity/отрицательные суммы,
переполнение и лишние дробные знаки входных денег отклоняются.

### Зависимости интерфейса CRM-126—CRM-144/087

GET /deals/options — любая активная роль, ответ {"default_currency":"RUB"}
(реальное текущее значение company_settings). Если строка отсутствует —
503/SETTINGS_UNAVAILABLE. Изменение настроек через этот маршрут невозможно.
GET /deals/options/owners — только admin/manager; page/page_size с обычными
ограничениями, q до 200 символов — буквальная подстрока full_name. Возвращает
items/total/page/page_size, элементы только id/full_name активных пользователей,
порядок full_name ASC/id ASC. Email, роль, хеш пароля и сессии не выдаются.
Sales получает 403, без сессии — 401. Справочник не меняет права GET /users.

CRM-070: GET /clients/{client_id}/deals — любой активный пользователь,
items/total/page/page_size, page>=1, page_size 1–100 и не выше MAX_PAGE_SIZE.
Клиент должен существовать (иначе 404); архивный клиент доступен для чтения.
Admin/manager видят все сделки клиента, sales — только свои; scope применяется
до count/page. Архивные сделки включены, порядок created_at DESC/id ASC.
Маршрут используется вкладкой CRM-087, без пустых заглушек и без нового scope.

Ответы карточки/создания/PATCH/stage/archive и элементы списков сделок дополнены
полями client_name, owner_name, stage_name, contact_first_name/contact_last_name
(nullable). Элементы истории дополнены changed_by_name, previous_stage_name
(nullable), new_stage_name. Это текущие названия связанных записей, не исторический
snapshot имени; UUID и поля истории остаются источником идентичности.
Поля доступны только после проверки scope сделки. Списки используют eager JOIN,
чтобы получение подписей не вызывало N+1. Входные DTO эти поля не принимают;
снимки аудита сохраняют прежний набор DealResponse без вычисленных подписей.



## 8. Документы

`document_type` допускает только `contract`, `commercial_offer`, `invoice`. Документы типа `invoice` создаются системой при выставлении счёта, обычная ручная загрузка такого типа запрещена.

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/documents` | Список документов, доступных пользователю |
| POST | `/documents/upload` | Загрузка договора или коммерческого предложения (`multipart/form-data`) |
| GET | `/documents/{document_id}` | Метаданные документа |
| GET | `/documents/{document_id}/download` | Защищённое скачивание |
| POST | `/documents/{document_id}/archive` | Архивирование документа |

Параметры списка: `document_type`, `client_id`, `deal_id`, `created_from`, `created_to`, `page`, `page_size`.

При загрузке требуется `document_type` (`contract` или `commercial_offer`), `title`, файл; `client_id` и `deal_id` необязательны, но должен быть хотя бы один контекст связи для рабочих документов. Для типа `contract` после загрузки создаётся запись договора через `/contracts`.

### Реализованный контракт CRM-146—CRM-160 и CRM-071

Реализованы все пять маршрутов таблицы документов, а также
GET /clients/{client_id}/documents и GET /deals/{deal_id}/documents.
GET /documents дополнен поиском и фильтрами в CRM-161; контракт описан ниже.
Все чтения требуют активной cookie-сессии, изменения дополнительно X-CSRF-Token.
Admin/manager видят все документы, sales — только документы своих сделок;
автор загрузки и доступ к карточке клиента не дают дополнительного доступа.
Чужой/отсутствующий документ или сделка для sales — одинаковый 404/NOT_FOUND.
Без сделки документ доступен только admin/manager, загрузка sales без сделки — 403.

POST /documents/upload: multipart-поля document_type (contract/commercial_offer),
title (1–250 после trim), file обязательны; client_id/deal_id — UUID, хотя бы один.
Неизвестные поля запрещены, invoice и server fields — 422/VALIDATION_ERROR.
Сделка должна быть доступной и неархивной; клиент должен существовать и быть
неархивным. При двух ссылках client_id обязан совпадать с клиентом сделки.
Если задан только deal_id, client_id остаётся null; клиентский список всё равно
находит документ через сделку. Метаданные связей после загрузки не редактируются.
201 возвращает DocumentResponse: id, document_type, title, original_filename,
content_type, size_bytes, client_id, deal_id, invoice_id (UUID для системного PDF, иначе null), uploaded_by,
created_at, archived_at. storage_key и серверный путь не выдаются ни в DTO, ни в аудит.
GET метаданных и POST archive возвращают тот же DTO с кодом 200.

Расширения PDF/DOCX/XLSX и MIME должны совпадать: application/pdf,
application/vnd.openxmlformats-officedocument.wordprocessingml.document,
application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.
Проверяется PDF-парсером (непустой, незашифрованный PDF с корректной структурой),
Office — ZIP/CRC, Content_Types, основной XML и XML без entity expansion.
Предел распаковки Office 50 MiB/2000 элементов; дубли путей, traversal,
зашифрованные ZIP и макросы VBA отклоняются. Это проверка формата, не антивирус.
Имена — до 255 символов, без путей, двоеточия и управляющих символов.
MAX_UPLOAD_SIZE_BYTES ограничивает файл (по умолчанию 10 MiB): превышение —
413/FILE_TOO_LARGE. ASGI дополнительно ограничивает поток multipart до лимита
файла + 64 KiB служебных полей, в том числе без Content-Length, до записи в storage.
Неверные расширение/MIME/содержимое/имя — 422/INVALID_FILE; отсутствующий контекст,
поле или UUID — 422/VALIDATION_ERROR. 409: DOCUMENT_CLIENT_MISMATCH,
CLIENT_ARCHIVED, DEAL_ARCHIVED. Отсутствующая ссылка — 404/NOT_FOUND.

Списки: items/total/page/page_size, page>=1, page_size 1–100 и <= MAX_PAGE_SIZE;
порядок created_at DESC/id ASC, scope в SQL до count/page. Клиентский список
включает прямую связь client_id и связь через сделку без дублей. Неизвестный клиент —
404; архивный клиент/сделка доступны для чтения. Списки включают архивные документы.
Недоступная сделка проверяется до выдачи списка.

Архивирование разрешено admin/manager и sales для документов своих сделок
(решение владельца). Повторное архивирование — 200 с прежней датой, без нового
аудита. Скачивание архивного файла сохраняется по обычному scope. Удаления и
восстановления нет; archive не вызывает удаление объекта storage.
Смена клиента сделки при любых её документах запрещена, включая архивные:
PATCH /deals/{id} возвращает 409/DOCUMENT_CLIENT_MISMATCH.

Download отдаёт поток с Content-Disposition: attachment (UTF-8 filename),
Content-Length, X-Content-Type-Options: nosniff, Cache-Control: private, no-store.
Нет публичного URL или редиректа на storage. Отсутствующий файл/небезопасная
конфигурация хранилища — 503/STORAGE_UNAVAILABLE без внутренних путей.
Upload + metadata + document.uploaded аудит атомарны в БД; при ошибке БД
сервис удаляет только новый объект-компенсацию. Archive + document.archived —
одна транзакция. Падение процесса между storage и commit требует сверки объектов
с БД; автоматической очистки нет. Карточки contracts реализованы в CRM-162—CRM-168; system invoice PDF
создаётся при выставлении счёта и отдаётся после проверки scope.

### Поиск и фильтры документов (CRM-161)

GET /documents принимает q (до 320 символов, буквальная подстрока title без учёта
регистра, trim; %, _ и обратная косая черта экранируются), document_type
(contract/commercial_offer/invoice), client_id/deal_id (UUID), created_from/created_to
(включительные ISO-даты created_at в UTC). Пустой q не ограничивает выборку.
Нижняя дата больше верхней — 422/VALIDATION_ERROR; дата 9999-12-31 допустима.
Фильтры совместимы, применяются в SQL вместе с scope до count/page. Фильтр
client_id включает документы только со ссылкой на сделку этого клиента.
Неизвестный клиент или недоступная/неизвестная сделка — 404, неправильные типы
и значения фильтров — 422. Подмена фильтра не расширяет права пользователя.
Связанные /clients/{id}/documents и /deals/{id}/documents сохраняют прежнюю пагинацию.

## 9. Договоры

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/contracts` | Список договоров |
| POST | `/contracts` | Создать карточку договора для загруженного document_id типа contract |
| GET | `/contracts/{contract_id}` | Карточка договора |
| PATCH | `/contracts/{contract_id}` | Изменить метаданные договора |
| GET | `/contracts/{contract_id}/invoices` | Список связанных счетов |
| POST | `/contracts/{contract_id}/invoices/{invoice_id}` | Связать договор со счётом |
| DELETE | `/contracts/{contract_id}/invoices/{invoice_id}` | Удалить только связь |

Тело `POST /contracts`:

```json
{
  "document_id": "UUID",
  "contract_number": "Д-2026-001",
  "contract_date": "2026-11-03",
  "valid_until": "2027-11-03",
  "client_id": "UUID",
  "deal_id": "UUID"
}
```

Связи многие-ко-многим. Нельзя связать договор одного клиента со счётом другого клиента без явно утверждённого бизнес-исключения.

### Реализованный контракт CRM-162—CRM-168

Реализованы GET/POST /contracts, GET/PATCH /contracts/{id},
GET /clients/{client_id}/contracts и GET /deals/{deal_id}/contracts.
Связи /contracts/{id}/invoices и /invoices/{id}/contracts реализованы в блоке
основы счетов CRM-169—CRM-173/228; подробности ниже.
CRM-175 реализована: PDF создаётся только системным workflow issue.
Ручная загрузка invoice запрещена и отдельно проверена в CRM-174.

Все чтения требуют активную cookie-сессию, POST/PATCH — X-CSRF-Token.
Admin/manager видят все договоры; sales — только договоры по своим сделкам,
определённым через исходный Document. Автор карточки не даёт дополнительного доступа.
Чужая и отсутствующая карточка для sales возвращают одинаковый 404/NOT_FOUND.
Документ без сделки и его карточка доступны только admin/manager.

POST: обязательны document_id и client_id. deal_id nullable, по умолчанию null.
Документ должен существовать, быть доступным, неархивным и иметь тип contract.
Вторая карточка на тот же документ — 409/CONTRACT_EXISTS. Неподходящий тип —
409/DOCUMENT_TYPE_MISMATCH. Сделка договора должна совпадать с document.deal_id,
включая null (409/DOCUMENT_CONTEXT_MISMATCH). Явный клиент документа и клиент
сделки должны совпадать с client_id договора (409/DOCUMENT_CLIENT_MISMATCH).
Связи закрепляются при создании и не меняют уже загруженный Document.

contract_number — nullable строка 1–100 после trim, contract_date/valid_until —
nullable даты; все три поля необязательны при создании. При двух датах valid_until
должен быть >= contract_date. PATCH принимает только эти три поля; пропуск сохраняет,
null очищает. Даты проверяются на объединённом результате PATCH, а не только
на присланных полях. Неизвестные поля, document_id/client_id/deal_id и серверные
поля в PATCH запрещены (422/VALIDATION_ERROR). Title и файл хранятся в Document.

POST возвращает 201, GET/PATCH — 200 с ContractResponse: id, document_id,
contract_number, contract_date, valid_until, client_id, deal_id, created_by,
created_at, updated_at, archived_at. Физического удаления/восстановления/
отдельного HTTP-архивирования Contract в этом блоке нет. Архивирование файла
не меняет contract.archived_at: архивный файл и карточка доступны для чтения,
редактирование карточки после архивирования файла запрещено.

Чтение архивного контекста разрешено по обычному scope. Создание/редактирование
при архивном документе, клиенте, сделке или самой карточке запрещено:
409/DOCUMENT_ARCHIVED, CLIENT_ARCHIVED, DEAL_ARCHIVED, CONTRACT_ARCHIVED.
Создание/редактирование и contract.created/contract.updated аудит фиксируются
одним commit; ошибка аудита откатывает карточку, исходный файл сохраняется.
Повторный PATCH без изменений не меняет timestamps и не добавляет аудит.

Списки: items/total/page/page_size; page>=1, page_size 1–100 и <= MAX_PAGE_SIZE.
GET /contracts поддерживает client_id/deal_id/document_id; порядок created_at DESC/id ASC.
Фильтр document_id добавлен для UI CRM-177—CRM-191: UUID валидируется, доступ
к исходному документу проверяется до выборки; чужой/отсутствующий файл — 404,
неверный UUID — 422. Нет карточки у доступного файла — items=[], total=0.
Фильтр и scope применяются вместе до count/page; он не раскрывает чужую карточку.
Scope и фильтры применяются до count/page. Неизвестный клиент/недоступная сделка
возвращают 404; за пределами страницы items=[], total сохраняется.
Прочие ошибки сессии/роли/CSRF — общие 401/403; невалидные DTO/параметры — 422.

### Связи договоров со счетами (CRM-169—CRM-173/228)

POST /contracts/{contract_id}/invoices/{invoice_id} требует доступ к обеим
записям, cookie-сессию и X-CSRF-Token. Совпадение client_id обязательно, иначе
409/CONTRACT_CLIENT_MISMATCH. Успех — 200/LinkResponse: id, contract_id, invoice_id,
created_by, created_at. Повторное добавление существующей связи возвращает её
прежние id/дату/автора без нового аудита. Один договор может иметь много счетов,
один счёт — много договоров. Валюта счёта при связывании не меняется.

Новая связь с архивным договором/файлом/клиентом/сделкой запрещена (обычные
409 *_ARCHIVED). Существующая связь и архивная история доступны по обычному scope.
DELETE того же URL удаляет только строку связи: 204, повтор при отсутствии связи
также 204 без нового аудита. Удаление связи допускается и для архивного контекста,
но требует доступа к обеим записям. Invoice/Contract/Document и файл не удаляются.
Чужая или отсутствующая сторона — одинаковый 404; роль/CSRF/сессия проверяются
обычным порядком. Нельзя менять клиента счёта, пока у него есть договорные связи:
409/CONTRACT_CLIENT_MISMATCH (включая связи со скрытыми для текущего sales договорами).

GET /contracts/{id}/invoices и GET /invoices/{id}/contracts возвращают стандартные
InvoiceList/ContractList с page/page_size. Сначала проверяется доступ к родителю,
затем SQL scope дочерних записей применяется до count/page. Связь сама по себе
не даёт доступа к чужой сделке. Порядок created_at DESC/id ASC, архивные доступные
карточки включены. Добавление/удаление и события contract_invoice_link.created /
contract_invoice_link.removed фиксируются одной транзакцией; ошибка аудита
откатывает связь, не изменяя сами бизнес-сущности.

## 10. Счета

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/invoices` | Список доступных счетов |
| POST | `/invoices` | Создать черновик |
| POST | `/invoices/from-deal/{deal_id}` | Создать черновик на основании сделки |
| GET | `/invoices/{invoice_id}` | Карточка счёта |
| PATCH | `/invoices/{invoice_id}` | Изменить черновик |
| POST | `/invoices/{invoice_id}/issue` | Выставить счёт, присвоить номер и создать PDF |
| GET | `/invoices/{invoice_id}/pdf` | Скачать PDF |
| POST | `/invoices/{invoice_id}/mark-paid` | Отметить оплаченным (admin/manager) |
| POST | `/invoices/{invoice_id}/cancel` | Отменить (admin/manager) |
| GET | `/invoices/{invoice_id}/contracts` | Получить связанные договоры |

Тело создания черновика:

```json
{
  "client_id": "UUID",
  "deal_id": "UUID",
  "currency": "RUB",
  "due_date": "2026-12-03",
  "notes": "Условия оплаты",
  "items": [
    {
      "description": "Услуга",
      "quantity": "2.000",
      "unit_price": "1500.00"
    }
  ]
}
```

Правила:

- Для ручного создания счёта валюта по умолчанию — default currency компании (RUB при первом запуске).
- При создании из сделки валюта сделки копируется в счёт, если пользователь явно не выбрал другую допустимую валюту.
- Валюта одна на весь счёт и его позиции.
- Сервер самостоятельно рассчитывает `line_total` и `total`; значения, присланные клиентом как итоговые, не считаются достоверными.
- Черновик можно редактировать.
- Выставленный счёт нельзя менять; endpoint `PATCH` возвращает 409 для финансовых полей/позиций.
- Выставление номера и создание PDF выполняются транзакционно/идемпотентно с защитой от повторного запроса.
- После выставления запись `documents` создаётся с `document_type='invoice'` и `invoice_id`.
- `overdue` вычисляется сервером: статус `issued`, due_date наступила или прошла
  (due_date <= текущей бизнес-даты), paid_at отсутствует; источник даты в timezone
  компании — company_settings.timezone.

### Реализованная основа счетов CRM-192—CRM-206 (кроме CRM-196), CRM-211/072

Реализованы GET/POST /invoices, POST /invoices/from-deal/{deal_id},
GET/PATCH /invoices/{invoice_id}, GET /clients/{id}/invoices, GET /deals/{id}/invoices.
Issue/pdf/mark-paid/cancel реализованы; подробные контракты ниже. CRM-175 закрыта
системной генерацией PDF, ручная загрузка invoice остаётся запрещённой.

Все маршруты требуют активную cookie-сессию, изменения — X-CSRF-Token.
Admin/manager имеют общий scope, sales — только счета своих сделок;
client-only счета доступны только admin/manager. Для sales недоступный/отсутствующий
счёт или сделка скрываются за одинаковым 404/NOT_FOUND. Списки фильтруются до
count/page, автор создания и клиентская карточка не расширяют доступ.

POST /invoices: client_id обязателен, deal_id nullable; currency, due_date,
notes, items необязательны. /from-deal/{id} принимает те же необязательные поля,
а client_id/deal_id получает из сохранённой сделки; запрос без полей — JSON {}.
Если deal_id задан, клиент должен совпадать с клиентом сделки, иначе
409/INVOICE_CLIENT_MISMATCH. Клиент/сделка должны существовать, быть доступными
и неархивными. Sales не может создать счёт без своей сделки (403/FORBIDDEN).
Ручной счёт без сделки получает company_settings.default_currency (первоначально
RUB); счёт со сделкой, включая прямой POST, наследует валюту сделки. Явная currency
выбирается из RUB/EUR/USD, null запрещён. Недоступные настройки — 503/SETTINGS_UNAVAILABLE.
Изменение валюты сделки/компании не меняет уже созданный счёт.

Позиции передаются одним массивом items (0–200): description (1–500 после trim),
quantity (Decimal-строка или целое, >0, NUMERIC(15,3)), unit_price (Decimal-строка
или целое, >=0, NUMERIC(15,2)). Float/bool/NaN/Infinity, переполнение и лишняя точность
отклоняются. Сервер считает строку quantity*unit_price с ROUND_HALF_UP до двух
знаков, затем суммирует округлённые строки. Предел каждой строки/итога —
9999999999999.99, превышение — 422/AMOUNT_OVERFLOW. Валюта у строк отсутствует.
Пустой черновик разрешён, total="0.00"; требования готовности к выставлению
проверяет issue-сервис (описан ниже). Налоговых полей/FX/межвалютных итогов нет.

POST возвращает 201/InvoiceResponse: id, invoice_number, client_id, deal_id,
status, issue_date, due_date, paid_at, currency, total, notes, billing_snapshot,
created_by, created_at, updated_at, issued_at, cancelled_at, items.
Элемент items: id, description, quantity (строка с 3 знаками), unit_price и line_total
(строки с 2 знаками), position (порядок с 0). Total — строка с 2 знаками.
При создании status=draft, invoice_number/issue_date/paid_at/issued_at/cancelled_at/
billing_snapshot=null. Серверные поля, items.id/line_total/position и неизвестные
входные поля запрещены (422/VALIDATION_ERROR). Notes nullable, до 10000 символов.

PATCH принимает client_id, deal_id, currency, due_date, notes, items.
Пропуск сохраняет значение; null разрешён только для deal_id/due_date/notes.
Массив items целиком заменяет позиции черновика, порядок определяется массивом;
при замене создаются новые UUID позиций. Тот же массив без изменений сохраняет
UUID и не создаёт аудит. Проверяются сохранённый контекст и назначаемый контекст:
sales не может отвязать счёт от сделки/перенести его в чужую. Смена клиента при
договорных связях запрещена. Клиента сделки с любыми счетами нельзя сменить,
иначе нарушится согласованность; PATCH /deals возвращает INVOICE_CLIENT_MISMATCH.
Файл и выставленные счета не переназначаются этим действием.

GET/PATCH возвращают 200/InvoiceResponse. Любой PATCH счёта со статусом, отличным
от draft, отклоняется с 409/INVOICE_IMMUTABLE, включая изменение позиций/валюты.
No-op PATCH черновика не меняет timestamps/позиции/аудит. Реальное изменение,
замена позиций, total и invoice.updated аудит — одна транзакция;
создание и invoice.created аналогично атомарны. Ошибка расчётов/аудита откатывает
весь запрос. Суммы не агрегируются между валютами.

Списки: items/total/page/page_size; page>=1, page_size 1–100 и <= MAX_PAGE_SIZE.
GET /invoices поддерживает client_id/deal_id, status, currency, date_from/date_to; порядок created_at DESC/id ASC;
неизвестный клиент/недоступная сделка — 404. Архивные контексты читаются, но
недоступны для создания/PATCH (409/CLIENT_ARCHIVED, DEAL_ARCHIVED).
Прочие ошибки DTO — 422, сессии/роли/CSRF — общие 401/403.

## 11. Dashboard

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/dashboard/summary` | KPI клиентов, сделок и счетов |
| GET | `/dashboard/deals-by-stage` | Количество и суммы сделок по этапам и валютам |
| GET | `/dashboard/sales-by-users` | Показатели менеджеров (admin/manager) |
| GET | `/dashboard/revenue` | Выигранные сделки/выставленные/оплаченные счета по периодам и валютам |
| GET | `/dashboard/invoices` | Сводка счетов и просрочки |

Параметры: `date_from`, `date_to`, `currency` (опционально). Суммы разных валют не суммировать.

### 11.3 Реализованный Dashboard (CRM-250—CRM-262)

Все пять GET /dashboard/* выше реализованы, требуют активную cookie-сессию.
summary, deals-by-stage, revenue и invoices доступны всем трём ролям;
sales-by-users — только admin/manager (sales получает 403/FORBIDDEN).
Sales scope всегда определяется сервером по текущему Deal.owner_user_id;
client-only счета видны только admin/manager. Автор записи не расширяет доступ.
Заблокированный пользователь/отсутствующая сессия — 401/UNAUTHORIZED.
Это read-only GET, CSRF не нужен.

Общие query-параметры: date_from/date_to (ISO date, включительно, любая граница
может отсутствовать), currency (RUB/EUR/USD). Обратный интервал, неверная дата,
валюта и неизвестные параметры (включая owner_user_id/scope) — 422/VALIDATION_ERROR.
Без периода — всё доступное время. Нет скрытого ограничения текущим месяцем.
Нужна company_settings.timezone; до её заполнения — 409/COMPANY_NOT_CONFIGURED,
без неявного UTC/browser fallback. Все даты событий фильтруются в timezone компании;
issue_date уже является бизнес-датой. Каждый ответ содержит filters:
{date_from,date_to,currency,timezone,business_date,scope:"team"|"personal"}.

Определения и согласование с данными:

- clients.total — число неархивных клиентов за всё время; clients.new — из них
  созданные в период. Для sales оба числа ограничены EXISTS собственной
  неархивной сделки, клиент учитывается один раз независимо от числа сделок.
  Валютный фильтр применяется к сделкам/счетам, не к клиентам.
- Сделки без archived_at: active — этап не won/lost, период по created_at;
  won/lost — по флагам текущего этапа и closed_at. Распределение по этапам
  использует те же правила, включает занятые неактивные этапы. Архивные сделки
  не входят ни в эти количества/суммы, ни в продажи по менеджерам.
- issued — текущий Invoice.status=issued, период по issue_date (paid и cancelled
  не входят); paid — status=paid, период по paid_at; overdue — подмножество issued,
  due_date <= business_date и paid_at IS NULL. Статус просрочки не сохраняется.
  Архив клиента/сделки не удаляет счёт из финансовых агрегатов; SQL scope сохраняется.
- Продажи по менеджерам — выигранные сделки по текущему владельцу, не автору
  или историческому исполнителю. Ответ также содержит active/lost. Включаются
  владельцы с данными независимо от текущей роли/активности; пустые владельцы
  не добавляются. Порядок full_name, user_id.

Общие структуры:

```
Stat = {count: integer, by_currency: [{currency, count, amount: "123.45"}]}
Value = {count: integer, amount: "123.45"}
```

count можно складывать по валютам; amount всегда относится к одной валюте,
никакой конвертации или общего денежного итога нет. SQL NUMERIC SUM не ограничен
лимитом отдельного счёта/сделки; JSON amount — строка с двумя дробными знаками.
Нулевой Stat: {count:0,by_currency:[]}; currencies отсортированы по коду.

- /summary: {filters, clients:{total,new}, deals:{active:Stat,won:Stat,lost:Stat},
  invoices:{issued:Stat,paid:Stat,overdue:Stat}}.
- /deals-by-stage: {filters,items:[{stage_id,stage_code,stage_name,position,
  is_won,is_lost,count,by_currency}]}; только этапы с подходящими данными,
  порядок position,stage_id.
- /sales-by-users: {filters,items:[{user_id,full_name,active:Stat,won:Stat,lost:Stat}]}.
- /invoices: {filters,invoices:{issued:Stat,paid:Stat,overdue:Stat}}.
- /revenue: {filters,items:[{month:"2026-02-01",currency,won:Value,issued:Value,
  paid:Value}]}; месяцы соответствующих событий в timezone компании,
  даты фильтра применяются до группировки. Это разные показатели, их суммы
  не складываются в одну «выручку». Порядок month,currency; пустые пары
  месяц/валюта не добавляются, отсутствующая метрика внутри пары равна 0/"0.00".

Каждый агрегат выполняется одним SQL statement snapshot (плюс чтение timezone).
Разные HTTP-запросы могут видеть изменения между запросами; summary внутри
одного ответа согласован. API не является историческим срезом «на дату»:
статусы, владельцы и суммы берутся текущие. Для сравнения со списками применять
тот же scope/архивность/валюту; фильтр даты создания списка счетов отличается
от событийных дат Dashboard.

## 12. Аудит и комментарии

| Метод | Endpoint | Назначение |
|---|---|---|
| GET | `/audit-logs` | Просмотр журнала (admin/manager по правилам) |
| GET | `/clients/{client_id}/comments` | Комментарии клиента |
| POST | `/clients/{client_id}/comments` | Добавить комментарий |

Все важные операции создают audit record автоматически; пользователь не может прислать произвольные old/new values для аудита.

## 13. Проверки API

Правила общей авторизации: 401 — нет действующей сессии или пользователь
заблокирован; 403 — роль не допускает действие. Для sales чужая сделка
или связанная запись скрывается за 404, как и несуществующая.
admin/manager имеют общий scope сделок; sales — owner_user_id=current_user.id.
Документы/договоры/счета наследуют scope сделки; записи без сделки недоступны
sales в текущей политике MVP. Общая клиентская база доступна всем трём ролям.
Scope списка должен применяться до total и пагинации.
Это правила для будущих бизнес-endpoints, а не добавление новых маршрутов в
CRM-049—CRM-051; текущий блок предоставляет и проверяет переиспользуемые политики.

Для каждого endpoint покрыть:

- успешный запрос с правильной ролью;
- неавторизованный запрос;
- запрещённую роль;
- доступ к чужой сделке/документу/счёту;
- несуществующий ID;
- невалидные данные;
- конфликт состояния (например, редактирование выставленного счёта).


### 11.1 Финансовый workflow и PDF (CRM-207—CRM-249)

Все пути с префиксом /api/v1. Записи доступны по существующему scope сделки;
sales видит только счета своих сделок. Финансовые переходы — только admin/manager,
CSRF обязателен. Ошибка scope — 404/NOT_FOUND, роли — 403/FORBIDDEN.

- POST /invoices/{id}/issue без параметров: draft → issued; 200/InvoiceResponse.
  Проверяет позиции и контекст, блокирует счёт/настройки/реквизиты, пересчитывает
  Decimal-итоги, резервирует номер PREFIX-YYYY-NNNNNN, сохраняет отдельные
  billing_snapshot/company_snapshot и private document invoice. issue_date — дата
  компании, issued_at — серверный UTC timestamp. Год номера — год компании.
  INVOICE_EMPTY (422), COMPANY_NOT_CONFIGURED (409), INVOICE_STATE_CONFLICT (409).
  Повтор для уже issued/paid/cancelled с сохранённым PDF возвращает тот же счёт,
  не выделяет номер и не генерирует файл. PDF immutable после issue.
- POST /invoices/{id}/mark-paid без параметров: issued → paid, серверный paid_at;
  повтор paid идемпотентен. Остальные состояния — 409/INVOICE_STATE_CONFLICT.
- POST /invoices/{id}/cancel: {"reason":"Причина отмены"}, trim 1–4000 символов,
  неизвестные поля запрещены. issued → cancelled, cancel_reason/cancelled_at;
  повтор с той же причиной идемпотентен, с другой — 409/CANCEL_REASON_MISMATCH.
  draft/paid отменять нельзя (409/INVOICE_STATE_CONFLICT).
- GET /invoices/{id}/pdf: сохранённые application/pdf bytes, Content-Disposition
  attachment; те же защищённые download/streaming правила, что у документов.
  draft — 409/INVOICE_NOT_ISSUED; потерянный PDF — 503/STORAGE_UNAVAILABLE.
- GET /invoices/{id}/history?page=1&page_size=20: {items,total,page,page_size};
  элементы id,action,actor_name,changed_at,previous_status,new_status,cancel_reason.
  История создания/редактирования/переходов, без раскрытия полного audit payload.
- POST /invoices/preview: {items:[{description,quantity,unit_price}]};
  авторизованный пользователь и CSRF, максимум 200 строк, Decimal-строки,
  200 {items:[{description,quantity,unit_price,line_total,position}],total}.
  Только расчёт, без создания/изменения счёта, нумерации или файлов.

InvoiceResponse дополнен company_snapshot (nullable object), cancel_reason
(nullable string), overdue (boolean), business_timezone (nullable IANA string).
Просрочка: issued AND due_date <= текущая дата компании AND paid_at IS NULL.
Она не заменяет status='issued' в БД. status-фильтр также принимает overdue.
date_from/date_to — включительные даты создания (created_at) в UTC;
обратный интервал — 422/VALIDATION_ERROR, фильтры применяются до count/page.
Денежные поля и quantity остаются строками с фиксированной точностью.

### 11.2 Настройки компании для выставления

GET/PATCH /settings/company — только admin. GET возвращает singleton id=1,
company_name,legal_name,tax_id,address,phone,email,timezone,invoice_prefix,
default_currency,bank_details. Новые настройки после миграции NULL.
PATCH частичный, CSRF, extra fields запрещены; default_currency из каталога,
timezone валидируется ZoneInfo, prefix — [A-Za-z0-9][A-Za-z0-9_-]{0,29}.
company_name (1–200), timezone и prefix нельзя явно обнулить (422).
bank_details: bank_name (до 250), bic (9 цифр), settlement_account и
correspondent_account (по 20 цифр); поля optional/nullable, сохраняются в PDF,
если заполнены. PATCH bank_details заменяет объект целиком.
Остальные лимиты: legal_name 250,tax_id 100,address 4000,phone 50,email 320.
Изменение настроек с company_settings.updated audit — одна транзакция.
Реквизиты и часовой пояс не имеют фиктивных defaults; без обязательных настроек
выставление запрещено. Изменения компании/клиента не изменяют снимки/байты PDF.

## 14. AI-помощник Groq

Все endpoints /api/v1/assistant требуют активную cookie-сессию, все POST — CSRF.
Admin/manager имеют общий scope, sales — общий каталог клиентов и только сделки/
счета/документы своих сделок. Роли и права записи проверяются существующими сервисами;
перед каждым вызовом Groq и перед ответом повторно проверяются сессия, роль и
источники. При смене владельца недоступный источник даёт 404, при отзыве сессии 401,
при смене роли 403. Доступ при поиске применяется в SQL до LIMIT/ranking.

### POST /assistant/ask

Тело: {message:string (trim 1–4000), client_id?:UUID, deal_id?:UUID}.
Можно передать только один контекст; неизвестные поля запрещены (422).
Контекст карточки загружается Backend до обращения к провайдеру; чужая сделка
даёт 404 без передачи в Groq. Это начальная информация, а не ограничение на любые
другие доступные пользователю записи: инструментам по-прежнему нужен собственный scope.

Ответ 200: {answer:string,sources:[{id,title,url,locator:null|string,quote:null|string}],
warnings:[string],model:string}. URL источников формирует сервер: clients/deals/
invoices/documents с UUID либо Dashboard с параметрами фильтров. Quote — реальный
фрагмент индекса, а не пересказ модели. IDs источников модели проверяются по
результатам выполненных инструментов; неизвестные ссылки/ответ без источников
при наличии данных отклоняются. При отсутствии подтверждённых данных возвращается
явное сообщение, без выдуманного фактического ответа.

Инструменты allowlist: search_clients, client_summary, deal_summary,
invoice_summary, search_deals, find_invoices, analytics, search_documents.
Их параметры — Pydantic extra=forbid, без SQL/owner override/изменений данных.
Analytics использует действующие Dashboard агрегаты и роли; суммы — Decimal-строки.
Списки ограничены 20 записями с total/truncated; описания/примечания — 2000 знаков,
история сделки — последние 20 событий. Полные реквизиты компании/клиента из снимков
счёта и позиции invoice не передаются в краткой карточке счёта.

Лимиты: до 5 обращений к модели, до 3 инструментов за один шаг, контекст сообщений
до 100000 символов, timeout отдельного Groq-запроса по настройке (60s), SDK retry=0,
max_completion_tokens=5000. Один активный AI/index запрос на пользователя и 4 на
процесс. Это ограничение параллельности, не распределённый rate limiter/лимит бюджета.
На card actions данные уже получены: JSON completion без tools; в чате финализация
через функцию finalize и проверку ModelAnswer, при последнем шаге JSON без tools.
Groq не допускает JSON mode одновременно с tool calling.

Ошибки: AI_NOT_CONFIGURED (503), AI_UNAVAILABLE (503), AI_RATE_LIMIT/AI_BUSY (429),
AI_INVALID_RESPONSE (502), AI_CONTEXT_LIMIT/AI_TOOL_LIMIT (422), обычные 401/403/404,
COMPANY_NOT_CONFIGURED (409) при аналитике/просрочке без timezone.
Текст ошибок/headers/body провайдера не возвращается клиенту. Ответы LLM не являются
источником истины, изменяющих операций и автоматической отправки сообщений нет.

### POST /assistant/index

Тело {} — подготовить до 3 доступных неархивных документов без индекса;
{document_id:UUID} — подготовить/повторить один доступный документ. Groq для
индексации не вызывается. Ответ {items:[{document_id,status,chunk_count}],remaining}.
Статусы: indexed, partial, empty (в том числе скан без OCR), failed (ошибка/лимит
извлечения). remaining — доступные неархивные файлы без любой записи индекса.
Для partial/empty/failed повтор выполняется с document_id, не бесконечным batch.
Архивный документ — 409/DOCUMENT_ARCHIVED; недоступный/неизвестный — 404,
недоступное хранилище/размер — 503/STORAGE_UNAVAILABLE. Каждый документ сохраняется
атомарно; пакет может быть выполнен частично до ошибки следующего документа.

Извлечение: отдельный процесс, deadline 15s, CPU 12s, на Linux RLIMIT_AS 1GiB;
на macOS переносимый лимит памяти не применяется. Лимиты: 180000 символов,
400 страниц/абзацев/строк, фрагменты до 1600 с шагом 1400. XLSX формулы не
исполняются, DOCX XML парсится defusedxml; OCR отсутствует. Это ресурсные пределы,
не полноценная sandbox для парсеров. Сохраняется только производный текст.

Поиск: websearch_to_tsquery('russian'), GIN/ts_rank_cd, до 8 фрагментов из доступных
неархивных документов, с детерминированным tie-break. coverage содержит total,
prepared, incomplete; если индекс неполный, ответ предупреждает. Семантический
поиск/embeddings и гарантия нахождения перефразированных условий отсутствуют.
