"""
Tests for realworld_brand_setup.py
Uses only stdlib unittest and temporary directories.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.realworld_brand_setup import (
    brand_setup_pack,
    validate_pack,
    render_setup_checklist_md,
    write_outputs,
    read_png_dimensions,
    sha256_file,
    CHANNELS,
)


def make_fake_png(path: str, width: int, height: int) -> None:
    """Create a minimal valid PNG file with given dimensions."""
    # PNG signature
    sig = b"\x89PNG\r\n\x1a\n"
    # IHDR chunk: length 13, type "IHDR", data (width, height, bit depth, color type, etc.)
    ihdr_data = (
        width.to_bytes(4, "big")
        + height.to_bytes(4, "big")
        + b"\x08"  # bit depth 8
        + b"\x06"  # color type RGBA
        + b"\x00"  # compression
        + b"\x00"  # filter
        + b"\x00"  # interlace
    )
    ihdr_len = (13).to_bytes(4, "big")
    ihdr_type = b"IHDR"
    # CRC is not validated by our reader, so we can put dummy bytes
    ihdr_crc = b"\x00\x00\x00\x00"
    # We only need the header; the rest can be empty for our purposes.
    # But to be safe, we'll add an IEND chunk.
    iend_len = (0).to_bytes(4, "big")
    iend_type = b"IEND"
    iend_crc = b"\x00\x00\x00\x00"

    # Unique tEXt chunk per filename: without it every same-size fixture
    # is byte-identical and validate_pack (correctly) BLOCKs on duplicate
    # sha256 across channels -- that was the draft's 1 FAIL.
    text = b"fixture\x00" + os.path.basename(str(path)).encode()
    text_chunk = len(text).to_bytes(4, "big") + b"tEXt" + text + b"\x00\x00\x00\x00"
    with open(path, "wb") as f:
        f.write(sig)
        f.write(ihdr_len)
        f.write(ihdr_type)
        f.write(ihdr_data)
        f.write(ihdr_crc)
        f.write(text_chunk)
        f.write(iend_len)
        f.write(iend_type)
        f.write(iend_crc)


class TestBrandSetupPack(unittest.TestCase):
    def setUp(self):
        # Create a temporary directory structure
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)

        # Create PROFILE-DRAFTS.md with some bios
        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n"
            "- Bio one for snap\n"
            "- Bio two for snap\n\n"
            "## RamTech @ramtechlabs\n"
            "- Bio one for ram\n\n"
            "## FrameWala @framewala.editing\n"
            "- Bio one for frame\n",
            encoding="utf-8",
        )

        # Create fake PNGs for each channel
        for ch, prefix in [
            ("snapbakchod", "snapbakchod"),
            ("ramtechlabs", "ramtechlabs"),
            ("framewala", "framewala"),
        ]:
            make_fake_png(self.asset_root / f"{prefix}-profile.png", 1080, 1080)
            make_fake_png(self.asset_root / f"{prefix}-youtube-banner-2560x1440.png", 2560, 1440)
            make_fake_png(self.asset_root / f"{prefix}-poster-1080x1350.png", 1080, 1350)
            for i in range(1, 5):
                make_fake_png(self.asset_root / f"{prefix}-highlight-{i}.png", 1080, 1080)

    def tearDown(self):
        self.tmp.cleanup()

    def test_brand_setup_pack_structure(self):
        pack = brand_setup_pack(str(self.asset_root))
        self.assertIn("channels", pack)
        self.assertEqual(set(pack["channels"].keys()), set(CHANNELS.keys()))
        for ch, entry in pack["channels"].items():
            self.assertTrue(entry["profile"]["exists"])
            self.assertTrue(entry["banner"]["exists"])
            self.assertTrue(entry["instagram_preview"]["exists"])
            self.assertEqual(len(entry["highlights"]), 4)
            self.assertEqual(entry["profile"]["dimensions"], (1080, 1080))
            self.assertEqual(entry["banner"]["dimensions"], (2560, 1440))
            self.assertEqual(entry["instagram_preview"]["dimensions"], (1080, 1350))
            # Instagram spec defaults
            ig = entry["instagram_setup_spec"]
            self.assertEqual(ig["handle_status"], "NOT_VERIFIED")
            self.assertTrue(ig["owner_approval_required"])

    def test_validate_pack_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["errors"], [])

    def test_missing_asset_blocked(self):
        # Remove one profile image
        (self.asset_root / "snapbakchod-profile.png").unlink()
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("missing profile" in e for e in result["errors"]))

    def test_duplicate_sha_fails(self):
        # Make two channels share the same profile image content
        # Copy snapbakchod profile over ramtechlabs profile (same bytes)
        src = self.asset_root / "snapbakchod-profile.png"
        dst = self.asset_root / "ramtechlabs-profile.png"
        dst.write_bytes(src.read_bytes())
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Duplicate sha256" in e for e in result["errors"]))

    def test_handle_status_default_not_verified(self):
        pack = brand_setup_pack(str(self.asset_root))
        for entry in pack["channels"].values():
            self.assertEqual(entry["instagram_setup_spec"]["handle_status"], "NOT_VERIFIED")

    def test_owner_approval_always_true(self):
        pack = brand_setup_pack(str(self.asset_root))
        for entry in pack["channels"].values():
            self.assertTrue(entry["instagram_setup_spec"]["owner_approval_required"])

    def test_render_checklist_contains_ramtech_note(self):
        pack = brand_setup_pack(str(self.asset_root))
        md = render_setup_checklist_md(pack)
        self.assertIn("RamTech contact route is NOT_VERIFIED", md)

    def test_write_outputs_creates_manifest(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output" / "realworld-bulk-1" / "brand-setup"
        written = write_outputs(pack, str(out_dir))
        self.assertTrue(Path(written["manifest"]).exists())
        self.assertTrue(Path(written["checklist"]).exists())
        with open(written["manifest"], "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("copy_plan", manifest)
        # Ensure no account actions are planned
        self.assertTrue(all("account" not in item for item in manifest["copy_plan"]))

    def test_bios_parsed_from_draft_shape(self):
        pack = brand_setup_pack(str(self.asset_root))
        self.assertEqual(pack["channels"]["snapbakchod"]["bio_options"],
                         ["Bio one for snap", "Bio two for snap"])
        self.assertFalse(pack["meta"]["publishing_permission"])

    def test_named_highlights_and_real_profile_format(self):
        # Real repo naming (highlight-comedy) + real PROFILE-DRAFTS shape
        for i, name in enumerate(["comedy", "gaana", "shayari", "student"], 1):
            (self.asset_root / f"snapbakchod-highlight-{i}.png").rename(
                self.asset_root / f"snapbakchod-highlight-{name}.png")
        (self.asset_root / "PROFILE-DRAFTS.md").write_text(
            "## 1. SnapBakchod (@snapbakchod / YouTube SnapBakchod)\n"
            "- Naam: SnapBakchod\n"
            "- Bio (IG): Student life | Comedy\n"
            "  Roz nayi reel\n"
            "- Category: Entertainment\n\n"
            "## Lagane ka kram\n- ye bio nahi hai\n", encoding="utf-8")
        pack = brand_setup_pack(str(self.asset_root))
        snap = pack["channels"]["snapbakchod"]
        self.assertEqual(len(snap["highlights"]), 4)
        self.assertEqual(snap["bio_options"], ["Student life | Comedy Roz nayi reel"])
        self.assertEqual(validate_pack(pack)["status"], "OK")

    def test_wrong_poster_dimensions_blocked(self):
        make_fake_png(self.asset_root / "framewala-poster-1080x1350.png", 800, 800)
        result = validate_pack(brand_setup_pack(str(self.asset_root)))
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("instagram_preview dimensions" in e
                            for e in result["errors"]))

    def test_missing_asset_root_blocked_not_crash(self):
        pack = brand_setup_pack(str(self.asset_root / "does-not-exist"))
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_real_repo_assets_validate(self):
        real = Path(__file__).resolve().parents[2] / "docs" / "profile-drafts"
        if not real.is_dir():
            self.skipTest("docs/profile-drafts not present")
        pack = brand_setup_pack(str(real))
        result = validate_pack(pack)
        self.assertEqual(result["errors"], [])
        self.assertEqual(result["status"], "OK")
        for entry in pack["channels"].values():
            self.assertEqual(len(entry["highlights"]), 4)
            self.assertTrue(entry["bio_options"])
            self.assertNotIn("Official", entry["bio_options"][0])


if __name__ == "__main__":
    unittest.main()
