import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "one_time_profile_page_update",
    Path(__file__).resolve().parents[1] / "scripts" / "one_time_profile_page_update.py",
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def test_adds_section_once_and_keeps_existing_content():
    original = "<!-- wp:paragraph --><p>existing</p><!-- /wp:paragraph -->"
    updated = mod.add_section(original)
    assert updated.endswith(original)
    assert updated.count(mod.MARKER) == 1
    assert mod.add_section(updated) is None


def test_section_keeps_positioning_and_has_no_em_dash():
    assert "אינו עוסק כיום ברפואה" in mod.SECTION
    assert "—" not in mod.SECTION
    assert "bookpod.co.il" in mod.SECTION
    assert "trimester-pro" in mod.SECTION
