"""Lazy TrOCR inference with conservative page-to-line preprocessing."""

from __future__ import annotations

import threading
import warnings
from dataclasses import dataclass
from io import BytesIO
from statistics import median
from typing import Any, Callable

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

MODEL_NAME = "microsoft/trocr-base-handwritten"
MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_IMAGE_DIMENSION = 10_000
MAX_IMAGE_PIXELS = 25_000_000
MAX_CROPS_PER_BATCH = 8
SUPPORTED_IMAGE_TYPES = {
    "PNG": "image/png",
    "JPEG": "image/jpeg",
    "GIF": "image/gif",
    "WEBP": "image/webp",
}


class OCRModelLoadError(Exception):
    """Raised when the processor or model cannot be initialized."""


class OCRInferenceError(Exception):
    """Raised when the model cannot produce a result."""


class OCRUnsupportedImageError(Exception):
    """Raised when image bytes are unreadable or use an unsupported format."""


@dataclass(frozen=True)
class OCRTextResult:
    """Raw OCR output plus safe information about page segmentation."""

    text: str
    line_count: int
    segmentation_status: str


ComponentLoader = Callable[[], tuple[Any, Any, Any, str]]


class TrocrEngine:
    """Lazily initialize and reuse one TrOCR processor and model instance."""

    def __init__(self, model_name: str = MODEL_NAME, component_loader: ComponentLoader | None = None):
        self.model_name = model_name
        self._component_loader = component_loader or self._load_components
        self._components: tuple[Any, Any, Any, str] | None = None
        self._load_lock = threading.Lock()
        self._inference_lock = threading.Lock()

    def _load_components(self) -> tuple[Any, Any, Any, str]:
        """Import ML dependencies and load pretrained weights on first use."""
        try:
            import torch
            from transformers import TrOCRProcessor, VisionEncoderDecoderModel

            processor = TrOCRProcessor.from_pretrained(self.model_name)
            model = VisionEncoderDecoderModel.from_pretrained(self.model_name)
            device = "cuda" if torch.cuda.is_available() else "cpu"
            model.to(device)
            model.eval()
            return processor, model, torch, device
        except Exception:
            raise OCRModelLoadError("OCR model could not be loaded") from None

    def load(self) -> tuple[Any, Any, Any, str]:
        """Load components once, on demand, and return the cached instances."""
        if self._components is None:
            with self._load_lock:
                if self._components is None:
                    try:
                        self._components = self._component_loader()
                    except OCRModelLoadError:
                        raise
                    except Exception:
                        raise OCRModelLoadError("OCR model could not be loaded") from None
        return self._components

    @staticmethod
    def _decode_image(content: bytes, expected_media_type: str | None) -> Image.Image:
        """Decode one supported image frame and enforce image resource limits."""
        if not content or len(content) > MAX_IMAGE_BYTES:
            raise OCRUnsupportedImageError("Image content is empty or exceeds the limit")
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(content)) as source:
                    image_format = source.format
                    actual_media_type = SUPPORTED_IMAGE_TYPES.get(image_format)
                    if actual_media_type is None:
                        raise OCRUnsupportedImageError("Unsupported image format")
                    if expected_media_type is not None and actual_media_type != expected_media_type:
                        raise OCRUnsupportedImageError("Image format does not match document metadata")
                    width, height = source.size
                    if (
                        getattr(source, "n_frames", 1) > 1
                        or width <= 0
                        or height <= 0
                        or width > MAX_IMAGE_DIMENSION
                        or height > MAX_IMAGE_DIMENSION
                        or width * height > MAX_IMAGE_PIXELS
                    ):
                        raise OCRUnsupportedImageError("Image is animated or exceeds supported dimensions")
                    source.load()
                    return ImageOps.exif_transpose(source).convert("RGB")
        except OCRUnsupportedImageError:
            raise
        except (
            UnidentifiedImageError,
            OSError,
            SyntaxError,
            ValueError,
            Image.DecompressionBombError,
            Image.DecompressionBombWarning,
        ):
            raise OCRUnsupportedImageError("Image content cannot be read") from None

    @staticmethod
    def _enhance(image: Image.Image) -> Image.Image:
        """Normalize contrast gently while retaining the original stroke shapes."""
        gray = ImageOps.autocontrast(image.convert("L"), cutoff=0.5)
        return gray.convert("RGB")

    @staticmethod
    def _threshold(image: Image.Image) -> np.ndarray:
        gray = np.asarray(image.convert("L"))
        blurred = cv2.GaussianBlur(gray, (3, 3), 0)
        if min(gray.shape) >= 31:
            return cv2.adaptiveThreshold(
                blurred,
                255,
                cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                cv2.THRESH_BINARY_INV,
                31,
                11,
            )
        _, binary = cv2.threshold(blurred, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)
        return binary

    @classmethod
    def _deskew(cls, image: Image.Image, binary: np.ndarray) -> Image.Image:
        """Correct small rotations only when several near-horizontal strokes agree."""
        height, width = binary.shape
        lines = cv2.HoughLinesP(
            binary,
            rho=1,
            theta=np.pi / 180,
            threshold=max(20, width // 30),
            minLineLength=max(20, width // 24),
            maxLineGap=max(6, width // 100),
        )
        angles: list[float] = []
        if lines is not None:
            for line in lines[:, 0, :]:
                x1, y1, x2, y2 = (int(value) for value in line)
                dx = x2 - x1
                if dx == 0:
                    continue
                angle = float(np.degrees(np.arctan2(y2 - y1, dx)))
                if 0.5 <= abs(angle) <= 12.0:
                    angles.append(angle)
        if len(angles) < 2:
            return image
        angle = median(angles)
        if abs(angle) < 0.5 or abs(angle) > 12.0:
            return image

        # Positive image-coordinate slope is visually clockwise, so rotate it back.
        return image.rotate(-angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor="white")

    @classmethod
    def _detect_text_line_crops(cls, image: Image.Image) -> tuple[list[Image.Image], bool]:
        """Return ordered padded line crops and whether visible ink was detected."""
        prepared = cls._enhance(image)
        binary = cls._threshold(prepared)
        ink_pixels = int(cv2.countNonZero(binary))
        if ink_pixels < max(12, int(binary.size * 0.00001)):
            return [], False

        deskewed = cls._deskew(prepared, binary)
        if deskewed is not prepared:
            prepared = deskewed
            binary = cls._threshold(prepared)

        # Bridge small gaps within handwritten rows without joining adjacent rows.
        height, width = binary.shape
        horizontal_kernel = cv2.getStructuringElement(
            cv2.MORPH_RECT,
            (max(3, min(31, width // 70)), 1),
        )
        bridged = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, horizontal_kernel)
        row_counts = np.count_nonzero(bridged, axis=1)
        row_threshold = max(2, int(width * 0.0008))
        active_rows = row_counts >= row_threshold

        runs: list[tuple[int, int]] = []
        run_start: int | None = None
        for row, active in enumerate(active_rows.tolist() + [False]):
            if active and run_start is None:
                run_start = row
            elif not active and run_start is not None:
                runs.append((run_start, row))
                run_start = None

        # Merge small vertical gaps caused by detached dots or ascenders/descenders.
        merge_gap = max(4, int(height * 0.006))
        merged: list[tuple[int, int]] = []
        for top, bottom in runs:
            if merged and top - merged[-1][1] <= merge_gap:
                merged[-1] = (merged[-1][0], bottom)
            else:
                merged.append((top, bottom))

        padding_x = max(8, int(width * 0.015))
        padding_y = max(6, int(height * 0.004))
        line_crops: list[Image.Image] = []
        for top, bottom in merged:
            band = bridged[top:bottom, :]
            ys, xs = np.nonzero(band)
            if len(xs) < 8:
                continue
            left = max(0, int(xs.min()) - padding_x)
            right = min(width, int(xs.max()) + 1 + padding_x)
            crop_top = max(0, top - padding_y)
            crop_bottom = min(height, bottom + padding_y)
            if right - left < 8 or crop_bottom - crop_top < 3:
                continue
            line_crops.append(prepared.crop((left, crop_top, right, crop_bottom)))
        return line_crops, True

    def _infer_crops(self, crops: list[Image.Image]) -> list[str]:
        """Infer line crops in bounded batches, preserving their input order."""
        processor, model, torch, device = self.load()
        decoded_lines: list[str] = []
        with self._inference_lock:
            try:
                for start in range(0, len(crops), MAX_CROPS_PER_BATCH):
                    batch = crops[start : start + MAX_CROPS_PER_BATCH]
                    inputs = processor(images=batch, return_tensors="pt")
                    pixel_values = inputs.pixel_values.to(device)
                    with torch.inference_mode():
                        generated = model.generate(pixel_values)
                    decoded = processor.batch_decode(generated, skip_special_tokens=True)
                    if not decoded:
                        decoded = [""] * len(batch)
                    if len(decoded) != len(batch) or any(not isinstance(line, str) for line in decoded):
                        raise TypeError("OCR output did not match the line batch")
                    decoded_lines.extend(line.strip() for line in decoded)
            except Exception:
                raise OCRInferenceError("OCR inference failed") from None
        return decoded_lines

    def extract_text_with_metadata(
        self,
        content: bytes,
        *,
        expected_media_type: str | None = None,
    ) -> OCRTextResult:
        """Recognize ordered line crops and explicitly mark the safe fallback."""
        image = self._decode_image(content, expected_media_type)
        try:
            crops, has_ink = self._detect_text_line_crops(image)
            if not has_ink:
                return OCRTextResult(text="", line_count=0, segmentation_status="no_text_detected")
            if not crops:
                # Nonblank content with no reliable line regions: use one conservative
                # full-page pass, and expose this limitation to the caller.
                lines = self._infer_crops([self._enhance(image)])
                return OCRTextResult(
                    text=lines[0] if lines else "",
                    line_count=1,
                    segmentation_status="full_page_fallback",
                )
            lines = self._infer_crops(crops)
            return OCRTextResult(
                text="\n".join(lines),
                line_count=len(lines),
                segmentation_status="segmented",
            )
        except (OCRInferenceError, OCRModelLoadError):
            raise
        except Exception:
            raise OCRInferenceError("OCR preprocessing failed") from None

    def extract_text(self, content: bytes, *, expected_media_type: str | None = None) -> str:
        """Run TrOCR and return raw multiline text for existing callers."""
        return self.extract_text_with_metadata(
            content,
            expected_media_type=expected_media_type,
        ).text


_trocr_engine: TrocrEngine | None = None
_trocr_engine_lock = threading.Lock()


def get_trocr_engine() -> TrocrEngine:
    """Return the process-wide lazy engine singleton without loading weights."""
    global _trocr_engine
    if _trocr_engine is None:
        with _trocr_engine_lock:
            if _trocr_engine is None:
                _trocr_engine = TrocrEngine()
    return _trocr_engine
