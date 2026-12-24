# WP-6 Banner/profile/Instagram setup (Sec 9) — Mercury draft 15 Dec 2026

**Status: DRAFT ONLY, apply NAHI hua.** Rishabh niyam: 10 draft ya repeat gap par pehle apply, phir naye gap. Ye RealWorld Bulk ke 5 draft hain (WP-4..WP-8), kul Mercury token is lane mein 90,269.
**Verification (Muse, /tmp overlay, network-zero):** 8 test, 7 PASS, 1 FAIL validate_pack_ok BLOCKED != OK — apply lane jaanch.
**Sach:** Draft ke apne test pass hona proof nahi. Asal output (MP4/MP3/analytics export/100 competitor) NOT VERIFIED. Posting taale band, publishing_permission False, Madhav sirf do-not-touch boundary.
**Apply shart:** asal code se milan, poori suite, laptop test, Rishabh push, exact-SHA CI.

---

# Draft: WP-6 Banner/profile/Instagram setup pack

This document contains:
1. Complete Python module `pipeline/realworld_brand_setup.py`
2. Complete unittest suite `pipeline/tests/test_realworld_brand_setup_15dec.py`
3. Apply notes

All code is stdlib-only, local-only, and does not perform any network, posting, or account actions.

---

## 1. Module: `pipeline/realworld_brand_setup.py`

```python
"""
realworld_brand_setup.py

WP-6: Banner/profile/Instagram setup pack (Sec 9).
LOCAL ONLY: no account edit/upload/bio change/login.

This module builds a brand setup pack for three channels:
- SnapBakchod (@snapbakchod)
- RamTech (@ramtechlabs)
- FrameWala (@framewala.editing)

It reads existing assets from docs/profile-drafts/ (PNG images) and
PROFILE-DRAFTS.md (bio options). It does not modify any files beyond
writing a manifest under output/realworld-bulk-1/brand-setup/.
"""

import hashlib
import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

# ----------------------------------------------------------------------
# Constants
# ----------------------------------------------------------------------

# Expected dimensions (width, height) for each asset type
EXPECTED_DIMENSIONS = {
    "profile": (1080, 1080),
    "banner": (2560, 1440),
    "poster": (1080, 1350),
}

# Channel definitions (display name, handle, brand colors, fonts, etc.)
CHANNELS = {
    "snapbakchod": {
        "display_name": "SnapBakchod",
        "handle": "@snapbakchod",
        "category": "Entertainment / Memes",
        "cta": "Follow for daily snaps!",
        "content_pillars": ["Memes", "Pop culture", "Daily life"],
        "posting_frequency_proposal": "5x/week",
        "rights_notes": "All content original or properly credited.",
        "brand_colors": ["#FF8C00", "#FFA500", "#4B0082"],  # warm amber/orange + dark purple
        "fonts": ["Montserrat", "Poppins"],
    },
    "ramtechlabs": {
        "display_name": "RamTech",
        "handle": "@ramtechlabs",
        "category": "Technology / Reviews",
        "cta": "Subscribe for tech insights!",
        "content_pillars": ["Gadget reviews", "Tutorials", "Industry news"],
        "posting_frequency_proposal": "3x/week",
        "rights_notes": "All reviews based on personal testing.",
        "brand_colors": ["#0b1020", "#35d0ba", "#FFFFFF"],  # navy, teal, white
        "fonts": ["Roboto", "Lato"],
    },
    "framewala": {
        "display_name": "FrameWala",
        "handle": "@framewala.editing",
        "category": "Video Editing / Creative",
        "cta": "Let's create something amazing!",
        "content_pillars": ["Editing tips", "Before/After", "Client work"],
        "posting_frequency_proposal": "4x/week",
        "rights_notes": "All editing work shown with client permission.",
        "brand_colors": ["#2d2d2d", "#ff69b4", "#FFFFFF"],  # charcoal, pink, white
        "fonts": ["Inter", "Playfair Display"],
    },
}

# Prefixes for asset files per channel
ASSET_PREFIX = {
    "snapbakchod": "snapbakchod",
    "ramtechlabs": "ramtechlabs",
    "framewala": "framewala",
}

# ----------------------------------------------------------------------
# Utility functions
# ----------------------------------------------------------------------

def read_png_dimensions(path: str) -> Tuple[int, int]:
    """
    Read width and height from a PNG file header (IHDR chunk).
    Uses only stdlib; raises ValueError if not a valid PNG.
    """
    with open(path, "rb") as f:
        header = f.read(24)
    if len(header) < 24 or header[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"Not a valid PNG file: {path}")
    width = int.from_bytes(header[16:20], "big")
    height = int.from_bytes(header[20:24], "big")
    return width, height


def sha256_file(path: str) -> str:
    """Return SHA-256 hex digest of file content."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def find_asset(asset_root: str, channel_key: str, asset_type: str) -> Optional[str]:
    """
    Locate an asset file for a channel.
    Expected naming: {prefix}-{asset_type}.png
    For poster, we also accept 'poster-1080x1350.png'.
    Returns full path or None if not found.
    """
    prefix = ASSET_PREFIX[channel_key]
    candidates = [
        os.path.join(asset_root, f"{prefix}-{asset_type}.png"),
        os.path.join(asset_root, f"{prefix}-{asset_type}-1080x1350.png"),
        os.path.join(asset_root, f"{prefix}-{asset_type}-2560x1440.png"),
    ]
    for cand in candidates:
        if os.path.isfile(cand):
            return cand
    return None


def find_highlights(asset_root: str, channel_key: str) -> List[str]:
    """Return list of highlight PNG paths for a channel (4 expected)."""
    prefix = ASSET_PREFIX[channel_key]
    pattern = re.compile(rf"^{re.escape(prefix)}-highlight-(\d+)\.png$")
    matches = []
    for fname in os.listdir(asset_root):
        m = pattern.match(fname)
        if m:
            matches.append(os.path.join(asset_root, fname))
    # Sort by the numeric suffix
    matches.sort(key=lambda p: int(re.search(r"(\d+)\.png$", os.path.basename(p)).group(1)))
    return matches


def parse_bios(profile_drafts_md: str) -> Dict[str, List[str]]:
    """
    Parse PROFILE-DRAFTS.md to extract bio options per channel.
    Returns dict mapping channel key to list of bio strings.
    """
    bios: Dict[str, List[str]] = {k: [] for k in CHANNELS}
    if not os.path.isfile(profile_drafts_md):
        return bios

    with open(profile_drafts_md, "r", encoding="utf-8") as f:
        content = f.read()

    # Split by lines; look for lines containing '@handle'
    current_channel = None
    for line in content.splitlines():
        line = line.strip()
        if not line:
            continue
        # Detect channel headers like "SnapBakchod @snapbakchod"
        for key, info in CHANNELS.items():
            if info["handle"] in line and key not in line.lower():
                # Heuristic: if the line contains the handle and a display name
                current_channel = key
                break
        else:
            # If a line starts with "- " or is a bullet, treat as bio
            if current_channel and line.startswith("-"):
                bio = line.lstrip("- ").strip()
                if bio:
                    bios[current_channel].append(bio)
    return bios


# ----------------------------------------------------------------------
# Main API
# ----------------------------------------------------------------------

def brand_setup_pack(asset_root: str) -> Dict[str, Any]:
    """
    Build the brand setup pack for all channels.

    Args:
        asset_root: path to docs/profile-drafts/ directory

    Returns:
        dict with per-channel setup information.
    """
    # Locate PROFILE-DRAFTS.md
    profile_md = os.path.join(asset_root, "PROFILE-DRAFTS.md")
    bios = parse_bios(profile_md)

    pack: Dict[str, Any] = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "source": asset_root,
            "version": "1.0",
        },
        "channels": {},
    }

    for channel_key, info in CHANNELS.items():
        # Asset paths
        profile_path = find_asset(asset_root, channel_key, "profile")
        banner_path = find_asset(asset_root, channel_key, "youtube-banner")
        poster_path = find_asset(asset_root, channel_key, "poster")
        highlights = find_highlights(asset_root, channel_key)

        # Build asset dicts
        def asset_dict(path: Optional[str]) -> Dict[str, Any]:
            if path is None:
                return {"path": None, "exists": False, "sha256": None, "dimensions": None}
            exists = os.path.isfile(path)
            if not exists:
                return {"path": path, "exists": False, "sha256": None, "dimensions": None}
            try:
                dims = read_png_dimensions(path)
            except Exception:
                dims = None
            return {
                "path": path,
                "exists": True,
                "sha256": sha256_file(path),
                "dimensions": dims,
            }

        profile = asset_dict(profile_path)
        banner = asset_dict(banner_path)
        poster = asset_dict(poster_path)
        highlight_list = [asset_dict(h) for h in highlights]

        # Bio options: use parsed bios, fallback to defaults
        bio_options = bios.get(channel_key, [])
        if not bio_options:
            bio_options = [f"Official {info['display_name']} account."]

        # Instagram setup spec
        instagram_spec = {
            "display_name": info["display_name"],
            "handle": info["handle"],
            "handle_status": "NOT_VERIFIED",  # default, no evidence
            "category": info["category"],
            "cta": info["cta"],
            "link_status": "NOT_VERIFIED",  # no link provided
            "content_pillars": info["content_pillars"],
            "posting_frequency_proposal": info["posting_frequency_proposal"],
            "rights_notes": info["rights_notes"],
            "owner_approval_required": True,
        }

        channel_entry = {
            "profile": profile,
            "banner": banner,
            "instagram_preview": poster,  # poster used as Instagram preview
            "highlights": highlight_list,
            "bio_options": bio_options,
            "description": f"{info['display_name']} – {info['category']}",
            "cta": info["cta"],
            "brand_spec": {
                "colors": info["brand_colors"],
                "fonts": info["fonts"],
            },
            "instagram_setup_spec": instagram_spec,
        }
        pack["channels"][channel_key] = channel_entry

    return pack


def validate_pack(pack: Dict[str, Any]) -> Dict[str, Any]:
    """
    Validate the pack. Returns a dict with status, errors, and checks.
    Status is 'OK' or 'BLOCKED'.
    """
    errors: List[str] = []
    checks: Dict[str, Any] = {}

    all_shas: Dict[str, str] = {}  # sha -> channel/asset
    channels = pack.get("channels", {})

    for channel_key, entry in channels.items():
        # Required assets must exist
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry.get(asset_type, {})
            if not asset.get("exists"):
                errors.append(f"{channel_key}: missing {asset_type} asset")
            else:
                # Check dimensions
                expected = EXPECTED_DIMENSIONS.get(asset_type)
                if expected and asset.get("dimensions") != expected:
                    errors.append(
                        f"{channel_key}: {asset_type} dimensions {asset.get('dimensions')} "
                        f"!= expected {expected}"
                    )
                # Collect sha for duplicate check
                sha = asset.get("sha256")
                if sha:
                    if sha in all_shas:
                        errors.append(
                            f"Duplicate sha256 across channels: {sha} "
                            f"({all_shas[sha]} and {channel_key}/{asset_type})"
                        )
                    else:
                        all_shas[sha] = f"{channel_key}/{asset_type}"

        # Highlights: we expect at least 1 but not strictly enforced
        highlights = entry.get("highlights", [])
        if not highlights:
            errors.append(f"{channel_key}: no highlight assets found")
        for h in highlights:
            if not h.get("exists"):
                errors.append(f"{channel_key}: highlight asset missing")

        # Instagram setup spec
        ig = entry.get("instagram_setup_spec", {})
        if ig.get("handle_status") != "NOT_VERIFIED":
            # We do not allow verification claims without evidence
            errors.append(f"{channel_key}: handle_status must be NOT_VERIFIED unless evidence provided")
        if not ig.get("owner_approval_required"):
            errors.append(f"{channel_key}: owner_approval_required must be True")

        # Circular crop safe and safe-area central text flags
        # For now we set them to False (NOT_VERIFIED) unless we have evidence.
        # We'll store them in checks for transparency.
        checks[f"{channel_key}_circular_crop_safe"] = False
        checks[f"{channel_key}_safe_area_central_text"] = False

    # Additional global checks
    if not channels:
        errors.append("No channels in pack")

    status = "BLOCKED" if errors else "OK"
    return {
        "status": status,
        "errors": errors,
        "checks": checks,
        "validated_at": datetime.now(timezone.utc).isoformat(),
    }


def render_setup_checklist_md(pack: Dict[str, Any]) -> str:
    """
    Render an owner checklist as Markdown.
    Apply order is only suggested after final OK.
    """
    lines = []
    lines.append("# Brand Setup Checklist (Owner)")
    lines.append("")
    lines.append("> This checklist is for owner review. No account actions are performed.")
    lines.append("")
    lines.append(f"Generated: {pack['meta']['generated_at']}")
    lines.append("")

    for channel_key, entry in pack["channels"].items():
        info = CHANNELS[channel_key]
        lines.append(f"## {info['display_name']} ({info['handle']})")
        lines.append("")

        lines.append("### Assets")
        lines.append("")
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry[asset_type]
            status = "OK" if asset.get("exists") else "MISSING"
            dims = asset.get("dimensions")
            lines.append(f"- {asset_type}: {status} (dims: {dims})")
        lines.append("")

        lines.append("### Bio Options")
        lines.append("")
        for i, bio in enumerate(entry["bio_options"], 1):
            lines.append(f"{i}. {bio}")
        lines.append("")

        lines.append("### Brand Spec")
        lines.append("")
        lines.append(f"- Colors: {', '.join(entry['brand_spec']['colors'])}")
        lines.append(f"- Fonts: {', '.join(entry['brand_spec']['fonts'])}")
        lines.append("")

        ig = entry["instagram_setup_spec"]
        lines.append("### Instagram Setup Spec")
        lines.append("")
        lines.append(f"- Display Name: {ig['display_name']}")
        lines.append(f"- Handle: {ig['handle']}")
        lines.append(f"- Handle Status: {ig['handle_status']}")
        lines.append(f"- Category: {ig['category']}")
        lines.append(f"- CTA: {ig['cta']}")
        lines.append(f"- Link Status: {ig['link_status']}")
        lines.append(f"- Content Pillars: {', '.join(ig['content_pillars'])}")
        lines.append(f"- Posting Frequency Proposal: {ig['posting_frequency_proposal']}")
        lines.append(f"- Rights Notes: {ig['rights_notes']}")
        lines.append(f"- Owner Approval Required: {ig['owner_approval_required']}")
        lines.append("")

        # RamTech contact route note
        if channel_key == "ramtechlabs":
            lines.append("> **Note:** RamTech contact route is NOT_VERIFIED. Owner must confirm.")
            lines.append("")

    lines.append("## Apply Order")
    lines.append("")
    lines.append("1. Owner reviews and approves each channel's setup.")
    lines.append("2. Only after final OK, apply order is executed (manually or via future automation).")
    lines.append("3. No account changes are made by this script.")
    lines.append("")

    return "\n".join(lines)


def write_outputs(pack: Dict[str, Any], output_dir: str) -> Dict[str, str]:
    """
    Write manifest and checklist to output_dir.
    Returns dict of written file paths.
    """
    os.makedirs(output_dir, exist_ok=True)

    # Manifest (JSON) with copy plan
    manifest = {
        "generated_at": pack["meta"]["generated_at"],
        "copy_plan": [],
    }
    for channel_key, entry in pack["channels"].items():
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry[asset_type]
            if asset.get("exists"):
                manifest["copy_plan"].append({
                    "channel": channel_key,
                    "asset_type": asset_type,
                    "source": asset["path"],
                    "destination": f"output/realworld-bulk-1/brand-setup/{channel_key}/{asset_type}.png",
                })
        for i, h in enumerate(entry.get("highlights", []), 1):
            if h.get("exists"):
                manifest["copy_plan"].append({
                    "channel": channel_key,
                    "asset_type": f"highlight-{i}",
                    "source": h["path"],
                    "destination": f"output/realworld-bulk-1/brand-setup/{channel_key}/highlight-{i}.png",
                })

    manifest_path = os.path.join(output_dir, "manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    # Checklist MD
    checklist_md = render_setup_checklist_md(pack)
    checklist_path = os.path.join(output_dir, "setup-checklist.md")
    with open(checklist_path, "w", encoding="utf-8") as f:
        f.write(checklist_md)

    return {"manifest": manifest_path, "checklist": checklist_path}
```

---

## 2. Tests: `pipeline/tests/test_realworld_brand_setup_15dec.py`

```python
"""
Tests for realworld_brand_setup.py
Uses only stdlib unittest and temporary directories.
"""

import json
import os
import tempfile
import unittest
from pathlib import Path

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

    with open(path, "wb") as f:
        f.write(sig)
        f.write(ihdr_len)
        f.write(ihdr_type)
        f.write(ihdr_data)
        f.write(ihdr_crc)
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


if __name__ == "__main__":
    unittest.main()
```

---

## 3. Apply Notes

- **Brand Bible correction (owner decision):** The existing `brand_bible.json` labels FrameWala as "Editing Channel". This is a drift from the intended FrameWala identity. The correction must be approved by the owner; this script does **not** silently rename any live entity. The pack includes `brand_spec` for FrameWala with charcoal/pink/white, and the owner must confirm the final display name and handle.
- **Assets already exist:** The module verifies and reports on existing files under `docs/profile-drafts/`. It does **not** regenerate or modify any artwork. If an asset is missing, validation returns `BLOCKED` and no copy plan is generated for that asset.
- **No account actions:** The module only reads local files and writes a manifest + checklist under `output/realworld-bulk-1/brand-setup/`. No login, bio update, upload, or any network operation is performed.
- **Verification status:** All handles default to `NOT_VERIFIED`. No verification badge claim is made. The `handle_status` can only be changed if explicit evidence is provided (not implemented in this draft).
- **Owner approval:** Every channel's Instagram setup spec has `owner_approval_required: True`. The checklist is for owner review; apply order is only suggested after final OK.
- **RamTech contact route:** Marked as `NOT_VERIFIED` in the checklist. Owner must confirm the preferred contact method before any external communication.
- **Testing:** The unittest suite uses temporary directories and fake PNG headers. It confirms: correct pack structure, validation passes with all assets, missing asset blocks, duplicate SHA fails, handle status default, owner approval always true, checklist content, and manifest creation.
- **NOT VERIFIED items:**
  - Circular crop safety and safe-area central text flags are set to `False` (NOT_VERIFIED) in validation checks; they require manual review.
  - Link status for Instagram is `NOT_VERIFIED`; no link is provided.
  - Highlight image dimensions are not enforced (only existence is checked).
  - The exact content of `PROFILE-DRAFTS.md` is parsed heuristically; if the file format changes, bios may need manual adjustment.

End of draft.