"""
Chức năng: Đọc file CV dạng PDF, trích xuất:
  - Tên ứng viên (heuristic từ 5 dòng đầu)
  - Danh sách GitHub repo URL (2 layer: regex text + URI annotation)
"""

import io
import re
import logging
from typing import Optional

from pypdf import PdfReader
from pypdf.errors import PdfReadError

from engine.contracts import CVExtractData, GitHubRepoItem

logger = logging.getLogger("ai-engine.cv_extractor")

# Regex khớp URL GitHub dạng https://github.com/owner/repo
GITHUB_URL_PATTERN = re.compile(
    r'https?://github\.com/([a-zA-Z0-9_-]+)/([a-zA-Z0-9_.\-]+)'
)

class InvalidCvPdf(ValueError):
    """The uploaded file cannot be opened as a PDF."""


def extract_cv_info(pdf_bytes: bytes) -> CVExtractData:
    """
    Hàm chính: nhận bytes của file PDF, trả về CVExtractData.
    Gọi nội bộ _extract_text(), _find_github_in_text(), _find_github_in_annotations()
    """
    try:
        reader = PdfReader(io.BytesIO(pdf_bytes))
        # PdfReader loads the page tree lazily.
        pages = list(reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError) as exc:
        raise InvalidCvPdf(
            "Không thể đọc tệp PDF. Tệp có thể bị hỏng hoặc được bảo vệ bằng mật khẩu."
        ) from exc

    full_text = _extract_text(pages)
    candidate_name = _guess_candidate_name(full_text)

    # Layer 1: tìm GitHub URL trong text thô
    repos_from_text = _find_github_in_text(full_text)

    # Layer 2: tìm GitHub URL trong link ẩn (annotation)
    repos_from_annotation = _find_github_in_annotations(pages)

    # Gom lại, ưu tiên annotation nếu URL trùng
    all_repos = _merge_repos(repos_from_text, repos_from_annotation)

    logger.info(f"CV: candidate='{candidate_name}', repos={len(all_repos)}")
    return CVExtractData(candidate_name=candidate_name, github_repos=all_repos)


def _extract_text(pages) -> str:
    """Ghép text từ tất cả các trang PDF thành 1 chuỗi."""
    pages_text = []
    for page in pages:
        try:
            pages_text.append(page.extract_text() or "")
        except Exception:
            pages_text.append("")
    return "\n".join(pages_text)


def _guess_candidate_name(full_text: str) -> Optional[str]:
    """
    Heuristic: tên ứng viên thường nằm trong 5 dòng đầu CV.
    Lấy dòng đầu tiên có 2-5 từ, không phải email/URL/số điện thoại.
    """
    lines = [l.strip() for l in full_text.splitlines() if l.strip()]
    for line in lines[:5]:
        words = line.split()
        # Tên người: 2-5 từ, không chứa @, /, số điện thoại dài
        if 2 <= len(words) <= 5 and "@" not in line and "/" not in line and not re.search(r'\d{5,}', line):
            return line
    return None


def _repo_from_match(match, source: str) -> GitHubRepoItem:
    owner, repo_name = match.groups()
    repo_name = repo_name.rstrip(".").removesuffix(".git")
    return GitHubRepoItem(
        url=f"https://github.com/{owner}/{repo_name}", owner=owner, repo_name=repo_name, source=source
    )


def _find_github_in_text(full_text: str) -> list[GitHubRepoItem]:
    """Layer 1: Regex tìm GitHub URL xuất hiện trực tiếp trong text PDF."""
    repos = []
    seen_urls = set()
    for match in GITHUB_URL_PATTERN.finditer(full_text):
        repo = _repo_from_match(match, "text")
        if repo.url not in seen_urls:
            seen_urls.add(repo.url)
            repos.append(repo)
    return repos


def _find_github_in_annotations(pages) -> list[GitHubRepoItem]:
    """
    Layer 2: Quét URI annotation ẩn trong từng page của PDF.
    Nhiều CV xuất từ Canva/Notion ẩn hyperlink vào ký tự thường.
    """
    repos = []
    seen_urls = set()
    for page in pages:
        try:
            annots = page.get("/Annots")
            if not annots:
                continue
            for annot in annots:
                obj = annot.get_object()
                subtype = obj.get("/Subtype")
                if subtype != "/Link":
                    continue
                action = obj.get("/A")
                if not action:
                    continue
                uri = action.get("/URI")
                if not uri:
                    continue
                match = GITHUB_URL_PATTERN.match(str(uri))
                if not match:
                    continue
                repo = _repo_from_match(match, "annotation")
                if repo.url not in seen_urls:
                    seen_urls.add(repo.url)
                    repos.append(repo)
        except Exception as e:
            logger.debug(f"Lỗi đọc annotation trang PDF: {e}")
    return repos


def _merge_repos(text_repos: list, annot_repos: list) -> list[GitHubRepoItem]:
    """
    Gom 2 danh sách lại, bỏ trùng URL.
    annotation ưu tiên hơn text (vì chắc chắn là link thật).
    """
    seen_urls = set()
    result = []
    for repo in annot_repos + text_repos:   # annotation trước
        if repo.url not in seen_urls:
            seen_urls.add(repo.url)
            result.append(repo)
    return result
