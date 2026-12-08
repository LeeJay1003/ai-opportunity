"""Fail-closed upload checks; parse untrusted documents in a bounded subprocess."""
import io
import os
import re
import subprocess
import sys
from urllib.parse import urlsplit

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
IMAGE_FORMATS = {"png": "PNG", "jpg": "JPEG", "jpeg": "JPEG", "webp": "WEBP"}
BLOCKED_PDF_KEYS = {
    "/JS", "/JavaScript", "/AA", "/XFA", "/EmbeddedFiles", "/EF",
    "/RichMedia", "/RichMediaContent", "/RichMediaSettings", "/3DD",
}
UNSAFE_PDF = "PDF 含脚本、自动动作或嵌入内容，请导出为普通 PDF 后重新上传"
INVALID_FILE = "文件内容与格式不符、已损坏或无法安全检查，请重新导出后上传"


def validate_upload(content, extension):
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise ValueError("文件为空或超过 50MB 限制")
    try:
        result = subprocess.run(
            [sys.executable, os.path.abspath(__file__), extension], input=content,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=6,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        raise ValueError("文件安全检查未通过，请使用普通文档或联系管理员") from None
    if result.returncode != 0:
        # Only fixed messages leave the worker, never parser details or file contents.
        raise ValueError(UNSAFE_PDF if result.returncode == 2 else INVALID_FILE)


def check_pdf(content):
    import pikepdf

    if not re.match(rb"%PDF-(?:1\.[0-7]|2\.0)[\r\n]", content):
        raise ValueError(INVALID_FILE)
    with pikepdf.Pdf.open(io.BytesIO(content), attempt_recovery=False) as pdf:
        if pdf.is_encrypted:
            raise ValueError(INVALID_FILE)
        # Iterate every object, including compressed object streams and orphan objects.
        pending = [(pdf.trailer, 0)] + [(obj, 0) for obj in pdf.objects]
        seen = set()
        count = 0
        while pending:
            obj, depth = pending.pop()
            count += 1
            if count > 100000 or depth > 128:
                raise ValueError(INVALID_FILE)
            if not isinstance(obj, pikepdf.Object):
                continue
            if obj.is_indirect:
                if obj.objgen in seen:
                    continue
                seen.add(obj.objgen)
            if isinstance(obj, (pikepdf.Dictionary, pikepdf.Stream)):
                keys = set(obj.keys())
                if keys & BLOCKED_PDF_KEYS:
                    raise ValueError(UNSAFE_PDF)
                # A destination array is a harmless initial page/zoom setting.
                if "/OpenAction" in keys and not isinstance(obj["/OpenAction"], pikepdf.Array):
                    raise ValueError(UNSAFE_PDF)
                if "/S" in keys:
                    action = str(obj["/S"])
                    # /S also occurs in non-action dictionaries (e.g. structure tags).
                    if action in {"/JavaScript", "/Launch", "/SubmitForm", "/ImportData",
                                  "/GoToR", "/GoToE", "/Rendition", "/Movie", "/Sound"}:
                        raise ValueError(UNSAFE_PDF)
                    if action == "/URI":
                        uri = str(obj.get("/URI", ""))
                        if urlsplit(uri).scheme.lower() not in {"http", "https", "mailto"}:
                            raise ValueError(UNSAFE_PDF)
                pending.extend((value, depth + 1) for _, value in obj.items())
            elif isinstance(obj, pikepdf.Array):
                pending.extend((value, depth + 1) for value in obj)
        if pdf.get_warnings():
            raise ValueError(INVALID_FILE)


def check_content(content, extension):
    if extension == "pdf":
        check_pdf(content)
    elif extension in IMAGE_FORMATS:
        import warnings
        from PIL import Image

        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(content)) as image:
                if image.format != IMAGE_FORMATS[extension]:
                    raise ValueError(INVALID_FILE)
                image.verify()
    elif extension in {"doc", "xls", "ppt"}:
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise ValueError(INVALID_FILE)
    elif extension in {"docx", "xlsx", "pptx", "zip"}:
        import zipfile

        if not content.startswith(b"PK\x03\x04"):
            raise ValueError(INVALID_FILE)
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            main = {"docx": "word/document.xml", "xlsx": "xl/workbook.xml", "pptx": "ppt/presentation.xml"}.get(extension)
            if main and not {main, "[Content_Types].xml"} <= names:
                raise ValueError(INVALID_FILE)
    else:
        raise ValueError(INVALID_FILE)


if __name__ == "__main__":
    # Limits apply only to the parser child, not to the serving process.
    if sys.platform.startswith("linux"):
        import resource

        resource.setrlimit(resource.RLIMIT_AS, (256 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (4, 4))
    try:
        content = sys.stdin.buffer.read(MAX_UPLOAD_BYTES + 1)
        if not content or len(content) > MAX_UPLOAD_BYTES:
            raise ValueError(INVALID_FILE)
        check_content(content, sys.argv[1])
    except Exception as error:
        sys.exit(2 if isinstance(error, ValueError) and str(error) == UNSAFE_PDF else 1)
