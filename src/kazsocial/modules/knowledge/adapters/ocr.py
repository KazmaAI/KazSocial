"""Text recognition in scans and pictures, Arabic first.

Every class here is a stub until it is wired: each port method raises ``NotWired``
with the class's option id.
"""

from __future__ import annotations

from kazsocial.kernel.context import Context
from kazsocial.kernel.base import Adapter
from kazsocial.modules.knowledge.ports import OcrPort, OcrResult
from kazsocial.modules.models.ports import MediaRef


class TesseractOcr(Adapter, OcrPort):
    """Tesseract OCR. Stub: every method raises NotWired.

    Tesseract 5 with the ara and eng models, in the sandbox.
    """

    option_id = "knowledge.ocr.tesseract"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class PaddleOcr(Adapter, OcrPort):
    """PaddleOCR. Stub: every method raises NotWired.

    PaddleOCR with its Arabic recognition model, in process.
    """

    option_id = "knowledge.ocr.paddle"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class EasyOcr(Adapter, OcrPort):
    """EasyOCR. Stub: every method raises NotWired.

    EasyOCR with the Arabic and English readers, in process.
    """

    option_id = "knowledge.ocr.easyocr"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class AzureReadOcr(Adapter, OcrPort):
    """Azure AI Document Intelligence Read. Stub: every method raises NotWired.

    The prebuilt-read model (Arabic supported).
    """

    option_id = "knowledge.ocr.azure"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class GoogleVisionOcr(Adapter, OcrPort):
    """Google Cloud Vision OCR. Stub: every method raises NotWired.

    Cloud Vision document text detection (Arabic supported).
    """

    option_id = "knowledge.ocr.google"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class AwsTextractOcr(Adapter, OcrPort):
    """Amazon Textract. Stub: every method raises NotWired.

    Amazon Textract DetectDocumentText; check its Arabic support before choosing it.
    """

    option_id = "knowledge.ocr.aws_textract"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class MistralOcr(Adapter, OcrPort):
    """Mistral OCR. Stub: every method raises NotWired.

    The Mistral OCR API (Markdown output, Arabic supported).
    """

    option_id = "knowledge.ocr.mistral"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()


class ModelOcr(Adapter, OcrPort):
    """Text recognition by a vision model. Stub: every method raises NotWired.

    The tenant's OCR route (a ChatModelPort with image input, given by wiring).
    """

    option_id = "knowledge.ocr.model"

    async def recognise_text(self, ctx: Context, source: MediaRef, languages: tuple[str, ...]) -> OcrResult:
        self._not_wired()
