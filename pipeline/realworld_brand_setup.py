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

import glob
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
    # pack key for the poster asset (validate_pack looks up by pack key;
    # without this alias the poster size was never checked)
    "instagram_preview": (1080, 1350),
    "highlight": (1080, 1080),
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
    # Fallback: any dimension-suffixed variant, deterministic order.
    for cand in sorted(glob.glob(os.path.join(asset_root, f"{prefix}-{asset_type}-*.png"))):
        if os.path.isfile(cand):
            return cand
    return None


def find_highlights(asset_root: str, channel_key: str) -> List[str]:
    """Return highlight PNG paths for a channel.

    Real assets are named e.g. snapbakchod-highlight-comedy.png (named),
    drafts/tests may use snapbakchod-highlight-1.png (numbered); accept
    both. Missing asset_root returns [] (validate_pack then BLOCKs)
    instead of raising.
    """
    if not os.path.isdir(asset_root):
        return []
    prefix = ASSET_PREFIX[channel_key]
    pattern = re.compile(rf"^{re.escape(prefix)}-highlight-(.+)\.png$")
    matches = [os.path.join(asset_root, f) for f in os.listdir(asset_root)
               if pattern.match(f)]
    def sort_key(path):
        suffix = pattern.match(os.path.basename(path)).group(1)
        return (0, int(suffix), "") if suffix.isdigit() else (1, 0, suffix)
    return sorted(matches, key=sort_key)


def parse_bios(profile_drafts_md: str) -> Dict[str, List[str]]:
    """Parse PROFILE-DRAFTS.md bio options per channel.

    Handles both shapes seen in this repo:
    - real file: "## 1. SnapBakchod (@snapbakchod / ...)" heading, then
      labelled bullets ("- Bio (IG): ..." with indented continuation
      lines; "- Naam:"/"- YouTube about:"/"- Category:" are NOT bios)
    - draft/test shape: plain "- <bio text>" bullets under a heading
      containing the channel handle.
    A heading without a known handle ends the current channel section,
    so later sections (apply order, links) never leak in as bios.
    """
    bios: Dict[str, List[str]] = {k: [] for k in CHANNELS}
    if not os.path.isfile(profile_drafts_md):
        return bios
    with open(profile_drafts_md, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    current = None
    capturing = False  # inside a multi-line "Bio (IG):" value
    for raw in lines:
        line = raw.strip()
        if line.startswith("#"):
            current = next((k for k, info in CHANNELS.items()
                            if info["handle"] in line), None)
            capturing = False
            continue
        if current is None or not line:
            continue
        if line.startswith("-"):
            bullet = line.lstrip("- ").strip()
            m = re.match(r"Bio\s*\(IG\)\s*:\s*(.*)", bullet)
            if m:
                if m.group(1):
                    bios[current].append(m.group(1))
                capturing = True
            elif re.match(r"(Naam|YouTube about|Category)\s*:", bullet):
                capturing = False
            elif bullet:
                bios[current].append(bullet)
                capturing = False
        elif capturing and bios[current]:
            bios[current][-1] = bios[current][-1] + " " + line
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
            # Posting locks stay closed: this pack never grants permission
            # to publish/apply; owner approval is required per channel.
            "publishing_permission": False,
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

    for missing_key in sorted(set(CHANNELS) - set(channels)):
        errors.append(f"{missing_key}: channel missing from pack")
    for channel_key, entry in channels.items():
        # Required assets must exist
        for asset_type in ["profile", "banner", "instagram_preview"]:
            asset = entry.get(asset_type, {})
            if not asset.get("exists"):
                errors.append(f"{channel_key}: missing {asset_type} asset")
            else:
                # Check dimensions
                expected = EXPECTED_DIMENSIONS.get(asset_type)
                dims = asset.get("dimensions")
                if isinstance(dims, list):  # JSON round-trip
                    dims = tuple(dims)
                if expected and dims != expected:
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
                continue
            hdims = h.get("dimensions")
            if isinstance(hdims, list):
                hdims = tuple(hdims)
            if hdims != EXPECTED_DIMENSIONS["highlight"]:
                errors.append(
                    f"{channel_key}: highlight dimensions {hdims} "
                    f"!= expected {EXPECTED_DIMENSIONS['highlight']}")
            hsha = h.get("sha256")
            if hsha:
                if hsha in all_shas:
                    errors.append(
                        f"Duplicate sha256 across channels: {hsha} "
                        f"({all_shas[hsha]} and {channel_key}/highlight)")
                else:
                    all_shas[hsha] = f"{channel_key}/highlight"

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

        if channel_key == "framewala":
            lines.append("> **Note:** brand_bible.json still labels this channel "
                         "'Editing Channel'; renaming needs owner decision, "
                         "nothing is renamed by this pack.")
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
    lines.append("4. publishing_permission: False (posting locks closed).")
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
