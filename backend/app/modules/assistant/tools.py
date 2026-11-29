"""Explicit read-only tool registry. IDs never bypass existing record policies."""

from uuid import UUID
from app.modules.assistant import schemas, repository as rag_repo
from app.modules.clients import service as clients
from app.modules.clients.schemas import ClientResponse
from app.modules.deals import service as deals
from app.modules.deals.schemas import DealResponse
from app.modules.deals import repository as deal_repo
from app.modules.documents import service as documents
from app.modules.invoices import service as invoices
from app.modules.dashboard import service as dashboard
from app.modules.dashboard import schemas as dashboard_schemas

REGISTRY = {
    "search_clients": (
        schemas.Search,
        "Найти клиентов по имени, компании или реквизитам",
    ),
    "client_summary": (
        schemas.ClientId,
        "Справка: клиент, доступные сделки, счета и документы; явные total и неполнота",
    ),
    "deal_summary": (
        schemas.DealId,
        "Сделка, последние изменения этапов, связанные счета и документы",
    ),
    "invoice_summary": (
        schemas.InvoiceId,
        "Полная карточка счёта для проверки и черновика напоминания об оплате",
    ),
    "search_deals": (
        schemas.Deals,
        "Найти доступные сделки, например выигранные по stage_code=won; выборка до 20",
    ),
    "find_invoices": (
        schemas.Invoices,
        "Доступные счета по статусу/клиенту/сделке, включая overdue; до 20",
    ),
    "analytics": (
        schemas.Analytics,
        "Точные серверные агрегаты за период, валюты раздельно; sales раздел только руководителю",
    ),
    "search_documents": (
        schemas.Documents,
        "RAG: искать текст в подготовленных документах по русским ключевым словам; цитаты и страницы",
    ),
}


def definitions():
    return [
        dict(
            type="function",
            function=dict(
                name=name, description=description, parameters=model.model_json_schema()
            ),
        )
        for name, (model, description) in REGISTRY.items()
    ]


class Tools:
    def __init__(self, db, actor):
        self.db = db
        self.actor = actor
        self.sources = {}
        self.records = set()
        self.warnings = []

    def source(self, kind, record_id, title, locator=None, quote=None, chunk_id=None):
        source_id = f"{kind}:{chunk_id or record_id}"
        path = {
            "client": "clients",
            "deal": "deals",
            "document": "documents",
            "invoice": "invoices",
            "dashboard": "dashboard",
        }[kind]
        self.sources[source_id] = dict(
            id=source_id,
            title=title,
            url=f"/{path}/{record_id}" if kind != "dashboard" else "/dashboard",
            locator=locator,
            quote=quote,
        )
        if kind != "dashboard":
            self.records.add((kind, UUID(str(record_id))))
        return source_id

    def deal(self, id):
        row = deals.get_deal(self.db, id, self.actor)
        dto = DealResponse.model_validate(row).model_dump(mode="json")
        dto.update(
            client_name=row.client.display_name,
            owner_name=row.owner.full_name,
            stage_name=row.stage.name,
        )
        if dto.get("description"):
            dto["description"] = dto["description"][:2000]
        dto["source_id"] = self.source("deal", row.id, row.title)
        return dto

    def invoice(self, id):
        row = invoices.get_invoice(self.db, id, self.actor)
        dto = invoices.response(row)
        dto = {
            k: v
            for k, v in dto.items()
            if k not in ("company_snapshot", "billing_snapshot", "items")
        }
        if dto.get("notes"):
            dto["notes"] = dto["notes"][:2000]
        dto["source_id"] = self.source(
            "invoice", row.id, row.invoice_number or "Черновик счёта"
        )
        return dto

    def invoice_list(self, **filters):
        result = invoices.list_invoices(self.db, self.actor, 1, 20, **filters)
        return dict(
            total=result["total"],
            truncated=result["total"] > len(result["items"]),
            items=[self.invoice(row.id) for row in result["items"]],
        )

    def document_list(self, **filters):
        result = documents.list_documents(self.db, self.actor, 1, 20, **filters)
        return dict(
            total=result["total"],
            truncated=result["total"] > len(result["items"]),
            items=[
                dict(
                    id=str(row.id),
                    title=row.title,
                    source_id=self.source("document", row.id, row.title),
                )
                for row in result["items"]
            ],
        )

    def run(self, name, args):
        db, actor = self.db, self.actor
        if name == "search_clients":
            result = clients.list_clients(db, 1, 20, actor, q=args.q)
            return dict(
                total=result["total"],
                truncated=result["total"] > len(result["items"]),
                items=[
                    dict(
                        id=str(r.id),
                        display_name=r.display_name,
                        source_id=self.source("client", r.id, r.display_name),
                    )
                    for r in result["items"]
                ],
            )
        if name == "client_summary":
            client = clients.get_client(db, args.client_id, actor)
            dto = ClientResponse.model_validate(client).model_dump(mode="json")
            if dto.get("notes"):
                dto["notes"] = dto["notes"][:2000]
            dto["source_id"] = self.source("client", client.id, client.display_name)
            return dict(
                client=dto,
                deals=self.run("search_deals", schemas.Deals(client_id=client.id)),
                invoices=self.invoice_list(client_id=client.id),
                documents=self.document_list(client_id=client.id),
            )
        if name == "deal_summary":
            dto = self.deal(args.deal_id)
            history, total = rag_repo.latest_history(db, args.deal_id)
            return dict(
                deal=dto,
                history=dict(
                    total=total,
                    truncated=total > len(history),
                    items=[
                        dict(
                            changed_at=r.changed_at.isoformat(),
                            previous_stage=(
                                r.previous_stage.name if r.previous_stage else None
                            ),
                            new_stage=r.new_stage.name,
                            reason=r.reason,
                        )
                        for r in history
                    ],
                ),
                invoices=self.invoice_list(deal_id=args.deal_id),
                documents=self.document_list(deal_id=args.deal_id),
            )
        if name == "invoice_summary":
            return self.invoice(args.invoice_id)
        if name == "find_invoices":
            return self.invoice_list(**args.model_dump(exclude_none=True))
        if name == "search_deals":
            stage_id = None
            if args.stage_code:
                stage_id = rag_repo.stage_id(db, args.stage_code)
                if stage_id is None:
                    return dict(items=[], total=0, truncated=False)
            rows, total = deal_repo.list_deals(
                db,
                actor,
                1,
                20,
                q=args.q or None,
                client_id=args.client_id,
                currency=args.currency,
                stage_id=stage_id,
            )
            return dict(
                items=[self.deal(row.id) for row in rows],
                total=total,
                truncated=total > len(rows),
            )
        if name == "analytics":
            filters = dashboard_schemas.DashboardFilters(
                **args.model_dump(exclude={"section"})
            )
            method = getattr(dashboard, args.section)
            value = method(db, actor, filters)
            model = {
                "summary": dashboard_schemas.Summary,
                "stages": dashboard_schemas.Stages,
                "sales": dashboard_schemas.Sales,
                "revenue": dashboard_schemas.Revenue,
            }[args.section]
            from urllib.parse import urlencode
            from hashlib import sha256

            query = urlencode(
                {k: str(v) for k, v in filters.model_dump().items() if v is not None}
            )
            source_id = self.source(
                "dashboard",
                sha256((args.section + query).encode()).hexdigest()[:16],
                "Dashboard",
            )
            self.sources[source_id]["url"] = "/dashboard" + (
                "?" + query if query else ""
            )
            return dict(
                data=model.model_validate(value).model_dump(mode="json"),
                source_id=source_id,
            )
        if name == "search_documents":
            coverage = rag_repo.coverage(db, actor, args.client_id, args.deal_id)
            if coverage["prepared"] < coverage["total"] or coverage["incomplete"]:
                self.warnings.append(
                    "Поиск документов неполный: подготовьте индекс; сканы без текста требуют OCR, который не подключён."
                )
            rows = rag_repo.search(db, actor, **args.model_dump())
            return dict(
                coverage=coverage,
                items=[
                    dict(
                        text=chunk.content,
                        locator=chunk.locator,
                        source_id=self.source(
                            "document",
                            chunk.document_id,
                            title,
                            chunk.locator,
                            chunk.content,
                            chunk.id,
                        ),
                    )
                    for chunk, title in rows
                ],
            )
        raise ValueError("Unknown tool")
