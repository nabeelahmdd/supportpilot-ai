from langchain_core.documents import Document

MAX_BYTES = 65536


def load_text(data: bytes, *, source_id: str, mime: str) -> Document:
    if mime != "text/plain" or len(data) > MAX_BYTES:
        raise ValueError("Expected plain text up to 64 KiB")
    try:
        text = data.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeDecodeError:
        raise ValueError("Invalid UTF-8 document") from None
    if not text.strip() or any(not c.isprintable() and c not in "\n\t" for c in text):
        raise ValueError("Expected nonempty UTF-8 text")
    return Document(page_content=text, metadata={"source_id": source_id, "page": None})
