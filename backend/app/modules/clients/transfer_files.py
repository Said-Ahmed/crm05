"""Bounded, in-memory client CSV/XLSX codec."""

import csv
import io
from pathlib import PurePath
from zipfile import BadZipFile, ZipFile
from xml.etree.ElementTree import ParseError
from zlib import error as ZlibError
from defusedxml.common import DefusedXmlException
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from app.core.exceptions import DomainError
from app.modules.clients.schemas import ClientFields

COLUMNS = ("client_type", "display_name", *ClientFields.model_fields, "status")
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
csv.field_size_limit(20 * 1024 * 1024)


def invalid(message):
    return DomainError("INVALID_IMPORT_FILE", message, 400)


def read_rows(data, filename, content_type, limit):
    suffix = PurePath(filename or "").suffix.lower()
    if suffix == ".csv":
        if content_type not in (
            "text/csv",
            "application/csv",
            "text/plain",
            "application/vnd.ms-excel",
        ):
            raise invalid("Неверный MIME CSV")
        try:
            text = data.decode("utf-8-sig")
            if "\x00" in text:
                raise invalid("CSV содержит бинарные данные")
            dialect = csv.excel
            if ";" in text.partition("\n")[0] and "," not in text.partition("\n")[0]:
                dialect = csv.excel()
                dialect.delimiter = ";"
            iterator = csv.reader(
                io.StringIO(text, newline=""), dialect=dialect, strict=True
            )
            return bounded_rows(iterator, limit)
        except (UnicodeDecodeError, csv.Error) as exc:
            raise invalid(
                "Некорректный CSV: требуется UTF-8 и разделитель запятая или точка с запятой"
            ) from exc
    if suffix != ".xlsx" or content_type != XLSX_MIME:
        raise invalid("Разрешены только CSV и XLSX с корректным MIME")
    try:
        with ZipFile(io.BytesIO(data)) as archive:
            info = archive.infolist()
            if (
                len(info) > 1000
                or sum(item.file_size for item in info) > 20 * 1024 * 1024
            ):
                raise invalid("Превышен допустимый распакованный размер XLSX")
            if any(
                "vbaproject" in item.filename.lower()
                or "externallinks/" in item.filename.lower()
                for item in info
            ):
                raise invalid("Макросы и внешние ссылки не поддерживаются")
        workbook = load_workbook(
            io.BytesIO(data), read_only=True, data_only=False, keep_links=False
        )
        try:
            if len(workbook.worksheets) != 1:
                raise invalid("XLSX должен содержать один лист")
            sheet = workbook.worksheets[0]
            # Do not trust dimension metadata in uploaded files.
            sheet.reset_dimensions()

            def values():
                for row in sheet.iter_rows():
                    if any(cell.data_type == "f" for cell in row):
                        raise invalid("Формулы в XLSX не поддерживаются")
                    yield [cell.value for cell in row]

            return bounded_rows(values(), limit)
        finally:
            workbook.close()
    except (
        BadZipFile,
        InvalidFileException,
        KeyError,
        ValueError,
        TypeError,
        IndexError,
        OverflowError,
        OSError,
        ParseError,
        EOFError,
        DefusedXmlException,
        ZlibError,
    ) as exc:
        raise invalid("Некорректный XLSX") from exc


def bounded_rows(iterator, limit):
    try:
        header = next(iterator)
    except StopIteration:
        raise invalid("Файл пуст")
    header = [str(value).strip() if value is not None else "" for value in header]
    if (
        not header
        or len(header) != len(set(header))
        or any(name not in COLUMNS for name in header)
    ):
        raise invalid("Заголовки должны быть уникальными именами полей клиента")
    if not {"client_type", "display_name"} <= set(header):
        raise invalid("Обязательные колонки: client_type, display_name")
    rows = []
    for number, values in enumerate(iterator, start=2):
        if number > limit + 1:
            raise invalid("Превышено максимальное число строк импорта")
        if len(values) > len(header):
            raise invalid(f"Строка {number}: больше значений, чем колонок")
        if not any(value is not None and str(value).strip() for value in values):
            continue
        values = list(values) + [None] * (len(header) - len(values))
        # Text columns preserve leading zeros in CSV; XLSX identifiers should be text cells.
        row = {
            name: (str(value) if value is not None else None)
            for name, value in zip(header, values)
        }
        row = {
            name: value
            for name, value in row.items()
            if value is not None and value.strip() != ""
        }
        rows.append((number, row))
    if not rows:
        raise invalid("Нет строк данных")
    return rows


def csv_safe(value):
    if value is None:
        return ""
    value = str(value)
    if value.lstrip().startswith(
        ("=", "+", "-", "@", "\t", "\r", "\n")
    ) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


def write_export(rows, file_format):
    if file_format == "csv":
        output = io.StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow([csv_safe(getattr(row, name)) for name in COLUMNS])
        return output.getvalue().encode("utf-8-sig"), "text/csv; charset=utf-8"
    for row in rows:
        for name in COLUMNS:
            value = getattr(row, name)
            if isinstance(value, str) and (
                len(value) > 32767 or ILLEGAL_CHARACTERS_RE.search(value)
            ):
                raise DomainError(
                    "INVALID_EXPORT_VALUE",
                    "Поле нельзя представить в XLSX; используйте CSV",
                    400,
                )
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Clients")
    sheet.append(list(COLUMNS))
    from openpyxl.cell import WriteOnlyCell

    for row in rows:
        cells = []
        for name in COLUMNS:
            value = getattr(row, name)
            cell = WriteOnlyCell(sheet, value=value)
            if value is not None:
                cell.data_type = "s"
            cells.append(cell)
        sheet.append(cells)
    output = io.BytesIO()
    workbook.save(output)
    workbook.close()
    return output.getvalue(), XLSX_MIME
