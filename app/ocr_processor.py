"""OCR 图片文字识别模块"""
import base64
import io
import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)

# Set model storage directory so EasyOCR uses our local models
_OCR_MODEL_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.easyocr_model')
os.environ.setdefault('EASYOCR_MODULE_PATH', _OCR_MODEL_DIR)

# 尝试导入 easyocr（轻量级，支持中英文）
_ocr_reader = None

def _get_reader():
    global _ocr_reader
    if _ocr_reader is None:
        try:
            # Ensure model path is set before importing easyocr
            _ocr_model_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '.easyocr_model')
            os.environ.setdefault('EASYOCR_MODULE_PATH', _ocr_model_path)

            import easyocr
            logger.info('\u6b63\u5728\u521d\u59cb\u5316 EasyOCR \u5f15\u64ce\uff08\u4e2d\u82f1\u6587\uff09...')
            _ocr_reader = easyocr.Reader(['ch_sim', 'en'], gpu=False)
            logger.info('EasyOCR \u521d\u59cb\u5316\u5b8c\u6210')
        except ImportError:
            logger.warning('easyocr \u672a\u5b89\u88c5\uff0cOCR \u529f\u80fd\u4e0d\u53ef\u7528\u3002')
            _ocr_reader = False
        except Exception as e:
            logger.error(f'EasyOCR \u521d\u59cb\u5316\u5931\u8d25: {e}')
            _ocr_reader = False
    return _ocr_reader if _ocr_reader is not False else None


def ocr_image_from_base64(image_base64: str) -> str:
    """对 base64 编码的图片进行 OCR 文字识别"""
    reader = _get_reader()
    if reader is None:
        return "[OCR 引擎未安装，无法识别图片文字]"

    try:
        image_bytes = base64.b64decode(image_base64)
        results = reader.readtext(image_bytes)
        text_lines = [item[1] for item in results]
        return "\n".join(text_lines)
    except Exception as e:
        logger.exception("OCR 识别失败")
        return f"[OCR 识别出错: {e}]"


def ocr_image_from_file(file_path: str) -> str:
    """对图片文件进行 OCR 文字识别"""
    reader = _get_reader()
    if reader is None:
        return "[OCR 引擎未安装，无法识别图片文字]"

    try:
        results = reader.readtext(file_path)
        text_lines = [item[1] for item in results]
        return "\n".join(text_lines)
    except Exception as e:
        logger.exception("OCR 识别失败")
        return f"[OCR 识别出错: {e}]"
