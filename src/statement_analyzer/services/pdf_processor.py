import base64

import fitz

from statement_analyzer.config import settings

PDF_MAGIC = b"%PDF"
RENDER_DPI = 150


class PDFValidationError(ValueError):
    pass


def validate_pdf(content: bytes, content_type: str | None = None) -> None:
    if len(content) > settings.max_upload_size_bytes:
        raise PDFValidationError(
            f"File exceeds maximum size of {settings.max_upload_size_mb} MB"
        )

    if not content.startswith(PDF_MAGIC):
        raise PDFValidationError("File is not a valid PDF")

    if content_type and content_type not in ("application/pdf", "application/octet-stream"):
        raise PDFValidationError(f"Invalid content type: {content_type}")


def pdf_to_page_images(content: bytes) -> list[bytes]:
    validate_pdf(content)

    doc = fitz.open(stream=content, filetype="pdf")
    try:
        page_count = doc.page_count
        if page_count > settings.max_pdf_pages:
            raise PDFValidationError(
                f"PDF has {page_count} pages, maximum allowed is {settings.max_pdf_pages}"
            )

        images: list[bytes] = []
        zoom = RENDER_DPI / 72
        matrix = fitz.Matrix(zoom, zoom)

        for page in doc:
            pixmap = page.get_pixmap(matrix=matrix)
            images.append(pixmap.tobytes("png"))

        return images
    finally:
        doc.close()


def images_to_base64(images: list[bytes]) -> list[str]:
    return [base64.b64encode(img).decode("utf-8") for img in images]
