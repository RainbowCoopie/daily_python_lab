import zipfile
from pathlib import Path

from magic import sniff_file
from magic.sniff import extension_matches


def _make_zip(path: Path, names: list[str]) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "x")


def test_sniff_png_file(tmp_path: Path) -> None:
    target = tmp_path / "a.bin"
    target.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)
    assert sniff_file(target) == "image/png"


def test_plain_zip(tmp_path: Path) -> None:
    target = tmp_path / "a.zip"
    _make_zip(target, ["readme.txt"])
    assert sniff_file(target) == "application/zip"


def test_docx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.docx"
    _make_zip(target, ["word/document.xml", "[Content_Types].xml"])
    assert sniff_file(target).endswith("wordprocessingml.document")


def test_xlsx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.xlsx"
    _make_zip(target, ["xl/workbook.xml"])
    assert sniff_file(target).endswith("spreadsheetml.sheet")


def test_pptx_detected_from_zip_entries(tmp_path: Path) -> None:
    target = tmp_path / "a.pptx"
    _make_zip(target, ["ppt/presentation.xml"])
    assert sniff_file(target).endswith("presentationml.presentation")


def test_corrupt_zip_falls_back_to_zip(tmp_path: Path) -> None:
    target = tmp_path / "broken.zip"
    target.write_bytes(b"PK\x03\x04" + b"\x00" * 32)
    assert sniff_file(target) == "application/zip"


def test_extension_matches_aliases() -> None:
    assert extension_matches("image/jpeg", "photo.JPG") is True
    assert extension_matches("image/jpeg", "photo.jpeg") is True


def test_extension_mismatch() -> None:
    assert extension_matches("image/png", "photo.jpg") is False
    assert extension_matches("image/png", "photo") is False


def test_extension_matches_none_mime() -> None:
    assert extension_matches(None, "a.png") is False


def test_extension_matches_docx() -> None:
    mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    assert extension_matches(mime, "报告.docx") is True
