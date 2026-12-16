import zipfile

import pytest

from app.connectors.base import validate_archive
from app.errors import DomainError


def test_archive_path_traversal_is_rejected_without_extraction(tmp_path):
    path = tmp_path / "unsafe.xlsx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("../outside.txt", "synthetic")

    with pytest.raises(DomainError) as error:
        validate_archive(path, max_uncompressed_bytes=1000, max_compression_ratio=100)

    assert error.value.code == "ARCHIVE_UNSAFE"
    assert not (tmp_path.parent / "outside.txt").exists()


def test_archive_uncompressed_size_is_rejected(tmp_path):
    path = tmp_path / "large.docx"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", "x" * 100)

    with pytest.raises(DomainError) as error:
        validate_archive(path, max_uncompressed_bytes=10, max_compression_ratio=100)

    assert error.value.code == "ARCHIVE_UNSAFE"


def test_extreme_compression_ratio_is_rejected(tmp_path):
    path = tmp_path / "ratio.xlsx"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/workbook.xml", "x" * 100000)

    with pytest.raises(DomainError) as error:
        validate_archive(path, max_uncompressed_bytes=200000, max_compression_ratio=10)

    assert error.value.code == "ARCHIVE_UNSAFE"
