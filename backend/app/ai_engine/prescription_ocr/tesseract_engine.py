"""Printed-document OCR using the locally installed Tesseract executable."""

from __future__ import annotations

import shutil
import subprocess
from io import BytesIO

from app.ai_engine.prescription_ocr.trocr_engine import OCRTextResult, TrocrEngine

SUPPORTED_LANGUAGES = {"eng", "fra", "eng+fra"}
TESSERACT_TIMEOUT_SECONDS = 45


class TesseractEngineUnavailableError(Exception):
    """The Tesseract binary cannot be found or queried."""


class TesseractLanguageDataUnavailableError(Exception):
    """The selected Tesseract trained data is not installed."""


class TesseractUnsupportedLanguageError(Exception):
    """The requested language is not supported by this application."""


class TesseractInferenceError(Exception):
    """Tesseract failed to recognize the supplied image."""


class TesseractEngine:
    """Run Tesseract for printed text without downloading language data."""

    @staticmethod
    def _executable() -> str:
        executable = shutil.which("tesseract")
        if executable is None:
            raise TesseractEngineUnavailableError("Tesseract is not installed")
        return executable

    @classmethod
    def installed_languages(cls) -> set[str]:
        """Read installed language codes from the local executable."""
        executable = cls._executable()
        try:
            result = subprocess.run(
                [executable, "--list-langs"],
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise TesseractEngineUnavailableError("Tesseract could not be queried") from None
        if result.returncode != 0:
            raise TesseractEngineUnavailableError("Tesseract could not be queried")
        lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
        return {line for line in lines if not line.startswith("List of available languages")}

    @classmethod
    def check_available(cls, language: str = "eng+fra") -> None:
        """Fail clearly when the binary or requested trained data is unavailable."""
        if language not in SUPPORTED_LANGUAGES:
            raise TesseractUnsupportedLanguageError("Supported OCR languages are English and French")
        installed = cls.installed_languages()
        required = set(language.split("+"))
        missing = required - installed
        if missing:
            raise TesseractLanguageDataUnavailableError(
                "Required Tesseract language data is not installed"
            )

    @classmethod
    def extract_text_with_metadata(
        cls,
        content: bytes,
        *,
        language: str = "eng+fra",
        expected_media_type: str | None = None,
    ) -> OCRTextResult:
        """OCR a validated printed page and retain recognized line breaks."""
        cls.check_available(language)
        image = TrocrEngine._enhance(TrocrEngine._decode_image(content, expected_media_type))
        encoded = BytesIO()
        image.save(encoded, format="PNG", optimize=True)
        executable = cls._executable()
        try:
            result = subprocess.run(
                [executable, "stdin", "stdout", "--oem", "1", "--psm", "6", "-l", language],
                input=encoded.getvalue(),
                capture_output=True,
                timeout=TESSERACT_TIMEOUT_SECONDS,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            raise TesseractInferenceError("Printed OCR processing failed") from None
        if result.returncode != 0:
            raise TesseractInferenceError("Printed OCR processing failed")
        try:
            # Tesseract writes a terminal form-feed; remove only that sentinel so
            # recognized line structure remains intact for source line numbering.
            text = result.stdout.decode("utf-8").rstrip("\x0c\r\n")
        except UnicodeDecodeError:
            raise TesseractInferenceError("Printed OCR returned unreadable text") from None
        line_count = len(text.splitlines())
        return OCRTextResult(
            text=text,
            line_count=line_count,
            segmentation_status="segmented" if text else "no_text_detected",
        )


_tesseract_engine = TesseractEngine()


def get_tesseract_engine() -> TesseractEngine:
    """Return the stateless printed-text OCR adapter."""
    return _tesseract_engine
