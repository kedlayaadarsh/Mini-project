import io
import unittest
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

from app.ai_engine.prescription_ocr.tesseract_engine import (
    TesseractEngine,
    TesseractEngineUnavailableError,
    TesseractLanguageDataUnavailableError,
    TesseractUnsupportedLanguageError,
)


def make_printed_image(lines: tuple[str, ...]) -> bytes:
    image = Image.new("RGB", (1600, 500), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default(size=54)
    for index, line in enumerate(lines):
        draw.text((60, 45 + index * 135), line, font=font, fill=(20, 20, 20))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def make_blank_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (1200, 400), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def local_languages() -> set[str]:
    try:
        return TesseractEngine.installed_languages()
    except TesseractEngineUnavailableError:
        return set()


LANGUAGES = local_languages()


class TesseractEngineTests(unittest.TestCase):
    @unittest.skipUnless({"eng", "fra"} <= LANGUAGES, "Tesseract eng/fra trained data is not installed")
    def test_clean_printed_english_document_runs_real_tesseract(self) -> None:
        result = TesseractEngine.extract_text_with_metadata(
            make_printed_image(("PRESCRIPTION TEST", "Patient: Alex Example")),
            language="eng",
            expected_media_type="image/png",
        )

        self.assertIn("PRESCRIPTION TEST", result.text.upper())
        self.assertIn("ALEX EXAMPLE", result.text.upper())
        self.assertEqual(result.segmentation_status, "segmented")
        self.assertGreaterEqual(result.line_count, 2)

    @unittest.skipUnless({"eng", "fra"} <= LANGUAGES, "Tesseract eng/fra trained data is not installed")
    def test_clean_printed_french_document_runs_real_tesseract(self) -> None:
        result = TesseractEngine.extract_text_with_metadata(
            make_printed_image(("ORDONNANCE DE TEST", "RENDEZ-VOUS: LUNDI")),
            language="fra",
            expected_media_type="image/png",
        )

        self.assertIn("ORDONNANCE", result.text.upper())
        self.assertIn("RENDEZ", result.text.upper())
        self.assertEqual(result.segmentation_status, "segmented")
        self.assertGreaterEqual(result.line_count, 2)

    @unittest.skipUnless({"eng", "fra"} <= LANGUAGES, "Tesseract eng/fra trained data is not installed")
    def test_blank_image_returns_empty_without_fabricating_text(self) -> None:
        result = TesseractEngine.extract_text_with_metadata(make_blank_image(), language="eng")

        self.assertEqual(result.text, "")
        self.assertEqual(result.line_count, 0)
        self.assertEqual(result.segmentation_status, "no_text_detected")

    def test_missing_tesseract_is_reported_without_fallback(self) -> None:
        with patch("app.ai_engine.prescription_ocr.tesseract_engine.shutil.which", return_value=None):
            with self.assertRaises(TesseractEngineUnavailableError):
                TesseractEngine.check_available("eng")

    def test_missing_language_data_is_reported_without_fallback(self) -> None:
        with patch.object(TesseractEngine, "installed_languages", return_value={"eng"}):
            with self.assertRaises(TesseractLanguageDataUnavailableError):
                TesseractEngine.check_available("fra")

    def test_unsupported_language_is_rejected(self) -> None:
        with self.assertRaises(TesseractUnsupportedLanguageError):
            TesseractEngine.check_available("spa")

if __name__ == "__main__":
    unittest.main()
