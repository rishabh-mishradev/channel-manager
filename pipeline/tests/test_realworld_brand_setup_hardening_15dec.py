"""
Tests for realworld_brand_setup.py hardening (15-Dec).
Uses only stdlib unittest and temporary directories.
Covers every probe gap plus valid pack, real-shape bios/highlights,
missing root, duplicate sha, wrong dims, malformed shapes, fake PNG
variants, symlink escape, secret/overlong bio, publishing_permission True,
truthy owner approval, wrong handle/link verified, markdown injection,
write overwrite/symlink/partial safety.
Tests are offline and network-zero; no reliance on repo assets except
optional skip.
"""

import binascii
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from pipeline.realworld_brand_setup import (
    brand_setup_pack,
    validate_pack,
    render_setup_checklist_md,
    write_outputs,
    read_png_dimensions,
    sha256_file,
    find_asset,
    find_highlights,
    parse_bios,
    CHANNELS,
    EXPECTED_DIMENSIONS,
    MAX_BIO_LENGTH,
)


def _crc32(data: bytes) -> bytes:
    """Compute PNG chunk CRC."""
    return (binascii.crc32(data) & 0xFFFFFFFF).to_bytes(4, "big")


def make_fake_png(path: str, width: int, height: int,
                  valid_crc: bool = True,
                  include_idat: bool = True,
                  include_iend: bool = True,
                  extra_chunks: list = None,
                  trailing_junk: bytes = b"",
                  bit_depth: int = 8,
                  color_type: int = 6,
                  compression: int = 0,
                  filter_method: int = 0,
                  interlace: int = 0,
                  corrupt_ihdr_len: bool = False,
                  duplicate_ihdr: bool = False,
                  missing_ihdr: bool = False) -> None:
    """Create a PNG file with given dimensions and options.

    Default: valid CRCs, IDAT chunk (with valid zlib data), IEND chunk,
    and a unique tEXt chunk placed AFTER IHDR and BEFORE IDAT (so IEND is
    truly final). Options allow creating intentionally malformed variants.

    For absurd dimensions (width*height > 10M), interlaced images, or
    invalid color types, a tiny valid zlib stream is used instead of
    allocating raw scanline data — this prevents OOM and KeyError in
    tests that probe invalid-parameter rejection.
    """
    sig = b"\x89PNG\r\n\x1a\n"
    chunks = []

    # IHDR
    if not missing_ihdr:
        ihdr_data = (
            width.to_bytes(4, "big")
            + height.to_bytes(4, "big")
            + bytes([bit_depth, color_type, compression, filter_method, interlace])
        )
        if corrupt_ihdr_len:
            ihdr_len = (12).to_bytes(4, "big")
        else:
            ihdr_len = (13).to_bytes(4, "big")
        ihdr_type = b"IHDR"
        ihdr_crc = _crc32(ihdr_type + ihdr_data) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(ihdr_len + ihdr_type + ihdr_data + ihdr_crc)
        if duplicate_ihdr:
            chunks.append(ihdr_len + ihdr_type + ihdr_data + ihdr_crc)

    # Unique tEXt chunk (after IHDR, before IDAT)
    text = b"fixture\x00" + os.path.basename(str(path)).encode()
    text_chunk = (
        len(text).to_bytes(4, "big")
        + b"tEXt" + text
        + _crc32(b"tEXt" + text)
    )
    chunks.append(text_chunk)

    # IDAT
    if include_idat:
        if (interlace != 0 or width * height > 10_000_000
                or color_type not in (0, 2, 3, 4, 6)):
            # Absurd dims, interlaced, or invalid color type: write a tiny
            # valid zlib stream. Validator rejects based on dims/interlace/
            # color type before scanline check.
            compressed = zlib.compress(b"\x00")
        else:
            channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
            bits_per_pixel = bit_depth * channels
            bytes_per_row = (width * bits_per_pixel + 7) // 8
            row_data = b"\x00" + b"\x00" * bytes_per_row
            raw = row_data * height
            compressed = zlib.compress(raw)
        idat_type = b"IDAT"
        idat_len = len(compressed).to_bytes(4, "big")
        idat_crc = _crc32(idat_type + compressed) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(idat_len + idat_type + compressed + idat_crc)

    # Extra chunks
    if extra_chunks:
        for chunk in extra_chunks:
            chunks.append(chunk)

    # IEND (truly final)
    if include_iend:
        iend_len = (0).to_bytes(4, "big")
        iend_type = b"IEND"
        iend_crc = _crc32(iend_type) if valid_crc else b"\x00\x00\x00\x00"
        chunks.append(iend_len + iend_type + iend_crc)

    with open(path, "wb") as f:
        f.write(sig)
        for c in chunks:
            f.write(c)
        f.write(trailing_junk)


class TestPngValidation(unittest.TestCase):
    """Tests for read_png_dimensions strict validation."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_valid_png(self):
        p = self.dir / "valid.png"
        make_fake_png(str(p), 1080, 1080)
        self.assertEqual(read_png_dimensions(str(p)), (1080, 1080))

    def test_fake_24byte_png_rejected(self):
        p = self.dir / "fake.png"
        data = b"\x89PNG\r\n\x1a\n" + b"JUNKJUNK" + (1080).to_bytes(4, "big") + (1080).to_bytes(4, "big")
        p.write_bytes(data)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_ihdr_rejected(self):
        p = self.dir / "no_ihdr.png"
        make_fake_png(str(p), 1080, 1080, missing_ihdr=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_idat_rejected(self):
        p = self.dir / "no_idat.png"
        make_fake_png(str(p), 1080, 1080, include_idat=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_missing_iend_rejected(self):
        p = self.dir / "no_iend.png"
        make_fake_png(str(p), 1080, 1080, include_iend=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_trailing_junk_rejected(self):
        p = self.dir / "trailing.png"
        make_fake_png(str(p), 1080, 1080, trailing_junk=b"JUNK")
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_bad_crc_rejected(self):
        p = self.dir / "bad_crc.png"
        make_fake_png(str(p), 1080, 1080, valid_crc=False)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_zero_dimensions_rejected(self):
        p = self.dir / "zero.png"
        make_fake_png(str(p), 0, 1080)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_huge_dimensions_rejected(self):
        # Must not OOM: fixture uses tiny IDAT for absurd dims.
        p = self.dir / "huge.png"
        make_fake_png(str(p), 0x7FFFFFFF + 1, 1080)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_over_cap_dimensions_rejected(self):
        # 5000x5000 exceeds MAX_ASSET_WIDTH/HEIGHT (4096)
        p = self.dir / "overcap.png"
        make_fake_png(str(p), 5000, 5000)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_corrupt_ihdr_length_rejected(self):
        p = self.dir / "bad_ihdr_len.png"
        make_fake_png(str(p), 1080, 1080, corrupt_ihdr_len=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_duplicate_ihdr_rejected(self):
        p = self.dir / "dup_ihdr.png"
        make_fake_png(str(p), 1080, 1080, duplicate_ihdr=True)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_bit_depth_rejected(self):
        p = self.dir / "bad_depth.png"
        make_fake_png(str(p), 1080, 1080, bit_depth=3)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_color_type_rejected(self):
        p = self.dir / "bad_color.png"
        make_fake_png(str(p), 1080, 1080, color_type=5)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_compression_rejected(self):
        p = self.dir / "bad_comp.png"
        make_fake_png(str(p), 1080, 1080, compression=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_filter_rejected(self):
        p = self.dir / "bad_filter.png"
        make_fake_png(str(p), 1080, 1080, filter_method=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_invalid_interlace_rejected(self):
        p = self.dir / "bad_interlace.png"
        make_fake_png(str(p), 1080, 1080, interlace=2)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_interlaced_rejected_for_brand_assets(self):
        p = self.dir / "interlaced.png"
        make_fake_png(str(p), 1080, 1080, interlace=1)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_truncated_chunk_rejected(self):
        p = self.dir / "truncated.png"
        make_fake_png(str(p), 1080, 1080)
        data = p.read_bytes()
        p.write_bytes(data[:len(data) - 5])
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_symlink_rejected(self):
        real = self.dir / "real.png"
        make_fake_png(str(real), 1080, 1080)
        link = self.dir / "link.png"
        try:
            os.symlink(real, link)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            read_png_dimensions(str(link))

    def test_file_size_cap_sparse(self):
        # Sparse-truncate to >20MB without writing 20MB.
        p = self.dir / "big.png"
        with open(p, "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")
            f.truncate(21 * 1024 * 1024)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_compression_bomb_rejected(self):
        # Valid IHDR for 1080x1080 but IDAT decompresses to far more than
        # expected scanline size. Must be rejected without OOM.
        p = self.dir / "bomb.png"
        sig = b"\x89PNG\r\n\x1a\n"
        ihdr_data = (1080).to_bytes(4, "big") + (1080).to_bytes(4, "big") + bytes([8, 6, 0, 0, 0])
        chunks = []
        chunks.append((13).to_bytes(4, "big") + b"IHDR" + ihdr_data + _crc32(b"IHDR" + ihdr_data))
        # zlib bomb: compress 100MB of zeros
        bomb = zlib.compress(b"\x00" * (100 * 1024 * 1024))
        chunks.append(len(bomb).to_bytes(4, "big") + b"IDAT" + bomb + _crc32(b"IDAT" + bomb))
        chunks.append((0).to_bytes(4, "big") + b"IEND" + _crc32(b"IEND"))
        with open(p, "wb") as f:
            f.write(sig)
            for c in chunks:
                f.write(c)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))


class TestBrandSetupPack(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)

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

    def test_valid_pack_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")
        self.assertEqual(result["errors"], [])

    def test_pack_structure(self):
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
            ig = entry["instagram_setup_spec"]
            self.assertEqual(ig["handle_status"], "NOT_VERIFIED")
            self.assertIs(ig["owner_approval_required"], True)

    def test_missing_asset_blocked(self):
        (self.asset_root / "snapbakchod-profile.png").unlink()
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("missing profile" in e for e in result["errors"]))

    def test_duplicate_sha_fails(self):
        src = self.asset_root / "snapbakchod-profile.png"
        dst = self.asset_root / "ramtechlabs-profile.png"
        dst.write_bytes(src.read_bytes())
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Duplicate sha256" in e for e in result["errors"]))

    def test_duplicate_path_fails(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["banner"]["path"] = (
            pack["channels"]["snapbakchod"]["profile"]["path"])
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("Duplicate path" in e for e in result["errors"]))

    def test_wrong_poster_dimensions_blocked(self):
        make_fake_png(self.asset_root / "framewala-poster-1080x1350.png", 800, 800)
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("instagram_preview dimensions" in e
                            for e in result["errors"]))

    def test_missing_asset_root_blocked_not_crash(self):
        pack = brand_setup_pack(str(self.asset_root / "does-not-exist"))
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_named_highlights_and_real_profile_format(self):
        for i, name in enumerate(["comedy", "gaana", "shayari", "student"], 1):
            (self.asset_root / f"snapbakchod-highlight-{i}.png").rename(
                self.asset_root / f"snapbakchod-highlight-{name}.png")
        (self.asset_root / "PROFILE-DRAFTS.md").write_text(
            "## 1. SnapBakchod (@snapbakchod / YouTube SnapBakchod)\n"
            "- Naam: SnapBakchod\n"
            "- Bio (IG): Student life | Comedy\n"
            "  Roz nayi reel\n"
            "- Category: Entertainment\n\n"
            "## 2. RamTech (@ramtechlabs / YouTube RamTechLabs)\n"
            "- Naam: RamTech\n"
            "- Bio (IG): Website demos | App demos\n"
            "  Business software demos\n"
            "- Category: Technology / Business Software\n\n"
            "## 3. FrameWala (@framewala.editing / YouTube FrameWala)\n"
            "- Naam: FrameWala\n"
            "- Bio (IG): Editing | Before/After\n"
            "  Reels & shorts\n"
            "- Category: Video Editing\n\n"
            "## Lagane ka kram\n- ye bio nahi hai\n", encoding="utf-8")
        pack = brand_setup_pack(str(self.asset_root))
        snap = pack["channels"]["snapbakchod"]
        self.assertEqual(len(snap["highlights"]), 4)
        self.assertEqual(snap["bio_options"], ["Student life | Comedy Roz nayi reel"])
        self.assertEqual(validate_pack(pack)["status"], "OK")

    def test_malformed_pack_shapes_never_crash(self):
        result = validate_pack([])
        self.assertEqual(result["status"], "BLOCKED")
        result = validate_pack({"meta": {}, "channels": []})
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["highlights"] = "not-a-list"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = "not-a-list"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_combined_mutations_report_multiple_errors(self):
        """Mutate multiple independent aspects; expect errors for ALL of them."""
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle"] = "@wrong"
        pack["channels"]["snapbakchod"]["bio_options"] = ["api_key=sk-abcdefghijklmnop"]
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (800, 800)
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        errors = "\n".join(result["errors"])
        self.assertIn("publishing_permission", errors)
        self.assertIn("handle must be", errors)
        self.assertIn("secret", errors)
        self.assertIn("dimensions", errors)

    def test_publishing_permission_true_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("publishing_permission" in e for e in result["errors"]))

    def test_owner_approval_truthy_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["owner_approval_required"] = "true"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("owner_approval_required" in e for e in result["errors"]))

    def test_owner_approval_false_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["owner_approval_required"] = False
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_handle_status_verified_without_evidence_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle_status"] = "VERIFIED"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("handle_status" in e for e in result["errors"]))

    def test_link_status_verified_without_evidence_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["link_status"] = "VERIFIED"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("link_status" in e for e in result["errors"]))

    def test_wrong_handle_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["handle"] = "@wrong"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("handle must be" in e for e in result["errors"]))

    def test_wrong_display_name_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["display_name"] = "Wrong"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("display_name must be" in e for e in result["errors"]))

    def test_unknown_channel_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["unknown"] = pack["channels"]["snapbakchod"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("unknown channels" in e for e in result["errors"]))

    def test_missing_channel_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        del pack["channels"]["snapbakchod"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("missing channels" in e for e in result["errors"]))

    def test_sha256_malformed_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["sha256"] = "abc"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("sha256" in e for e in result["errors"]))

    def test_dimensions_bool_float_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (True, 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = (1080.0, 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["dimensions"] = ("1080", 1080)
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_exists_false_string_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["profile"]["exists"] = "false"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_bio_secret_like_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["my api_key=sk-abcdefghijklmnop"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("secret" in e for e in result["errors"]))

    def test_bio_overlong_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * (MAX_BIO_LENGTH + 1)]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any(str(MAX_BIO_LENGTH) in e for e in result["errors"]))

    def test_bio_500_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * 500]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_bio_150_chars_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["x" * MAX_BIO_LENGTH]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")

    def test_bio_control_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["bad\x00bio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("control" in e for e in result["errors"]))

    def test_bio_bidi_chars_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["bad\u202ebio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("bidi" in e for e in result["errors"]))

    def test_bio_duplicate_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["same bio", "same bio"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertTrue(any("duplicate" in e.lower() for e in result["errors"]))

    def test_bio_empty_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = []
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_no_invented_bio_fallback(self):
        (self.asset_root / "PROFILE-DRAFTS.md").unlink()
        pack = brand_setup_pack(str(self.asset_root))
        for ch in CHANNELS:
            self.assertEqual(pack["channels"][ch]["bio_options"], [])
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_symlink_asset_rejected(self):
        target = self.asset_root / "snapbakchod-profile.png"
        target.unlink()  # remove regular file created in setUp
        outside = Path(self.tmp.name) / "outside.png"
        make_fake_png(str(outside), 1080, 1080)
        try:
            os.symlink(outside, target)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        self.assertIsNone(find_asset(str(self.asset_root), "snapbakchod", "profile"))
        pack = brand_setup_pack(str(self.asset_root))
        self.assertFalse(pack["channels"]["snapbakchod"]["profile"]["exists"])
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_symlink_parent_dir_rejected(self):
        real_root = Path(self.tmp.name) / "real-drafts"
        real_root.mkdir()
        for f in os.listdir(self.asset_root):
            shutil.copy2(self.asset_root / f, real_root / f)
        link_root = Path(self.tmp.name) / "link-drafts"
        try:
            os.symlink(real_root, link_root)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        self.assertIsNone(find_asset(str(link_root), "snapbakchod", "profile"))
        pack = brand_setup_pack(str(link_root))
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_parse_bios_control_chars_skipped(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- bad\x00bio\n", encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_secret_skipped(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- api_key=sk-abcdefghijklmnop\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_duplicate_removed(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text("## SnapBakchod @snapbakchod\n- Same bio\n- same bio\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], ["Same bio"])

    def test_parse_bios_overlong_skipped_not_truncated(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        long_bio = "x" * (MAX_BIO_LENGTH + 50)
        md.write_text(f"## SnapBakchod @snapbakchod\n- {long_bio}\n",
                      encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_overlong_continuation_discards_bio(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        first = "x" * (MAX_BIO_LENGTH - 10)
        second = "y" * 30
        md.write_text(
            f"## SnapBakchod @snapbakchod\n- {first}\n  {second}\n",
            encoding="utf-8")
        bios = parse_bios(str(md))
        self.assertEqual(bios["snapbakchod"], [])

    def test_parse_bios_symlink_rejected(self):
        target = self.asset_root / "PROFILE-DRAFTS.md"
        target.unlink()  # remove regular file created in setUp
        outside = Path(self.tmp.name) / "outside.md"
        outside.write_text("## SnapBakchod @snapbakchod\n- Bio\n", encoding="utf-8")
        try:
            os.symlink(outside, target)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        bios = parse_bios(str(target))
        self.assertEqual(bios["snapbakchod"], [])

    def test_channel_claims_neutralized(self):
        for ch, info in CHANNELS.items():
            self.assertNotIn("Memes", info["content_pillars"])
            self.assertNotIn("Pop culture", info["content_pillars"])
            self.assertNotIn("Gadget reviews", info["content_pillars"])
            self.assertNotIn("Client work", info["content_pillars"])
            self.assertNotIn("5x/week", info["posting_frequency_proposal"])
            self.assertNotIn("3x/week", info["posting_frequency_proposal"])
            self.assertNotIn("4x/week", info["posting_frequency_proposal"])
            self.assertNotIn("All content original", info["rights_notes"])
            self.assertNotIn("personal testing", info["rights_notes"])
            self.assertNotIn("client permission", info["rights_notes"])

    def test_stale_invented_claims_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["content_pillars"] = ["Memes", "Pop culture"]
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["ramtechlabs"]["instagram_setup_spec"]["posting_frequency_proposal"] = "3x/week"
        result = validate_pack(pack)
        self.assertEqual(result["status"], "BLOCKED")

    def test_circular_crop_safe_area_not_verified(self):
        pack = brand_setup_pack(str(self.asset_root))
        result = validate_pack(pack)
        self.assertEqual(result["status"], "OK")
        for ch in CHANNELS:
            self.assertEqual(result["checks"][f"{ch}_circular_crop_safe"], "NOT_VERIFIED")
            self.assertEqual(result["checks"][f"{ch}_safe_area_central_text"], "NOT_VERIFIED")
        self.assertTrue(result["checks"]["visual_owner_check_required"])


class TestRenderChecklist(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)
        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n- Bio one\n\n"
            "## RamTech @ramtechlabs\n- Bio one\n\n"
            "## FrameWala @framewala.editing\n- Bio one\n",
            encoding="utf-8",
        )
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

    def test_render_ok(self):
        pack = brand_setup_pack(str(self.asset_root))
        md = render_setup_checklist_md(pack)
        self.assertIn("# Brand Setup Checklist", md)
        self.assertIn("RamTech contact route is NOT_VERIFIED", md)
        self.assertIn("Circular crop safe: NOT_VERIFIED", md)
        self.assertIn("Safe-area central text: NOT_VERIFIED", md)

    def test_render_malformed_pack_raises(self):
        with self.assertRaises(ValueError):
            render_setup_checklist_md([])
        with self.assertRaises(ValueError):
            render_setup_checklist_md({"meta": {}, "channels": {}})
        pack = brand_setup_pack(str(self.asset_root))
        del pack["channels"]["snapbakchod"]
        with self.assertRaises(ValueError):
            render_setup_checklist_md(pack)

    def test_render_escapes_markdown_injection(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["**bold** [link](http://evil.com) `code`"]
        md = render_setup_checklist_md(pack)
        self.assertIn("\\*\\*bold\\*\\*", md)
        self.assertIn("\\[link\\]", md)
        self.assertNotIn("[link](http://evil.com)", md)

    def test_render_redacts_secrets(self):
        pack = brand_setup_pack(str(self.asset_root))
        # Variants that the SECRET_PATTERNS actually claim:
        # - api_key=... (underscore form, pattern 1)
        # - api-key=... (hyphen form, pattern 1)
        # - password = ... (spaces around =, pattern 1)
        # - bearer <long token> (pattern 8)
        # - URL userinfo (pattern 7)
        secrets = [
            "my api_key=sk-abcdefghijklmnop",
            "api-key=secret123",
            "password = hunter2",
            "bearer " "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THs48",
            "https://user:pass@example.com",
        ]
        for secret in secrets:
            pack["channels"]["snapbakchod"]["bio_options"] = [secret]
            md = render_setup_checklist_md(pack)
            # Secret value must never appear in rendered output.
            self.assertNotIn(secret, md)
            # Visible [REDACTED] marker must appear.
            self.assertIn("[REDACTED]", md)
        # Spot-check specific sensitive substrings are absent.
        md = render_setup_checklist_md(pack)
        self.assertNotIn("sk-abcdefghijklmnop", md)
        self.assertNotIn("secret123", md)
        self.assertNotIn("hunter2", md)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9", md)
        self.assertNotIn("user:pass", md)

    def test_render_escapes_html(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["<script>alert('xss')</script>"]
        md = render_setup_checklist_md(pack)
        self.assertNotIn("<script>", md)

    def test_render_does_not_mangle_normal_punctuation(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["Student life | Comedy. Roz nayi reel — 2024"]
        md = render_setup_checklist_md(pack)
        self.assertIn("Student life | Comedy. Roz nayi reel — 2024", md)


class TestWriteOutputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)
        profile_md = self.asset_root / "PROFILE-DRAFTS.md"
        profile_md.write_text(
            "# Profile Drafts\n\n"
            "## SnapBakchod @snapbakchod\n- Bio one\n\n"
            "## RamTech @ramtechlabs\n- Bio one\n\n"
            "## FrameWala @framewala.editing\n- Bio one\n",
            encoding="utf-8",
        )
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

    def test_write_outputs_creates_files(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output" / "brand-setup"
        written = write_outputs(pack, str(out_dir))
        self.assertTrue(Path(written["manifest"]).exists())
        self.assertTrue(Path(written["checklist"]).exists())
        with open(written["manifest"], "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("copy_plan", manifest)
        for item in manifest["copy_plan"]:
            self.assertTrue(item["destination"].startswith(str(out_dir)))

    def test_write_outputs_refuses_blocked_pack(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["meta"]["publishing_permission"] = True
        out_dir = Path(self.tmp.name) / "output2"
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertFalse((out_dir / "manifest.json").exists())
        self.assertFalse((out_dir / "setup-checklist.md").exists())

    def test_write_outputs_refuses_symlink_overwrite(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output3"
        out_dir.mkdir()
        target = Path(self.tmp.name) / "target.json"
        target.write_text("{}")
        try:
            os.symlink(target, out_dir / "manifest.json")
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertTrue(os.path.islink(out_dir / "manifest.json"))

    def test_write_outputs_refuses_symlink_output_dir(self):
        pack = brand_setup_pack(str(self.asset_root))
        real_dir = Path(self.tmp.name) / "real-out"
        real_dir.mkdir()
        link_dir = Path(self.tmp.name) / "link-out"
        try:
            os.symlink(real_dir, link_dir)
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            write_outputs(pack, str(link_dir))

    def test_write_outputs_atomic_no_partial(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output4"
        out_dir.mkdir()
        (out_dir / "manifest.json").write_text("old")
        written = write_outputs(pack, str(out_dir))
        self.assertTrue(Path(written["manifest"]).exists())
        self.assertTrue(Path(written["checklist"]).exists())
        with open(written["manifest"], "r", encoding="utf-8") as f:
            manifest = json.load(f)
        self.assertIn("copy_plan", manifest)

    def test_write_outputs_overwrites_existing_regular_files(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "output-overwrite"
        out_dir.mkdir()
        (out_dir / "manifest.json").write_text("old manifest")
        (out_dir / "setup-checklist.md").write_text("old checklist")
        written = write_outputs(pack, str(out_dir))
        self.assertIn("copy_plan", json.loads(Path(written["manifest"]).read_text()))

    def test_write_outputs_no_secrets_in_manifest(self):
        # Secret-like bio makes the pack BLOCKED; write_outputs must refuse.
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["bio_options"] = ["api_key=sk-abcdefghijklmnop"]
        out_dir = Path(self.tmp.name) / "output5"
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertFalse((out_dir / "manifest.json").exists())
        self.assertFalse((out_dir / "setup-checklist.md").exists())

        # Valid pack writes manifest/checklist; neither contains the secret.
        pack2 = brand_setup_pack(str(self.asset_root))
        out_dir2 = Path(self.tmp.name) / "output5b"
        written = write_outputs(pack2, str(out_dir2))
        manifest_text = Path(written["manifest"]).read_text(encoding="utf-8")
        checklist_text = Path(written["checklist"]).read_text(encoding="utf-8")
        self.assertNotIn("sk-abcdefghijklmnop", manifest_text)
        self.assertNotIn("sk-abcdefghijklmnop", checklist_text)


class TestRealRepoAssets(unittest.TestCase):
    """Optional test against real repo assets (skips if not present)."""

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
            for bio in entry["bio_options"]:
                self.assertNotIn("Official", bio)


class TestApplyAdapt(unittest.TestCase):
    """Apply-lane adapt: draft ke chhute hue case."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.asset_root = Path(self.tmp.name) / "docs" / "profile-drafts"
        self.asset_root.mkdir(parents=True)
        (self.asset_root / "PROFILE-DRAFTS.md").write_text(
            "## SnapBakchod @snapbakchod\n- Bio one\n\n"
            "## RamTech @ramtechlabs\n- Bio one\n\n"
            "## FrameWala @framewala.editing\n- Bio one\n",
            encoding="utf-8")
        for prefix in ("snapbakchod", "ramtechlabs", "framewala"):
            make_fake_png(self.asset_root / f"{prefix}-profile.png", 1080, 1080)
            make_fake_png(self.asset_root / f"{prefix}-youtube-banner-2560x1440.png", 2560, 1440)
            make_fake_png(self.asset_root / f"{prefix}-poster-1080x1350.png", 1080, 1350)
            make_fake_png(self.asset_root / f"{prefix}-highlight-1.png", 1080, 1080)

    def tearDown(self):
        self.tmp.cleanup()

    def test_png_first_chunk_must_be_ihdr(self):
        p = Path(self.tmp.name) / "text_first.png"
        make_fake_png(str(p), 1080, 1080)
        data = p.read_bytes()
        text = b"fixture\x00x"
        chunk = len(text).to_bytes(4, "big") + b"tEXt" + text + _crc32(b"tEXt" + text)
        p.write_bytes(data[:8] + chunk + data[8:])
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_palette_png_without_plte_rejected(self):
        p = Path(self.tmp.name) / "palette.png"
        make_fake_png(str(p), 1080, 1080, color_type=3)
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_png_bad_filter_byte_rejected(self):
        p = Path(self.tmp.name) / "filter.png"
        ihdr = (4).to_bytes(4, "big") + (2).to_bytes(4, "big") + bytes([8, 6, 0, 0, 0])
        raw = (b"\x63" + b"\x00" * 16) * 2  # filter 99, size sahi
        comp = zlib.compress(raw)
        p.write_bytes(
            b"\x89PNG\r\n\x1a\n"
            + (13).to_bytes(4, "big") + b"IHDR" + ihdr + _crc32(b"IHDR" + ihdr)
            + len(comp).to_bytes(4, "big") + b"IDAT" + comp + _crc32(b"IDAT" + comp)
            + (0).to_bytes(4, "big") + b"IEND" + _crc32(b"IEND"))
        with self.assertRaises(ValueError):
            read_png_dimensions(str(p))

    def test_parse_bios_invalid_candidate_preserves_previous(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text(
            "## SnapBakchod @snapbakchod\n"
            "- Pehla bio\n"
            "- Dusra bio\n"
            "  api_key=sk-abcdefghijklmnop\n"
            "- api_key=sk-abcdefghijklmnop\n"
            "  ye continuation kahin nahi judni chahiye\n",
            encoding="utf-8")
        self.assertEqual(parse_bios(str(md))["snapbakchod"], ["Pehla bio"])

    def test_parse_bios_empty_bio_ig_next_line_is_bio(self):
        md = self.asset_root / "PROFILE-DRAFTS.md"
        md.write_text(
            "## SnapBakchod @snapbakchod\n- Bio (IG):\n  Asli bio line\n",
            encoding="utf-8")
        self.assertEqual(parse_bios(str(md))["snapbakchod"], ["Asli bio line"])

    def test_find_asset_glob_injection_rejected(self):
        self.assertIsNone(find_asset(str(self.asset_root), "snapbakchod", "*"))
        self.assertIsNone(find_asset(str(self.asset_root), "snapbakchod", "../profile"))

    def test_render_not_verified_not_mangled_and_ig_secret_redacted(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["instagram_setup_spec"]["category"] = \
            "api_key=sk-abcdefghijklmnop"
        md = render_setup_checklist_md(pack)
        self.assertIn("NOT_VERIFIED", md)
        self.assertNotIn("NOT\\_VERIFIED", md)
        self.assertNotIn("sk-abcdefghijklmnop", md)
        self.assertIn("[REDACTED]", md)
        self.assertIn("FrameWala is FINAL", md)

    def test_validate_brand_spec_drift_blocked(self):
        pack = brand_setup_pack(str(self.asset_root))
        pack["channels"]["snapbakchod"]["brand_spec"]["colors"] = ["#000000"]
        self.assertEqual(validate_pack(pack)["status"], "BLOCKED")

    def test_write_checklist_symlink_no_partial_manifest(self):
        pack = brand_setup_pack(str(self.asset_root))
        out_dir = Path(self.tmp.name) / "out-partial"
        out_dir.mkdir()
        (out_dir / "manifest.json").write_text("old manifest")
        target = Path(self.tmp.name) / "target.md"
        target.write_text("target")
        try:
            os.symlink(target, out_dir / "setup-checklist.md")
        except (OSError, NotImplementedError) as e:
            self.skipTest(f"symlink not supported: {e}")
        with self.assertRaises(ValueError):
            write_outputs(pack, str(out_dir))
        self.assertEqual((out_dir / "manifest.json").read_text(), "old manifest")
        self.assertEqual(target.read_text(), "target")


if __name__ == "__main__":
    unittest.main()
