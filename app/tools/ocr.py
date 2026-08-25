from app.ocr_processor import ocr_image_from_base64


def run_ocr(image_base64: str) -> dict:
    try:
        text = ocr_image_from_base64(image_base64)
        if text.startswith("[OCR"):
            return {"ok": False, "text": "", "error": text}
        return {"ok": True, "text": text, "error": ""}
    except Exception as exc:
        return {"ok": False, "text": "", "error": str(exc)}
