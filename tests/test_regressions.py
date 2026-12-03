from pathlib import PureWindowsPath

from app.utils import safe_filename


def test_filename_keeps_bangla_and_is_unique_for_repeated_names():
    name = "কাল্পনিক আবেদনকারী অরুণ"
    first, second = safe_filename(name), safe_filename(name)
    assert "কাল্পনিক_আবেদনকারী_অরুণ" in first
    assert first != second


def test_filename_handles_windows_device_names_and_long_input():
    names = ("CON", "NUL", "LPT1", "../long" * 150, "!!!")
    for name in names:
        filename = safe_filename(name)
        assert not PureWindowsPath(filename).is_reserved()
        assert PureWindowsPath(filename).name == filename
        assert len(filename.encode("utf-8")) <= 255
        assert filename.endswith(".docx")
