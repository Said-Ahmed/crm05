"""Bounded text extraction in a killable child; no macros, formula evaluation or OCR."""

from io import BytesIO
from zipfile import ZipFile, BadZipFile
import multiprocessing
import sys
from defusedxml import ElementTree as XML
from defusedxml.common import DefusedXmlException
from pypdf import PdfReader
from pypdf.errors import PdfReadError
from openpyxl import load_workbook

MAX_TEXT = 180000
MAX_UNITS = 400


def extract(content, mime):
    units = []
    partial = False
    size = 0

    def add(locator, text):
        nonlocal size, partial
        text = text.replace("\x00", "").strip()
        if size + len(text) > MAX_TEXT:
            text = text[: MAX_TEXT - size]
            partial = True
        if text:
            units.append((locator, text))
            size += len(text)
        return size < MAX_TEXT

    if mime == "application/pdf":
        reader = PdfReader(BytesIO(content))
        partial = len(reader.pages) > MAX_UNITS
        for i, page in enumerate(reader.pages[:MAX_UNITS], 1):
            if not add(f"Страница {i}", page.extract_text() or ""):
                break
    elif "wordprocessingml" in mime:
        with ZipFile(BytesIO(content)) as archive:
            root = XML.fromstring(archive.read("word/document.xml"))
        paragraphs = root.findall(
            ".//{http://schemas.openxmlformats.org/wordprocessingml/2006/main}p"
        )
        partial = len(paragraphs) > MAX_UNITS
        for i, p in enumerate(paragraphs[:MAX_UNITS], 1):
            if not add(f"Абзац {i}", "".join(p.itertext())):
                break
    elif "spreadsheetml" in mime:
        workbook = load_workbook(
            BytesIO(content), read_only=True, data_only=False, keep_links=False
        )
        try:
            count = 0
            for sheet in workbook:
                for i, row in enumerate(sheet.iter_rows(values_only=True), 1):
                    count += 1
                    if count > MAX_UNITS:
                        partial = True
                        break
                    if not add(
                        f"Лист {sheet.title[:100]}, строка {i}",
                        " | ".join(str(v) for v in row if v is not None),
                    ):
                        break
                if partial:
                    break
        finally:
            workbook.close()
    else:
        raise ValueError("Unsupported type")
    chunks = []
    for locator, text in units:
        for start in range(0, len(text), 1400):
            chunks.append((locator, text[start : start + 1600]))
    return chunks, partial


def worker(sender, content, mime):
    try:
        import resource

        resource.setrlimit(resource.RLIMIT_CPU, (12, 12))
        if sys.platform == "linux":
            resource.setrlimit(
                resource.RLIMIT_AS, (1024 * 1024 * 1024, 1024 * 1024 * 1024)
            )
        sender.send(("ok", extract(content, mime)))
    except (
        MemoryError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        BadZipFile,
        PdfReadError,
        XML.ParseError,
        DefusedXmlException,
    ):
        sender.send(("failed", None))
    finally:
        sender.close()


def extract_bounded(content, mime):
    context = multiprocessing.get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(target=worker, args=(sender, content, mime), daemon=True)
    process.start()
    sender.close()
    try:
        if not receiver.poll(15):
            return "failed", None
        try:
            return receiver.recv()
        except EOFError:
            return "failed", None
    finally:
        receiver.close()
        if process.is_alive():
            process.terminate()
        process.join(timeout=2)
        if process.is_alive():
            process.kill()
            process.join()
