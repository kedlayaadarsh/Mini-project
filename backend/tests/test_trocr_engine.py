import concurrent.futures
import io
import time
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image, ImageDraw, ImageFont

from app.ai_engine.prescription_ocr.trocr_engine import (
    OCRInferenceError,
    OCRModelLoadError,
    OCRTextResult,
    OCRUnsupportedImageError,
    TrocrEngine,
)
from app.ai_engine.prescription_ocr import trocr_engine as engine_module


def make_image(image_format: str = "PNG", *, lines: tuple[str, ...] = ("Rx take one tablet",)) -> bytes:
    image = Image.new("RGB", (900, 320), "white")
    draw = ImageDraw.Draw(image)
    font = ImageFont.load_default()
    for index, line in enumerate(lines):
        draw.text((40, 35 + index * 75), line, font=font, fill=(25, 25, 25))
    buffer = io.BytesIO()
    image.save(buffer, format=image_format)
    return buffer.getvalue()


def make_blank_image() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (900, 320), "white").save(buffer, format="PNG")
    return buffer.getvalue()


class TrocrEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.processor = MagicMock()
        self.model = MagicMock()
        self.torch = SimpleNamespace(inference_mode=nullcontext)
        self.tensor = MagicMock()
        self.processor.return_value = SimpleNamespace(pixel_values=self.tensor)
        self.processor.batch_decode.return_value = ["  raw OCR text  "]
        self.model.generate.return_value = ["generated"]
        self.loader_calls = 0

        def loader():
            self.loader_calls += 1
            return self.processor, self.model, self.torch, "cpu"

        self.engine = TrocrEngine(component_loader=loader)

    def test_engine_loads_lazily_and_reuses_model_and_processor(self) -> None:
        self.assertEqual(self.loader_calls, 0)

        first = self.engine.extract_text(make_image())
        second = self.engine.extract_text(make_image())

        self.assertEqual(first, "raw OCR text")
        self.assertEqual(second, "raw OCR text")
        self.assertEqual(self.loader_calls, 1)
        self.assertEqual(self.processor.call_count, 2)
        self.assertEqual(self.model.generate.call_count, 2)
        self.tensor.to.assert_called_with("cpu")

    def test_model_load_failure_is_safe_and_deferred(self) -> None:
        engine = TrocrEngine(component_loader=MagicMock(side_effect=RuntimeError("private model detail")))

        with self.assertRaisesRegex(OCRModelLoadError, "OCR model could not be loaded"):
            engine.extract_text(make_image())

    def test_inference_failure_is_safe(self) -> None:
        self.model.generate.side_effect = RuntimeError("private inference detail")

        with self.assertRaisesRegex(OCRInferenceError, "OCR inference failed"):
            self.engine.extract_text(make_image())

    def test_unsupported_pdf_and_empty_content_are_rejected(self) -> None:
        with self.assertRaises(OCRUnsupportedImageError):
            self.engine.extract_text(b"%PDF-1.7", expected_media_type="application/pdf")
        with self.assertRaises(OCRUnsupportedImageError):
            self.engine.extract_text(b"")
        self.assertEqual(self.loader_calls, 0)

    def test_multiple_detected_lines_are_in_reading_order_and_joined(self) -> None:
        self.processor.batch_decode.return_value = ["first handwritten line", "second handwritten line"]

        result = self.engine.extract_text_with_metadata(
            make_image(lines=("First medication line", "Second instruction line"))
        )

        self.assertEqual(result, OCRTextResult(
            text="first handwritten line\nsecond handwritten line",
            line_count=2,
            segmentation_status="segmented",
        ))
        crops = self.processor.call_args.kwargs["images"]
        self.assertEqual(len(crops), 2)
        self.assertLess(crops[0].height, 80)
        self.assertLess(crops[1].height, 80)

    def test_empty_recognition_keeps_its_source_line_slot(self) -> None:
        self.processor.batch_decode.return_value = ["", "second line"]

        result = self.engine.extract_text_with_metadata(
            make_image(lines=("First source line", "Second source line"))
        )

        self.assertEqual(result.text, "\nsecond line")
        self.assertEqual(result.line_count, 2)

    def test_blank_image_returns_empty_without_loading_model(self) -> None:
        result = self.engine.extract_text_with_metadata(make_blank_image())

        self.assertEqual(result.text, "")
        self.assertEqual(result.line_count, 0)
        self.assertEqual(result.segmentation_status, "no_text_detected")
        self.assertEqual(self.loader_calls, 0)

    def test_small_rotation_is_corrected_before_line_detection(self) -> None:
        image = Image.new("RGB", (900, 320), "white")
        draw = ImageDraw.Draw(image)
        draw.text((40, 55), "First rotated line", font=ImageFont.load_default(), fill="black")
        draw.text((40, 150), "Second rotated line", font=ImageFont.load_default(), fill="black")
        rotated = image.rotate(3, expand=True, fillcolor="white")
        buffer = io.BytesIO()
        rotated.save(buffer, format="PNG")
        self.processor.batch_decode.return_value = ["line one", "line two"]

        result = self.engine.extract_text_with_metadata(buffer.getvalue())

        self.assertEqual(result.text, "line one\nline two")
        self.assertEqual(result.line_count, 2)

    def test_failed_line_detection_uses_reported_full_page_fallback(self) -> None:
        with patch.object(TrocrEngine, "_detect_text_line_crops", return_value=([], True)):
            result = self.engine.extract_text_with_metadata(make_image())

        self.assertEqual(result.text, "raw OCR text")
        self.assertEqual(result.line_count, 1)
        self.assertEqual(result.segmentation_status, "full_page_fallback")
        self.assertEqual(self.processor.call_args.kwargs["images"][0].size, (900, 320))

    def test_no_detected_regions_with_blank_page_is_not_sent_to_model(self) -> None:
        result = self.engine.extract_text_with_metadata(make_blank_image())

        self.assertEqual(result.segmentation_status, "no_text_detected")
        self.processor.assert_not_called()

    def test_empty_model_output_is_preserved_as_empty_line(self) -> None:
        self.processor.batch_decode.return_value = [""]

        result = self.engine.extract_text_with_metadata(make_image())

        self.assertEqual(result.text, "")
        self.assertEqual(result.line_count, 1)

    def test_concurrent_singleton_initialization_returns_same_lazy_engine(self) -> None:
        real_engine_class = engine_module.TrocrEngine
        created = []

        def create_engine():
            time.sleep(0.01)
            instance = real_engine_class(component_loader=lambda: self.fail("weights must remain unloaded"))
            created.append(instance)
            return instance

        with engine_module._trocr_engine_lock:
            engine_module._trocr_engine = None
        try:
            with patch.object(engine_module, "TrocrEngine", side_effect=create_engine):
                with concurrent.futures.ThreadPoolExecutor(max_workers=8) as executor:
                    instances = list(executor.map(lambda _index: engine_module.get_trocr_engine(), range(16)))

            self.assertEqual(len(created), 1)
            self.assertTrue(all(instance is created[0] for instance in instances))
            self.assertIsNone(created[0]._components)
        finally:
            with engine_module._trocr_engine_lock:
                engine_module._trocr_engine = None


if __name__ == "__main__":
    unittest.main()
