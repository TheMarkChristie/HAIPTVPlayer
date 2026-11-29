"""Which cache files are removed (28 Nov 2026 review, Q4-8). Pure Python."""
import importlib.util
import pathlib

spec = importlib.util.spec_from_file_location("iptv_files", pathlib.Path(__file__).resolve().parents[1] / "custom_components" / "iptv_player" / "files.py")
files = importlib.util.module_from_spec(spec)
spec.loader.exec_module(files)


def make(tmp_path):
    for name in ("abc-111.xml", "abc-222.xml", "abc-222.xml.part", "abc-catalog.json", "abcd-111.xml", "other-111.xml"):
        (tmp_path / name).write_text("x")


def test_only_this_entrys_old_guides_go(tmp_path):
    make(tmp_path)
    removed = files.remove_cache_files(str(tmp_path), "abc", {str(tmp_path / "abc-111.xml")})
    assert sorted(removed) == ["abc-222.xml", "abc-222.xml.part"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["abc-111.xml", "abc-catalog.json", "abcd-111.xml", "other-111.xml"]


def test_a_removed_entry_leaves_nothing_of_its_own(tmp_path):
    make(tmp_path)
    files.remove_cache_files(str(tmp_path), "abc", None)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["abcd-111.xml", "other-111.xml"]


def test_a_missing_folder_is_nothing_to_do(tmp_path):
    assert files.remove_cache_files(str(tmp_path / "no"), "abc", None) == []
