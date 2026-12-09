"""Extract text from bounded, non-executable JD uploads."""

from io import BytesIO
from pathlib import PurePath
import unicodedata
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from pypdf import PdfReader
from pypdf.errors import PyPdfError

MAX_DOCUMENT_BYTES = 5 * 1024 * 1024
WORD_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def document_text(filename, data):
    if not data or len(data) > MAX_DOCUMENT_BYTES:
        raise ValueError("Tệp JD phải có nội dung và tối đa 5 MB.")
    suffix = PurePath(filename).suffix.lower()
    try:
        if suffix in {".txt", ".md"}:
            text = data.decode("utf-8-sig")
        elif suffix == ".pdf":
            reader = PdfReader(BytesIO(data))
            if reader.is_encrypted or len(reader.pages) > 100:
                raise ValueError("PDF có mật khẩu hoặc vượt giới hạn 100 trang.")
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        elif suffix == ".docx":
            with ZipFile(BytesIO(data)) as archive:
                info = archive.getinfo("word/document.xml")
                if info.file_size > MAX_DOCUMENT_BYTES:
                    raise ValueError("Nội dung DOCX sau giải nén vượt quá 5 MB.")
                xml = archive.read(info)
                if b"<!doctype" in xml.lower().replace(b"\x00", b""):
                    raise ValueError("DOCX chứa khai báo XML không được hỗ trợ.")
                root = ElementTree.fromstring(xml)
            text = "\n".join("".join(node.text or "" for node in paragraph.iter(WORD_NS + "t"))
                             for paragraph in root.iter(WORD_NS + "p"))
        else:
            raise ValueError("Chọn tệp TXT, Markdown, PDF hoặc DOCX.")
    except (BadZipFile, KeyError, ElementTree.ParseError, PyPdfError, UnicodeDecodeError) as exc:
        raise ValueError("Không đọc được tài liệu. Hãy dán nội dung JD trực tiếp.") from exc
    text = unicodedata.normalize("NFC", text).strip()
    if not text or len(text.encode("utf-8")) > MAX_DOCUMENT_BYTES:
        raise ValueError("Không tìm thấy văn bản hợp lệ. Với tài liệu scan, hãy nhập JD trực tiếp.")
    return text
