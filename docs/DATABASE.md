# Модель данных PostgreSQL

**Версия:** 1.0  
**СУБД:** PostgreSQL  
**ORM:** SQLAlchemy 2  
**Миграции:** Alembic

Этот документ — согласованная логическая модель. Физические имена столбцов и ограничения должны соответствовать ему. Любые изменения выполнять отдельными миграциями Alembic.

Фактически реализованы users, user_sessions, audit_logs, clients, contacts,
deal_stages, deals, deal_stage_history, documents, contracts, invoices, invoice_items, invoice_sequences,
contract_invoice_links, company_settings, assistant_document_indexes, assistant_document_chunks и служебная alembic_version; head=0013. Остальные таблицы ниже — будущая модель,
а не существующая схема. История ревизий и проверки — в [HANDOFF.md](HANDOFF.md).

## 1. Общие правила

UUID генерируется uuid4 на стороне приложения при INSERT.
created_at/updated_at получают серверный DEFAULT now(); updated_at обновляется
через SQLAlchemy onupdate при UPDATE. При прямом SQL его нужно обновлять явно.
Миксин архивирования использует nullable archived_at без физического удаления.
По решению владельца для сделки используется archived_at; SPECIFICATION.md
согласована с моделью. Физическое удаление сделки через API не предусмотрено.
Миграция 0001 — пустая базовая ревизия: прикладные таблицы добавляются позже.

- Первичные ключи основных сущностей — UUID.
- Время создания/изменения — `TIMESTAMPTZ`, хранить в UTC.
- Денежные значения — `NUMERIC(15,2)`; количество — `NUMERIC(15,3)`.
- Валюта — `CHAR(3)` или `VARCHAR(3)`, код ISO 4217; default `RUB`.
- Пароли хранить только как Argon2id hash.
- Для важных сущностей использовать `archived_at`/`deleted_at` вместо физического удаления.
- Внешние ключи и уникальность задавать в PostgreSQL, а не только в Python.
- Списки всегда отдавать с пагинацией.
- Использовать индексы по FK и частым фильтрам.

## 2. Сущности и связи — обзор

```text
users 1---N deals (owner_user_id)
users 1---N documents (uploaded_by)
users 1---N invoices (created_by)

clients 1---N contacts
clients 1---N deals
clients 1---N documents
clients 1---N contracts
clients 1---N invoices

deal_stages 1---N deals
deals 1---N deal_stage_history
deals 1---N documents
deals 1---N contracts
deals 1---N invoices

contracts 1---1 documents (contract file)
contracts N---M invoices (contract_invoice_links)
invoices 1---N invoice_items
invoices 1---0..1 documents (generated invoice PDF)

users 1---N audit_logs
```

## 3. Таблицы

### 3.1 `users`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| email | VARCHAR(320) | NOT NULL, UNIQUE |
| password_hash | TEXT | NOT NULL |
| full_name | VARCHAR(200) | NOT NULL |
| role | VARCHAR(20) | NOT NULL, CHECK: admin/manager/sales |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |
| last_login_at | TIMESTAMPTZ | NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |

Миграция 0002 создаёт UNIQUE email и функциональный UNIQUE lower(email).
Роли фиксированы CHECK-ограничением: admin, manager, sales.
Удаление пользователей с историческими действиями — блокировка, не физическое удаление.

### 3.2 `user_sessions` (серверное хранение сессий)

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| user_id | UUID | FK users.id, NOT NULL, ON DELETE CASCADE |
| session_token_hash | TEXT | NOT NULL, UNIQUE |
| expires_at | TIMESTAMPTZ | NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| revoked_at | TIMESTAMPTZ | NULL |
| user_agent | TEXT | NULL |
| ip_address | INET | NULL |

Хранить только хеш идентификатора сессии, не секретное значение в открытом виде.

Реализовано в миграции 0002: SHA-256 случайного токена; индекс user_id.
При refresh старая запись получает revoked_at, создаётся новая запись с новым
токеном и expires_at. Продление и отзыв выполняются с блокировкой строки сессии.
Истёкшие записи сохраняются; автоматическая очистка пока не предусмотрена.

### 3.3 `company_settings`

Одна строка настроек компании в MVP. Обеспечить singleton (например, ограничением `id = 1`).

По согласованию владельца миграция 0006 реализует только id SMALLINT,
default_currency VARCHAR(3), created_at и updated_at TIMESTAMPTZ. Строка id=1
создаётся с RUB; CHECK ограничивает id=1 и валюту набором RUB/EUR/USD.
Миграция 0012 добавляет реквизиты, timezone, invoice_prefix и bank_details.
GET/PATCH /settings/company доступны только admin. Новые поля изначально NULL:
миграция не выдумывает реквизиты. Сервис выставления требует непустые
company_name/timezone/invoice_prefix; PATCH запрещает очищать эти три поля.

| Поле | Тип | Ограничения |
|---|---|---|
| id | SMALLINT | PK, CHECK id=1 |
| company_name | VARCHAR(200) | NULL до настройки, обязательно для issue |
| legal_name | VARCHAR(250) | NULL |
| tax_id | VARCHAR(100) | NULL |
| address | TEXT | NULL |
| phone | VARCHAR(50) | NULL |
| email | VARCHAR(320) | NULL |
| default_currency | CHAR(3) | NOT NULL DEFAULT 'RUB' |
| timezone | VARCHAR(100) | NULL до настройки; валидная IANA timezone |
| invoice_prefix | VARCHAR(30) | NULL до настройки; без фиктивного default |
| bank_details | JSONB | NULL; bank_name, bic, settlement_account, correspondent_account |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |

Реквизиты компании используются в PDF-счетах. Изменение реквизитов не меняет уже выставленные счета.

### 3.4 `clients`

Клиент — компания или физическое лицо. Это единая таблица, чтобы сделки, счета и документы могли ссылаться на общий тип клиента.

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| client_type | VARCHAR(20) | NOT NULL, CHECK company/individual |
| display_name | VARCHAR(250) | NOT NULL |
| company_name | VARCHAR(250) | NULL |
| first_name | VARCHAR(120) | NULL |
| last_name | VARCHAR(120) | NULL |
| legal_name | VARCHAR(250) | NULL |
| tax_id | VARCHAR(100) | NULL |
| phone | VARCHAR(50) | NULL |
| email | VARCHAR(320) | NULL |
| city | VARCHAR(120) | NULL |
| address | TEXT | NULL |
| status | VARCHAR(20) | NOT NULL DEFAULT 'potential' |
| notes | TEXT | NULL |
| created_by | UUID | FK users.id, NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |
| archived_at | TIMESTAMPTZ | NULL |

Статусы: `potential`, `active`, `regular`, `inactive`, `archived`. При архивировании согласованно выставлять `status='archived'` и `archived_at`.

CHECK-правила: для `company` требуется `company_name` или `display_name`; для `individual` требуется имя/фамилия или `display_name`. Не добавлять website, country или owner/manager field.

Реализовано миграцией 0004: display_name обязателен и не пуст после trim,
поэтому удовлетворяет обеим альтернативам выше. Тип и пять статусов проверяются
CHECK-ограничениями. Дополнительный CHECK обеспечивает эквивалентность
status='archived' и archived_at IS NOT NULL. created_by ссылается на users;
индекс created_by добавлен к перечисленным поисковым индексам.

Индексы: `display_name`, `client_type`, `status`, `tax_id`, `phone`, `email`; для поиска по имени можно использовать trigram/ILIKE после оценки необходимости.

### 3.5 `contacts`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| client_id | UUID | FK clients.id, NULL допустим |
| first_name | VARCHAR(120) | NOT NULL |
| last_name | VARCHAR(120) | NULL |
| position | VARCHAR(150) | NULL |
| phone | VARCHAR(50) | NULL |
| email | VARCHAR(320) | NULL |
| is_primary | BOOLEAN | NOT NULL DEFAULT FALSE |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |
| archived_at | TIMESTAMPTZ | NULL |

Ограничить максимум одного активного основного контакта на клиента частичным unique index по `client_id WHERE is_primary AND archived_at IS NULL`. Для физлица основные телефон/email можно хранить на `clients`; контакты используются для дополнительных представителей.

Миграция 0004 создаёт индекс uq_contacts_active_primary, индекс client_id,
FK contacts.client_id → clients.id и CHECK непустого first_name.
У контактов без клиента client_id=NULL, ограничение «на одного клиента»
к ним не применяется. Архивные основные контакты не участвуют в уникальности;
восстановление при уже существующем основном контакте запрещается индексом.
Client.contacts и Contact.client связаны через back_populates. Удаление клиента
не каскадирует контакты и не отвязывает их автоматически: FK запрещает удаление
при наличии связей; для бизнес-операций используется архивирование.

Контакты используют существующую схему миграции 0004. Аудит entity_type='contact'
содержит contact.created, contact.updated, contact.archived и contact.primary_changed
(снятие основного при выборе другого), со снимками old_values/new_values.
Контакт и события его изменения фиксируются одной транзакцией.

### 3.6 `deal_stages`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| code | VARCHAR(50) | UNIQUE, NOT NULL |
| name | VARCHAR(120) | NOT NULL |
| position | INTEGER | NOT NULL |
| is_active | BOOLEAN | NOT NULL DEFAULT TRUE |
| is_won | BOOLEAN | NOT NULL DEFAULT FALSE |
| is_lost | BOOLEAN | NOT NULL DEFAULT FALSE |
| is_system | BOOLEAN | NOT NULL DEFAULT FALSE |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |

Ограничения: `NOT (is_won AND is_lost)`; только одна запись `is_won=true`
и одна `is_lost=true`. Уникальные частичные индексы должны ограничивать
терминальные этапы независимо от is_active, иначе возможен второй неактивный
terminal stage, запрещённый SPECIFICATION. У системных стадий terminal flags
не менять. Начальные коды: `new`, `negotiation`, `commercial_offer`, `won`, `lost`.

Seed должен быть идемпотентным и создавать этапы именно в следующем порядке: Новая сделка, Переговоры, Коммерческое предложение, Успешно закрыта, Проиграна.

Реализовано миграцией 0005: UUID/UTC timestamps, UNIQUE code, CHECK кода
^[a-z][a-z0-9_]{0,49}$, непустого name и position > 0. Позиции уникальны через
uq_deal_stages_position (DEFERRABLE INITIALLY IMMEDIATE). Сервис временно
откладывает только эту уникальность для перестановки, затем выполняет flush и
SET CONSTRAINTS ... IMMEDIATE до commit. Порядок обычные → won → lost
поддерживает сервис в одной транзакции под блокировкой; межстрочный CHECK
для этого не создаётся. Неактивные этапы сохраняют свои позиции.

CHECK stage_terminal_codes связывает is_won с code='won' и is_lost с code='lost';
stage_system_codes связывает is_system с пятью зарезервированными кодами.
Дополнительно uq_deal_stages_won и uq_deal_stages_lost — unique partial indexes
WHERE is_won / WHERE is_lost без условия активности. Новые системные/конечные
этапы через API не создаются, code/flags через PATCH недоступны. Физического
удаления через приложение нет; прямое администрирование БД — вне HTTP API.

Пять начальных строк с UUID4 создаются автоматически при upgrade до 0005,
без зависимости миграции от изменяемого кода приложения. Дополнительный CLI
python -m app.modules.deals.seed идемпотентен: на пустом справочнике создаёт пять
этапов, на корректно заполненном — ничего не меняет (UUID, имена, порядок,
активность сохраняются). Частично заполненный/несовместимый справочник даёт
STAGE_SEED_CONFLICT без автоматического исправления. Seed не создаёт пользователей.
События runtime seed — deal_stage.seeded, user_id=NULL; исходные данные миграции
не создают пользовательский аудит. Остальные события deal_stage.created/updated/
reordered/activated/deactivated хранят снимки StageResponse в audit_logs и входят
в ту же транзакцию. Нет отдельной таблицы аудита этапов.

CRM-102 реализована после модели сделки: деактивация считает все привязанные
сделки, включая архивные, и возвращает 409/STAGE_IN_USE с числом при наличии
хотя бы одной. Проверка выполняется после блокировки строк этапов FOR UPDATE.
Триггер deals_require_active_stage при INSERT/UPDATE OF stage_id берёт FOR SHARE
на целевом этапе и отклоняет неактивный этап (23514/deal_stage_must_be_active).
Блокировка сохраняется до commit, защищая назначение этапа от гонки с деактивацией.


### 3.7 `deals`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| title | VARCHAR(250) | NOT NULL |
| client_id | UUID | FK clients.id, NOT NULL |
| contact_id | UUID | FK contacts.id, NULL |
| owner_user_id | UUID | FK users.id, NOT NULL |
| stage_id | UUID | FK deal_stages.id, NOT NULL |
| amount | NUMERIC(15,2) | NOT NULL DEFAULT 0, CHECK >= 0 |
| currency | VARCHAR(3) | NOT NULL DEFAULT crm_default_currency(), CHECK RUB/EUR/USD |
| expected_close_date | DATE | NULL |
| closed_at | TIMESTAMPTZ | NULL |
| lost_reason | TEXT | NULL |
| description | TEXT | NULL |
| created_by | UUID | FK users.id, NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |
| archived_at | TIMESTAMPTZ | NULL |

Не создавать `probability`. Уникальность валюты/суммы не связана с валютной конвертацией. Проверять в сервисе, что `contact_id`, если указан, относится к тому же клиенту. При переходе в stage с `is_lost=true` требовать `lost_reason`. `closed_at` выставляется/очищается по бизнес-правилам с аудитом.

Физическая модель Deal и миграция 0006 реализованы в CRM-103—CRM-111.
Обязательные FK: client_id, owner_user_id, stage_id и created_by. Для контакта
действует составной FK (contact_id, client_id) → contacts(id, client_id),
с UNIQUE contacts(id, client_id). NULL contact_id разрешён; контакт другого
клиента или без клиента отклоняется. Перенос/отвязка контакта, используемого
сделкой (включая архивную), запрещены: API возвращает CONTACT_IN_USE, прямой SQL
защищён FK. Обычное редактирование контакта сохраняется.

amount — NUMERIC(15,2), диапазон 0–9999999999999.99, CHECK запрещает отрицательные
значения и NaN. Python валидирует Decimal/десятичную строку/целое, запрещает
float/bool, бесконечность, лишние дробные знаки и переполнение. PostgreSQL сам
округляет избыточный scale прямого SQL к NUMERIC(15,2); вход приложения отклоняет его.
Название непустое, probability и deleted_at отсутствуют. Сервисы CRM-112—CRM-125
управляют закрытием: won/lost ставят closed_at, lost требует причину; возврат на
обычный этап очищает closed_at/lost_reason и разрешён только admin/manager.
Архивирование также только admin/manager, без физического удаления.

SQL-функция crm_default_currency() читает company_settings(id=1) при INSERT
без валюты, одинаково для ORM и прямого SQL. Первоначально RUB; изменение
настроек действует только на новые сделки, явно заданная валюта сохраняется.
При отсутствии singleton вставка завершается NOT NULL-ошибкой; подстановки
из env нет. DEFAULT_CURRENCY в конфигурации не переопределяет БД.

Индексы: client_id, contact_id, stage_id, expected_close_date, created_by,
created_at и составной (owner_user_id, stage_id), покрывающий фильтр по владельцу.
Миграция обратима, старые таблицы и начальные этапы при upgrade сохраняются.

### 3.8 `deal_stage_history`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| deal_id | UUID | FK deals.id, NOT NULL |
| previous_stage_id | UUID | FK deal_stages.id, NULL |
| new_stage_id | UUID | FK deal_stages.id, NOT NULL |
| changed_by | UUID | FK users.id, NOT NULL |
| reason | TEXT | NULL |
| changed_at | TIMESTAMPTZ | NOT NULL |

Добавлять запись при каждом реальном переходе этапа. Историю нельзя редактировать обычным пользователям.

Реализовано миграцией 0007 и DealStageHistory: UUID4, TIMESTAMPTZ DEFAULT now(),
все FK без каскадного удаления. Индексы (deal_id, changed_at, id) и changed_by.
При создании через API записывается initial entry с previous_stage_id=NULL;
при переходе — прежний/новый этап, actor, время и причина проигрыша (если есть).
No-op не создаёт строк. У прежних сделок миграция не фабрикует историю.
Изменение Deal, история и audit_logs фиксируются одной транзакцией сервиса.
История выдаётся только через защищённый GET с тем же scope, что у сделки;
HTTP-маршрутов изменения/удаления нет. Downgrade удаляет только таблицу истории,
не изменяя Deal; его данные истории при откате теряются.

### 3.9 `documents`

Таблица метаданных всех файлов. Бинарные данные хранятся вне PostgreSQL.

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| document_type | VARCHAR(30) | NOT NULL: contract/invoice/commercial_offer |
| title | VARCHAR(250) | NOT NULL |
| original_filename | VARCHAR(255) | NOT NULL |
| storage_key | TEXT | NOT NULL, UNIQUE |
| content_type | VARCHAR(150) | NOT NULL |
| size_bytes | BIGINT | NOT NULL, CHECK >= 0 |
| client_id | UUID | FK clients.id, NULL |
| deal_id | UUID | FK deals.id, NULL |
| invoice_id | UUID | FK invoices.id, NULL, UNIQUE |
| uploaded_by | UUID | FK users.id, NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| archived_at | TIMESTAMPTZ | NULL |

Правила по типам:

- `contract`: по решению владельца допускается загруженный черновик файла
  без карточки contracts; после оформления договора действует связь one-to-one.
  Файл хранится бессрочно, без автоматической очистки; доступ по обычному scope документа
  (решение владельца от 2026-11-29);
- `commercial_offer`: может быть связан с клиентом и/или сделкой;
- `invoice`: создаётся системой при выставлении счёта, связан с одним счётом через `invoice_id`; ручную загрузку документа типа invoice запретить.

FK documents.invoice_id → invoices.id добавлен миграцией 0010 после создания invoices,
чтобы разрешить последовательность создания схемы. Не допускать больше одного актуального PDF-документа на счёт; при перевыставлении (которого в MVP нет) потребуется отдельное версионирование.

Физическая таблица documents реализована миграцией 0008. UUID4, created_at DEFAULT
now(), archived_at TIMESTAMPTZ; без updated_at и без каскадных удалений.
CHECK ограничивает тип, непустой title, size_bytes >= 0 и наличие client_id/deal_id.
Индексы: (client_id, created_at, id), (deal_id, created_at, id), uploaded_by;
storage_key и nullable invoice_id уникальны. Миграция 0010 добавила
FK invoice_id → invoices.id; workflow issue создаёт private PDF и запись документа.
Ручная загрузка принимает только contract/commercial_offer и не принимает invoice_id.

При загрузке с deal_id сервис проверяет доступ, активность сделки/клиента и
совпадение явно заданного client_id с клиентом сделки. client_id разрешено
не задавать: клиент определяется JOIN через сделку. Смена клиента сделки при
любых документах, включая архивные, запрещена сервисом DOCUMENT_CLIENT_MISMATCH;
проверка и загрузка согласованы блокировками 43048 → 71093 → строки.
Ограничение смены клиента — правило сервисов, не новый SQL trigger.

### 3.10 `contracts`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| document_id | UUID | FK documents.id, NOT NULL, UNIQUE |
| contract_number | VARCHAR(100) | NULL |
| contract_date | DATE | NULL |
| valid_until | DATE | NULL |
| client_id | UUID | FK clients.id, NOT NULL |
| deal_id | UUID | FK deals.id, NULL |
| created_by | UUID | FK users.id, NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |
| archived_at | TIMESTAMPTZ | NULL |

`document_id` должен ссылаться на `documents.document_type='contract'`; проверка типа выполняется в сервисе (при необходимости дополнительным trigger). Клиент договора должен совпадать с клиентом сделки, если `deal_id` указан.

Contract и миграция 0009 реализованы в CRM-162—CRM-168. UUID4, created_at и
updated_at DEFAULT now(), updated_at обновляется ORM; archived_at nullable.
FK без каскадного удаления: document_id/client_id/deal_id/created_by;
UNIQUE document_id задаёт one-to-one. CHECK: непустой номер при не-null,
valid_until >= contract_date при двух не-null датах. Индексы:
(client_id, created_at, id), (deal_id, created_at, id), created_by.

Тип Document и согласованность контекста проверяются сервисом под блокировками
43048 → 71093 → строки. deal_id карточки равен document.deal_id, client_id
совпадает с явно указанным клиентом файла и клиентом сделки. Если файл имеет
только deal_id, client_id карточки обязателен и проверяется по сделке.
Файл и связи закреплены при создании карточки; PATCH меняет только номер/даты.
SQL scope карточки берётся JOIN через Document → Deal до count/page.
Архивирование документа не переписывает contract.archived_at, но блокирует
редактирование карточки. Отдельного Contract archive endpoint пока нет.

Миграция не создаёт карточки автоматически для старых файлов. Downgrade 0009
удаляет только contracts; исходные документы, файлы и прочие данные сохраняются.
contract_invoice_links реализована миграцией 0011 после создания invoices в 0010;
CRM-169—CRM-173 теперь подключены к реальным карточкам счетов.

### 3.11 `contract_invoice_links`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| contract_id | UUID | FK contracts.id, NOT NULL |
| invoice_id | UUID | FK invoices.id, NOT NULL |
| created_by | UUID | FK users.id, NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |

Unique constraint `(contract_id, invoice_id)`. Проверять в сервисе совместимость клиента договора и клиента счёта. Удаление строки удаляет только связь, не сам документ/счёт.

Физическая ContractInvoiceLink/0011: UUID4, created_at DEFAULT now(),
FK contracts/invoices/users без каскадного удаления. UNIQUE(contract_id,invoice_id)
покрывает выборку от договора; дополнительные индексы invoice_id и created_by.
Клиентская совместимость и права обеих сторон проверяются сервисом под 43048 →
71093 и row locks. Изменение клиента счёта с любыми связями запрещено сервисом.
Повторные add/remove не создают дублей/аудита, удаляется только строка связи.
SQL scope связанных списков применяется и к родителю, и к дочерним записям.

### 3.12 `invoices`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| invoice_number | VARCHAR(80) | NULL до выставления; UNIQUE |
| client_id | UUID | FK clients.id, NOT NULL |
| deal_id | UUID | FK deals.id, NULL |
| status | VARCHAR(20) | NOT NULL DEFAULT 'draft'; draft/issued/paid/cancelled |
| issue_date | DATE | NULL до выставления |
| due_date | DATE | NULL |
| paid_at | TIMESTAMPTZ | NULL |
| currency | CHAR(3) | NOT NULL DEFAULT 'RUB' |
| total | NUMERIC(15,2) | NOT NULL DEFAULT 0, CHECK >= 0 |
| notes | TEXT | NULL |
| billing_snapshot | JSONB | NULL до выставления; снимок клиента |
| company_snapshot | JSONB | NULL до выставления; отдельный снимок компании (0012) |
| cancel_reason | TEXT | NULL; обязательна при отмене (0012) |
| created_by | UUID | FK users.id, NOT NULL |
| issued_at | TIMESTAMPTZ | NULL |
| created_at | TIMESTAMPTZ | NOT NULL |
| updated_at | TIMESTAMPTZ | NOT NULL |
| cancelled_at | TIMESTAMPTZ | NULL |

`invoice_number` допускает NULL только для черновика; PostgreSQL UNIQUE допускает несколько NULL. При выставлении номер обязателен. После выставления запрещено менять client, deal, positions, total, currency, issue_date, billing_snapshot. Для исправления — отмена и новый счёт. Статус `overdue` вычисляется в API/UI, а не сохраняется: `status='issued' AND due_date <= current_date` и `paid_at IS NULL`.

При аудите владелец делегировал выбор правила; принято <=: просрочка начинается в день due_date.
Сервер использует текущую дату в company_settings.timezone; UTC-дата сервера
не подменяет бизнес-дату. paid_at/issued_at/cancelled_at хранятся в UTC.

Не создавать поля `tax_rate`, `subtotal`, `tax_total`. `currency` обязательна.

Invoice/0010 реализована с UUID4, timestamps DEFAULT now(), валютой из функции
crm_default_currency(), total NUMERIC(15,2), JSONB billing_snapshot и FK без
каскадного удаления. CHECK ограничивают четыре кода статуса, RUB/EUR/USD,
неотрицательный finite total (NaN запрещён) и наличие номера для non-draft.
Invoice_number уникален; индексы (client_id,created_at,id), (deal_id,created_at,id),
created_by. Runtime реализует draft → issued → paid и issued → cancelled.
При issue фиксируются оба снимка и PDF; paid/cancel не меняют финансовые поля/PDF.
cancel_reason и company_snapshot добавлены миграцией 0012. Просрочка вычисляется
без сохранения дополнительного статуса.

Согласованность клиента со сделкой проверяется сервисом под блокировками:
смена клиента сделки со счетами запрещена (INVOICE_CLIENT_MISMATCH).
SQL scope счёта — JOIN с сохранённой Deal, не created_by. API не удаляет Invoice.
Immutable guard для non-draft действует в сервисе PATCH; отдельного SQL trigger
неизменности/сумм нет. Права, расчёты и audit находятся в одной транзакции.

### 3.13 `invoice_items`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| invoice_id | UUID | FK invoices.id, NOT NULL |
| description | VARCHAR(500) | NOT NULL |
| quantity | NUMERIC(15,3) | NOT NULL, CHECK > 0 |
| unit_price | NUMERIC(15,2) | NOT NULL, CHECK >= 0 |
| line_total | NUMERIC(15,2) | NOT NULL, CHECK >= 0 |
| position | INTEGER | NOT NULL DEFAULT 0 |

Валюта наследуется от счёта. На выставленном счёте строки неизменяемы. `line_total` и `invoices.total` пересчитывает Backend в транзакции.

InvoiceItem/0010: UUID4, FK invoices без ON DELETE CASCADE; UNIQUE(invoice_id,
position), CHECK непустого описания, quantity>0, unit_price/line_total>=0,
NaN запрещён, position>=0. ORM и DTO проверяют Decimal/масштаб/диапазон.
Результаты вычисляются через ROUND_HALF_UP на строке, затем суммируются.
При замене items удаляются только прежние позиции draft; старый снимок остаётся
в audit, Invoice сохраняется. Read использует selectinload, без N+1 на позиции.

### 3.14 `invoice_sequences`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| prefix | VARCHAR(30) | NOT NULL |
| year | SMALLINT | NOT NULL |
| current_value | BIGINT | NOT NULL DEFAULT 0 |
| updated_at | TIMESTAMPTZ | NOT NULL |

Unique `(prefix, year)`. При выставлении счёта строка блокируется транзакционно. Формат номера настраивается, например `INV-2026-000001`. Не обещать непрерывную нумерацию при транзакциях, которые завершились ошибкой, если бизнес-правила/законодательство этого не требуют.

InvoiceSequence/0010 реализована с UUID4, updated_at DEFAULT now(),
UNIQUE(prefix,year), CHECK непустого prefix, year 1–9999, current_value>=0.
numbering.reserve_number выделяет номер UPSERT с блокировкой (year,prefix),
внутри транзакции issue; prefix берётся из настроек. Откат issue откатывает счётчик.
Downgrade 0011 удаляет только связи; downgrade 0010 снимает FK documents.invoice_id
и удаляет invoice-таблицы, сохраняя clients/deals/documents/contracts. Данные
счетов при downgrade теряются; это техническая проверка на disposable БД.

### 3.15 `comments`

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| entity_type | VARCHAR(30) | NOT NULL |
| entity_id | UUID | NOT NULL |
| user_id | UUID | FK users.id, NOT NULL |
| content | TEXT | NOT NULL |
| created_at | TIMESTAMPTZ | NOT NULL |

Полиморфная связь не имеет обычного FK на `entity_id`; поэтому допустимые `entity_type` и права проверяются сервисом. Не использовать для хранения системного аудита.

### 3.16 `audit_logs`

Таблица реализована миграцией 0003 для транзакционной истории пользователей:
user.created, user.updated, user.password_changed. События создания первого
admin имеют user_id=NULL. Пароли, их хеши и токены в аудит не записываются.
Индексы: (entity_type, entity_id, created_at), (user_id, created_at).

Операции клиентов записывают client.created, client.updated, client.archived
с entity_type='client', actor user_id и ID клиента. old_values/new_values —
снимки карточки в JSON, UUID и даты сериализуются строками. Создание имеет
old_values=NULL. Клиент и событие аудита фиксируются одной транзакцией.

| Поле | Тип | Ограничения |
|---|---|---|
| id | UUID | PK |
| user_id | UUID | FK users.id, NULL для системных операций |
| action | VARCHAR(80) | NOT NULL |
| entity_type | VARCHAR(40) | NOT NULL |
| entity_id | UUID | NULL для глобальных событий |
| old_values | JSONB | NULL |
| new_values | JSONB | NULL |
| metadata | JSONB | NULL |
| created_at | TIMESTAMPTZ | NOT NULL |

Журнал append-only на уровне приложения: API редактирования/удаления не предоставлять. Для критических операций запись аудита включать в транзакцию или использовать надёжный transactional pattern.

## 4. Валютный справочник

Хранить валюту как ISO 4217 code. Поддерживаемый набор должен быть централизован в конфигурации/справочнике приложения и выдаваться через `GET /api/v1/currencies`. Начальное значение — RUB; в интерфейсе показывать символ и код. Список разрешённых валют можно расширять. Все входные значения проверять на Backend.
Реализованный источник — app/shared/currencies.py: RUB, EUR, USD, названия и символы.
Расширять его вместе с новой миграцией CHECK deals/company_settings; исторические
миграции не импортируют изменяемый allowlist и не редактируются.

## 5. Seed-данные

Первоначальный seed должен идемпотентно создать:

- пять системных этапов сделок с кодами `new`, `negotiation`, `commercial_offer`, `won`, `lost` и указанными в SPECIFICATION русскими названиями;
- единственную запись `company_settings` с `default_currency='RUB'` и требуемыми начальными настройками;
- первого администратора — через безопасную CLI-команду или переменные окружения, не через захардкоженный пароль.

Не создавать заранее общие учётные записи с известным паролем.

## 6. Индексы и ограничения

Минимально предусмотреть индексы:

- `clients(display_name)`, `clients(status)`, `clients(client_type)`, `clients(tax_id)`;
- `contacts(client_id)`;
- `deals(owner_user_id, stage_id)`, `deals(client_id)`, `deals(expected_close_date)`, `deals(created_at)`;
- `deal_stage_history(deal_id, changed_at)`;
- `documents(client_id)`, `documents(deal_id)`, `documents(document_type)`, `documents(invoice_id)`;
- `contracts(client_id)`, `contracts(deal_id)`;
- `contract_invoice_links(invoice_id)`, unique `(contract_id, invoice_id)`;
- `invoices(client_id)`, `invoices(deal_id)`, `invoices(status, due_date)`, unique `invoice_number`;
- `invoice_items(invoice_id, position)`;
- `audit_logs(entity_type, entity_id, created_at)`, `audit_logs(user_id, created_at)`.

Окончательный набор индексов проверять по запросам приложения и `EXPLAIN ANALYZE`; не добавлять индексы без пользы.

## 7. Порядок миграций

Рекомендуемый порядок создания:

1. users;
2. company_settings;
3. clients;
4. contacts;
5. deal_stages;
6. deals;
7. deal_stage_history;
8. invoices;
9. invoice_items;
10. invoice_sequences;
11. documents (с nullable invoice_id после создания invoices, или добавить FK отдельной миграцией);
12. contracts;
13. contract_invoice_links;
14. comments;
15. audit_logs;
16. user_sessions, если используется server-side sessions.

При необходимости циклических FK создавай таблицы сначала без соответствующего FK, затем добавляй constraint отдельной Alembic-операцией.

Миграция 0012 проверяется на пустой цепочке и после 0011, включая downgrade/upgrade
и alembic check. Downgrade удаляет только новые поля настроек/счёта, сохраняет
черновики, связи и default_currency. NULL новых настроек — состояние bootstrap,
не разрешение выставлять счёт без реквизитов.


Dashboard CRM-250—CRM-262 использует SQL-агрегаты существующих clients/deals/
deal_stages/invoices/users. Новых таблиц, столбцов, ограничений и индексов нет,
head остаётся 0012. Суммы вычисляются PostgreSQL NUMERIC SUM по currency;
не приводить агрегат к NUMERIC(15,2): сумма многих записей может превышать
предел одной сущности. Просрочка вычисляется в запросе, не хранится отдельно.

## 10. Производный индекс AI/RAG (миграция 0013)

Head=0013. Исходные файлы по-прежнему в private storage, в БД сохраняется только
производный текст и метаданные, не бинарные файлы.

| Таблица | Поля и ограничения |
|---|---|
| assistant_document_indexes | document_id UUID PK/FK documents.id; status VARCHAR(20) NOT NULL CHECK indexed/partial/empty/failed; indexed_at TIMESTAMPTZ DEFAULT now(); chunk_count INTEGER NOT NULL |
| assistant_document_chunks | id UUID PK; document_id UUID NOT NULL FK assistant_document_indexes.document_id; position INTEGER NOT NULL; locator VARCHAR(200) NOT NULL; content TEXT NOT NULL; search_vector TSVECTOR GENERATED ALWAYS AS to_tsvector('russian'::regconfig,content) STORED; UNIQUE(document_id,position) |

Индексы chunks: document_id B-tree, search_vector GIN ix_assistant_chunks_search.
FK без каскадного удаления. Переподготовка удаляет только старые chunks и атомарно
заменяет производный индекс; Document/файл/финансовые данные не меняются.
Текст не является публичным: поиск JOIN/EXISTS через Document→Deal с текущим scope,
до ранжирования и LIMIT. Смена owner сразу меняет доступ без переноса chunks;
архивные документы исключены из поиска, но производный текст сохраняется.
Производный текст содержит конфиденциальные данные и включается в защиту/backup БД.
Downgrade 0013 удаляет только индексные таблицы; документы/счета сохраняются.
