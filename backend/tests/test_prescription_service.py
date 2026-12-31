import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch
from uuid import uuid4

from PIL import Image
from pypdf import PdfWriter
from sqlalchemy import select

from app.models import PatientProfile
from app.services import prescription_service
from app.services.prescription_service import (
    InvalidUploadError,
    PatientProfileNotFoundError,
    UploadTooLargeError,
    UnsupportedUploadExtensionError,
    UploadStorageError,
    create_prescription_upload,
    get_prescription,
    get_prescription_document,
    list_prescriptions,
    open_document_descriptor,
)


def make_image(image_format: str, width: int = 2, height: int = 2) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), color=(20, 40, 60)).save(buffer, format=image_format)
    return buffer.getvalue()


def make_animated_image(image_format: str) -> bytes:
    first = Image.new("RGB", (2, 2), color=(20, 40, 60))
    second = Image.new("RGB", (2, 2), color=(60, 40, 20))
    buffer = io.BytesIO()
    first.save(
        buffer,
        format=image_format,
        save_all=True,
        append_images=[second],
        duration=100,
        loop=0,
    )
    return buffer.getvalue()


def make_pdf(page_count: int = 1, *, encrypted: bool = False) -> bytes:
    writer = PdfWriter()
    for _ in range(page_count):
        writer.add_blank_page(width=100, height=100)
    if encrypted:
        writer.encrypt("test-password")
    buffer = io.BytesIO()
    writer.write(buffer)
    return buffer.getvalue()


class PrescriptionServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.db = MagicMock()
        self.owner_id = uuid4()
        self.profile_id = uuid4()
        self.db.scalar.return_value = self.profile_id
        self.temp_dir = tempfile.TemporaryDirectory()
        self.storage_dir = Path(self.temp_dir.name) / "private"
        self.png_content = make_image("PNG")
        self.pdf_content = make_pdf()

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def upload(self, filename: str, content: bytes):
        return create_prescription_upload(
            self.db,
            self.owner_id,
            self.profile_id,
            filename,
            content,
            storage_dir=self.storage_dir,
        )

    def test_successful_image_is_decoded_and_stored(self) -> None:
        prescription, document = self.upload("original.png", self.png_content)

        self.assertEqual(prescription.patient_profile_id, self.profile_id)
        self.assertEqual(document.media_type, "image/png")
        self.assertEqual(document.byte_size, len(self.png_content))
        self.assertNotEqual(document.storage_key, "original.png")
        self.assertTrue((self.storage_dir / document.storage_key).is_file())
        self.db.add.assert_any_call(prescription)
        self.db.add.assert_any_call(document)
        self.db.commit.assert_called_once_with()

    def test_image_with_correct_signature_but_invalid_data_is_rejected(self) -> None:
        malformed = b"\x89PNG\r\n\x1a\n" + b"not a png stream"

        with self.assertRaises(InvalidUploadError):
            self.upload("fake.png", malformed)

    def test_truncated_image_is_rejected(self) -> None:
        with self.assertRaises(InvalidUploadError):
            self.upload("truncated.png", self.png_content[:-12])

    def test_animated_gif_is_rejected(self) -> None:
        with self.assertRaisesRegex(InvalidUploadError, "^Animated images are not supported$"):
            self.upload("animated.gif", make_animated_image("GIF"))

    def test_animated_webp_is_rejected(self) -> None:
        animated_webp = make_animated_image("WEBP")
        with self.assertRaisesRegex(InvalidUploadError, "^Animated images are not supported$"):
            self.upload("animated.webp", animated_webp)

    def test_valid_single_frame_png_jpeg_gif_and_webp_remain_accepted(self) -> None:
        for extension, image_format in (
            ("png", "PNG"),
            ("jpg", "JPEG"),
            ("gif", "GIF"),
            ("webp", "WEBP"),
        ):
            with self.subTest(image_format=image_format):
                _, document = self.upload(
                    f"single-frame.{extension}",
                    make_image(image_format),
                )
                self.assertTrue(document.media_type.startswith("image/"))

    def test_image_dimensions_and_pixel_limit_are_enforced(self) -> None:
        with patch.object(prescription_service, "MAX_IMAGE_PIXELS", 3):
            with self.assertRaises(InvalidUploadError):
                self.upload("large.png", self.png_content)

        huge_dimensions = make_image("PNG", width=20, height=2)
        with patch.object(prescription_service, "MAX_IMAGE_DIMENSION", 10):
            with self.assertRaises(InvalidUploadError):
                self.upload("wide.png", huge_dimensions)

    def test_image_format_must_match_filename_extension(self) -> None:
        with self.assertRaises(InvalidUploadError):
            self.upload("wrong.jpg", self.png_content)

    def test_successful_pdf_is_parsed_and_stored(self) -> None:
        _, document = self.upload("source.pdf", self.pdf_content)

        self.assertEqual(document.media_type, "application/pdf")
        self.assertTrue((self.storage_dir / document.storage_key).is_file())

    def test_malformed_pdf_with_pdf_header_is_rejected(self) -> None:
        with self.assertRaises(InvalidUploadError):
            self.upload("malformed.pdf", b"%PDF-1.7\nnot a valid PDF\n%%EOF")

    def test_encrypted_pdf_is_rejected(self) -> None:
        with self.assertRaises(InvalidUploadError):
            self.upload("encrypted.pdf", make_pdf(encrypted=True))

    def test_pdf_page_limit_is_enforced(self) -> None:
        with patch.object(prescription_service, "MAX_PDF_PAGES", 1):
            with self.assertRaises(InvalidUploadError):
                self.upload("many-pages.pdf", make_pdf(page_count=2))

    def test_non_owned_or_missing_profile_is_rejected_before_storage(self) -> None:
        self.db.scalar.return_value = None

        with self.assertRaises(PatientProfileNotFoundError):
            self.upload("source.png", self.png_content)

        self.assertFalse(self.storage_dir.exists())
        statement = self.db.scalar.call_args.args[0]
        self.assertIn("patient_profiles.owner_user_id", str(statement))
        self.assertIn("patient_profiles.id", str(statement))

    def test_empty_file_is_rejected(self) -> None:
        with self.assertRaises(InvalidUploadError):
            self.upload("empty.png", b"")

    def test_unsupported_extension_is_rejected(self) -> None:
        with self.assertRaises(UnsupportedUploadExtensionError):
            self.upload("source.exe", b"MZ" + b"0" * 20)

    def test_oversized_file_is_rejected(self) -> None:
        with self.assertRaises(UploadTooLargeError):
            self.upload("large.pdf", b"x" * (prescription_service.MAX_UPLOAD_SIZE_BYTES + 1))

    def test_storage_write_failure_removes_partial_file_and_closes_descriptor(self) -> None:
        original_fdopen = os.fdopen
        opened_files = []

        class PartialWriter:
            def __init__(self, descriptor: int):
                self.file = original_fdopen(descriptor, "wb")
                opened_files.append(self.file)

            def __enter__(self):
                return self

            def write(self, content: bytes) -> None:
                self.file.write(content[:5])
                self.file.flush()
                raise OSError("simulated write failure")

            def __exit__(self, *_args) -> None:
                self.file.close()

        with patch.object(prescription_service.os, "fdopen", side_effect=lambda fd, _mode: PartialWriter(fd)):
            with self.assertRaises(UploadStorageError):
                self.upload("source.png", self.png_content)

        self.assertEqual(list(self.storage_dir.iterdir()), [])
        self.assertTrue(opened_files[0].closed)
        self.db.add.assert_not_called()

    def test_commit_failure_rolls_back_and_removes_stored_file(self) -> None:
        self.db.commit.side_effect = RuntimeError("database failure")

        with self.assertRaisesRegex(RuntimeError, "database failure"):
            self.upload("source.png", self.png_content)

        self.db.rollback.assert_called_once_with()
        self.assertEqual(list(self.storage_dir.iterdir()), [])

    def test_cleanup_failure_does_not_mask_database_exception(self) -> None:
        failure = RuntimeError("original database failure")
        self.db.commit.side_effect = failure
        original_unlink = Path.unlink

        def fail_upload_cleanup(path: Path, *, missing_ok: bool = False) -> None:
            if path.parent == self.storage_dir:
                raise OSError("cleanup failure")
            original_unlink(path, missing_ok=missing_ok)

        with self.assertLogs(prescription_service.logger, level="WARNING") as captured:
            with patch.object(Path, "unlink", fail_upload_cleanup):
                with self.assertRaises(RuntimeError) as raised:
                    self.upload("source.png", self.png_content)

        self.assertIs(raised.exception, failure)
        self.assertTrue(any("Could not remove temporary" in message for message in captured.output))
        self.assertNotIn("original database failure", " ".join(captured.output))

    def test_ownership_query_filters_profile_and_owner(self) -> None:
        self.upload("source.png", self.png_content)

        statement = self.db.scalar.call_args.args[0]
        self.assertIsInstance(statement, type(select(PatientProfile.id)))
        params = statement.compile().params.values()
        self.assertIn(self.profile_id, params)
        self.assertIn(self.owner_id, params)

    def test_listing_is_owner_scoped_and_applies_pagination(self) -> None:
        profile = MagicMock()
        self.db.scalars.return_value.all.return_value = [profile]

        result = list_prescriptions(self.db, self.owner_id, limit=7, offset=14)

        self.assertEqual(result, [profile])
        statement = self.db.scalars.call_args.args[0]
        self.assertIn("patient_profiles.owner_user_id", str(statement))
        params = statement.compile().params.values()
        self.assertIn(self.owner_id, params)
        self.assertIn(7, params)
        self.assertIn(14, params)

    def test_empty_listing_returns_empty_list(self) -> None:
        self.db.scalars.return_value.all.return_value = []

        self.assertEqual(list_prescriptions(self.db, self.owner_id, limit=20, offset=0), [])

    def test_get_prescription_scopes_to_id_and_owner(self) -> None:
        expected = MagicMock()
        self.db.scalar.return_value = expected

        result = get_prescription(self.db, self.owner_id, self.profile_id)

        self.assertIs(result, expected)
        params = self.db.scalar.call_args.args[0].compile().params.values()
        self.assertIn(self.owner_id, params)
        self.assertIn(self.profile_id, params)

    def test_get_prescription_document_scopes_to_owner(self) -> None:
        expected = MagicMock()
        self.db.scalar.return_value = expected

        result = get_prescription_document(self.db, self.owner_id, self.profile_id)

        self.assertIs(result, expected)
        statement = self.db.scalar.call_args.args[0]
        self.assertIn("patient_profiles.owner_user_id", str(statement))
        params = statement.compile().params.values()
        self.assertIn(self.owner_id, params)
        self.assertIn(self.profile_id, params)

    def test_document_descriptor_reads_only_generated_files_inside_storage_root(self) -> None:
        self.storage_dir.mkdir()
        storage_key = f"{uuid4().hex}.pdf"
        stored = self.storage_dir / storage_key
        stored.write_bytes(b"contents")
        document = MagicMock(storage_key=storage_key)

        opened = open_document_descriptor(document, storage_dir=self.storage_dir)
        self.assertIsNotNone(opened)
        descriptor, size = opened
        self.assertEqual(size, len(b"contents"))
        with os.fdopen(descriptor, "rb") as source:
            self.assertEqual(source.read(), b"contents")

        document.storage_key = "../outside.pdf"
        self.assertIsNone(open_document_descriptor(document, storage_dir=self.storage_dir))

    def test_document_descriptor_rejects_symlinks_inside_and_outside_storage(self) -> None:
        self.storage_dir.mkdir()
        outside = Path(self.temp_dir.name) / "outside.pdf"
        outside.write_bytes(b"secret contents")
        inside = self.storage_dir / f"{uuid4().hex}.pdf"
        inside.write_bytes(b"another file")

        outside_link = self.storage_dir / f"{uuid4().hex}.pdf"
        outside_link.symlink_to(outside)
        inside_link = self.storage_dir / f"{uuid4().hex}.pdf"
        inside_link.symlink_to(inside)

        self.assertIsNone(
            open_document_descriptor(MagicMock(storage_key=outside_link.name), storage_dir=self.storage_dir)
        )
        self.assertIsNone(
            open_document_descriptor(MagicMock(storage_key=inside_link.name), storage_dir=self.storage_dir)
        )

    def test_document_descriptor_rejects_directory_and_invalid_keys(self) -> None:
        self.storage_dir.mkdir()
        directory_key = f"{uuid4().hex}.pdf"
        (self.storage_dir / directory_key).mkdir()

        self.assertIsNone(
            open_document_descriptor(MagicMock(storage_key=directory_key), storage_dir=self.storage_dir)
        )
        for invalid_key in ("../outside.pdf", f"/{uuid4().hex}.pdf", "not-a-generated-name.pdf"):
            with self.subTest(invalid_key=invalid_key):
                self.assertIsNone(
                    open_document_descriptor(MagicMock(storage_key=invalid_key), storage_dir=self.storage_dir)
                )

    @unittest.skipUnless(hasattr(os, "mkfifo"), "os.mkfifo is unavailable on this platform")
    def test_document_descriptor_rejects_fifo_without_blocking(self) -> None:
        self.storage_dir.mkdir()
        fifo_key = f"{uuid4().hex}.pdf"
        os.mkfifo(self.storage_dir / fifo_key)

        self.assertIsNone(
            open_document_descriptor(MagicMock(storage_key=fifo_key), storage_dir=self.storage_dir)
        )


if __name__ == "__main__":
    unittest.main()
