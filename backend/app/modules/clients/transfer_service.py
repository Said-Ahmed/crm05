from pydantic import ValidationError
from app.core.exceptions import DomainError
from app.core.permissions import check_roles
from app.modules.clients import repository as repo
from app.modules.clients.models import Client
from datetime import datetime, timezone
from app.modules.clients.schemas import ClientImportRow
from app.modules.clients.service import snapshot
from app.modules.clients.transfer_files import read_rows, write_export
from app.modules.clients.duplicate_rules import normalize_duplicate_value
from app.modules.users.models import Role


def import_clients(
    db,
    actor,
    data,
    filename,
    content_type,
    settings,
    dry_run=True,
    allow_duplicates=False,
):
    check_roles(actor, Role.ADMIN, Role.MANAGER)
    if len(data) > settings.max_upload_size_bytes:
        raise DomainError("UPLOAD_TOO_LARGE", "Превышен размер файла", 413)
    raw_rows = read_rows(
        data, filename, content_type, settings.client_transfer_max_rows
    )
    errors, warnings, parsed = [], [], []
    seen = {}
    for number, fields in raw_rows:
        try:
            payload = ClientImportRow.model_validate(fields)
        except ValidationError as exc:
            messages = {
                "missing": "Обязательное поле",
                "enum": "Недопустимое значение",
                "literal_error": "Недопустимое значение",
                "string_too_short": "Слишком короткая строка",
                "string_too_long": "Слишком длинная строка",
            }
            errors.extend(
                {
                    "row": number,
                    "field": ".".join(map(str, item["loc"])),
                    "message": messages.get(item["type"], "Некорректное значение"),
                }
                for item in exc.errors()
            )
            continue
        values = payload.model_dump(mode="json")
        match_fields = {
            name: values.get(name)
            for name in ("display_name", "email", "phone", "tax_id")
        }
        existing = repo.duplicate_matches(db, match_fields)
        previous_rows = set()
        for name, value in match_fields.items():
            normalized = normalize_duplicate_value(name, value)
            if normalized:
                previous_rows.update(seen.get((name, normalized), ()))
                seen.setdefault((name, normalized), []).append(number)
        if existing["total"] or previous_rows:
            warnings.append(
                {
                    "row": number,
                    "existing": existing,
                    "file_rows": sorted(previous_rows),
                }
            )
        parsed.append((number, payload))
    can_import = not errors and (not warnings or allow_duplicates)
    report = dict(
        dry_run=dry_run,
        total_rows=len(raw_rows),
        valid_rows=len(parsed),
        imported_count=0,
        can_import=can_import,
        requires_duplicate_confirmation=bool(warnings and not allow_duplicates),
        errors=errors,
        warnings=warnings,
    )
    if dry_run or not can_import:
        return report
    # Single commit for the batch and its per-client audit; no merging or updates.
    for _, payload in parsed:
        client = Client(**payload.model_dump(mode="json"), created_by=actor.id)
        if client.status == "archived":
            client.archived_at = datetime.now(timezone.utc)
        repo.add_client(db, client)
        repo.add_audit(db, actor.id, "client.created", client.id, new=snapshot(client))
    db.commit()
    report["imported_count"] = len(parsed)
    return report


def export_clients(db, actor, settings, file_format, **filters):
    check_roles(actor, *Role)
    rows, total = repo.list_clients(
        db, 1, settings.client_transfer_max_rows + 1, **filters
    )
    if total > settings.client_transfer_max_rows:
        raise DomainError(
            "EXPORT_TOO_LARGE", "Сузьте фильтры экспорта: слишком много строк", 400
        )
    return write_export(rows, file_format)
