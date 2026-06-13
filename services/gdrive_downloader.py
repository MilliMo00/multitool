import os
import re
import asyncio
import logging
from pathlib import Path

log = logging.getLogger(__name__)

_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
    "Referer": "https://drive.google.com/",
}

_ID_PATTERNS = [
    r"/file/d/([a-zA-Z0-9_-]+)",
    r"id=([a-zA-Z0-9_-]+)",
    r"/document/d/([a-zA-Z0-9_-]+)",
    r"/spreadsheets/d/([a-zA-Z0-9_-]+)",
    r"/presentation/d/([a-zA-Z0-9_-]+)",
]

_DOC_EXPORT = {
    "/document/d/":     "https://docs.google.com/document/d/{id}/export?format=pdf",
    "/spreadsheets/d/": "https://docs.google.com/spreadsheets/d/{id}/export?format=pdf",
    "/presentation/d/": "https://docs.google.com/presentation/d/{id}/export/pdf",
}

_2GB = 2 * 1024 ** 3
_MIN_PDF = 1024  # 1 KB — a valid PDF is at least this big


def extract_file_id(url: str) -> tuple[str | None, str | None]:
    """Return (file_id, export_url_or_None)."""
    # Check for Google Docs/Sheets/Slides first — they use a dedicated export endpoint
    for fragment, tmpl in _DOC_EXPORT.items():
        m = re.search(r"/([a-zA-Z0-9_-]+)(?:/edit|/view|$)", url)
        if fragment in url and m:
            fid = m.group(1)
            return fid, tmpl.format(id=fid)

    for pat in _ID_PATTERNS:
        m = re.search(pat, url)
        if m:
            return m.group(1), None

    return None, None


def _is_valid_pdf(path: str) -> bool:
    if not os.path.exists(path):
        return False
    if os.path.getsize(path) < _MIN_PDF:
        return False
    try:
        with open(path, "rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


# ── Method 1: gdown ─────────────────────────────────────────────────────────

def _try_gdown(file_id: str, out: str) -> bool:
    try:
        import gdown  # type: ignore
        result = gdown.download(
            f"https://drive.google.com/uc?id={file_id}",
            out,
            quiet=True,
            fuzzy=True,
        )
        return bool(result) and _is_valid_pdf(out)
    except Exception as exc:
        log.debug("gdown failed: %s", exc)
        return False


# ── Method 2: requests session ───────────────────────────────────────────────

def _try_requests(file_id: str, out: str) -> bool:
    try:
        import requests  # type: ignore

        session = requests.Session()
        url = f"https://drive.google.com/uc?export=download&id={file_id}"
        resp = session.get(url, headers=_HEADERS, stream=True, timeout=60)

        # Handle virus-scan confirm page
        if "confirm=" in resp.text or "confirm=" in resp.url:
            m = re.search(r"confirm=([0-9A-Za-z_]+)", resp.text + resp.url)
            if m:
                url = (
                    f"https://drive.google.com/uc?export=download"
                    f"&confirm={m.group(1)}&id={file_id}"
                )
                resp = session.get(url, headers=_HEADERS, stream=True, timeout=120)

        if resp.status_code != 200:
            return False

        with open(out, "wb") as f:
            for chunk in resp.iter_content(8192):
                f.write(chunk)

        return _is_valid_pdf(out)
    except Exception as exc:
        log.debug("requests method failed: %s", exc)
        return False


# ── Method 3: page-by-page viewer → PNG → PDF ───────────────────────────────

def _try_page_render(file_id: str, out: str) -> bool:
    try:
        import requests  # type: ignore
        from PIL import Image  # type: ignore
        import io

        session = requests.Session()
        view_url = f"https://drive.google.com/file/d/{file_id}/view?usp=sharing"
        resp = session.get(view_url, headers=_HEADERS, timeout=30)

        m = re.search(r'"numPages"[:\s]+(\d+)', resp.text)
        if not m:
            m = re.search(r'data-page-count="(\d+)"', resp.text)
        if not m:
            return False

        num_pages = int(m.group(1))
        if num_pages == 0:
            return False

        images: list[Image.Image] = []
        for page in range(1, num_pages + 1):
            page_url = (
                f"https://docs.google.com/viewer"
                f"?url=https://drive.google.com/file/d/{file_id}/view"
                f"&page={page}&embedded=true"
            )
            pr = session.get(page_url, headers=_HEADERS, timeout=30)
            img_m = re.search(
                r'(https://[^"\']+\.png[^"\']*)', pr.text
            )
            if not img_m:
                continue
            ir = session.get(img_m.group(1), headers=_HEADERS, timeout=30)
            if ir.status_code == 200:
                images.append(Image.open(io.BytesIO(ir.content)).convert("RGB"))

        if not images:
            return False

        images[0].save(out, save_all=True, append_images=images[1:])
        return _is_valid_pdf(out)
    except Exception as exc:
        log.debug("page-render method failed: %s", exc)
        return False


# ── Method 4: Selenium headless CDP print-to-PDF ────────────────────────────

def _try_selenium(file_id: str, out: str) -> bool:
    try:
        import base64
        import json
        from selenium import webdriver  # type: ignore
        from selenium.webdriver.chrome.options import Options  # type: ignore
        from selenium.webdriver.chrome.service import Service  # type: ignore
        from selenium.webdriver.support.ui import WebDriverWait  # type: ignore
        from selenium.webdriver.support import expected_conditions as EC  # type: ignore
        from selenium.webdriver.common.by import By  # type: ignore
        from webdriver_manager.chrome import ChromeDriverManager  # type: ignore

        options = Options()
        options.add_argument("--headless")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")

        settings = {
            "recentDestinations": [{"id": "Save as PDF", "origin": "local"}],
            "selectedDestinationId": "Save as PDF",
            "version": 2,
        }
        options.add_experimental_option(
            "prefs",
            {
                "printing.print_preview_sticky_settings.appState": json.dumps(settings),
            },
        )
        options.add_argument("--kiosk-printing")

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=options)
        try:
            driver.get(f"https://drive.google.com/file/d/{file_id}/view")
            WebDriverWait(driver, 15).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            pdf_data = driver.execute_cdp_cmd(
                "Page.printToPDF",
                {"printBackground": True, "paperWidth": 8.27, "paperHeight": 11.69},
            )
            with open(out, "wb") as f:
                f.write(base64.b64decode(pdf_data["data"]))
        finally:
            driver.quit()

        return _is_valid_pdf(out)
    except Exception as exc:
        log.debug("selenium method failed: %s", exc)
        return False


# ── Public async entry point ─────────────────────────────────────────────────

async def download_gdrive_pdf(
    url: str,
    tmp_dir: str | Path,
    user_id: int,
) -> tuple[str, str | None]:
    """
    Returns (status, path_or_None).

    status values:
      "bad_url"     — could not extract file ID
      "ok"          — downloaded successfully, path is set
      "all_failed"  — every method failed
    """
    file_id, export_url = extract_file_id(url)
    if not file_id:
        return "bad_url", None

    out = str(Path(tmp_dir) / f"gdrive_{file_id}.pdf")

    # If it's a Google Docs/Sheets/Slides — use direct export URL via requests
    if export_url:
        def _export() -> bool:
            try:
                import requests  # type: ignore
                resp = requests.get(export_url, headers=_HEADERS, stream=True, timeout=120)
                if resp.status_code != 200:
                    return False
                with open(out, "wb") as f:
                    for chunk in resp.iter_content(8192):
                        f.write(chunk)
                return _is_valid_pdf(out)
            except Exception as exc:
                log.debug("export url failed: %s", exc)
                return False

        ok = await asyncio.to_thread(_export)
        if ok:
            return "ok", out

    methods = [
        ("gdown",       lambda: _try_gdown(file_id, out)),
        ("requests",    lambda: _try_requests(file_id, out)),
        ("page-render", lambda: _try_page_render(file_id, out)),
        ("selenium",    lambda: _try_selenium(file_id, out)),
    ]

    for name, fn in methods:
        log.info("gdrive [%s] trying method=%s", file_id, name)
        ok = await asyncio.to_thread(fn)
        if ok:
            log.info("gdrive [%s] success via %s", file_id, name)
            return "ok", out

    return "all_failed", None


def get_file_size_mb(path: str) -> float:
    return os.path.getsize(path) / (1024 * 1024)
