"""Channel format niyam + asal reel banane wale template (ffmpeg).

SnapBakchod = har line ki ekdum real-life photo — asal ladka/ladki,
janwar, ped-paudhe, car/bus, subject kuch bhi ho (painting/anime/
cartoon BAN, Rishabh 14 Dec pakka). RamTech = asal software demo.
FrameWala = variety styles (2D/lyric/pencil/portrait/wedding/
haldi/grade/VN/before-after), har reel unique. Fake demo BAN.
"""
import hashlib
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import types
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from real_photo_rules import banned_style_in, validate_real_photo_image

_REAL_BAN = ["painting", "painterly", "anime", "cartoon",
             "illustration", "cgi", "digital_art", "stock_photo"]
FORMAT_RULES = {
    "snap": {"allowed": ["photo_realistic", "real_life_photo", "comedy",
                         "shayari", "song", "ken_burns", "real_photo",
                         "animation_2d", "two_character", "typography",
                         "shayari_photo", "song_video",
                         "situation", "student_life", "long_video",
                         "photo_post"],
             "banned": _REAL_BAN},
    "ramtech": {"allowed": ["screen_record", "ui_demo", "dashboard", "face",
                            "motion_graphics", "motion_graphics_explainer",
                            "broll_real", "real_broll", "live_demo",
                            "mockup_clip", "mini_mockup", "long_video",
                            "photo_post", "concept_demo",
                            "occupation_problem"],
                "banned": _REAL_BAN + ["ai_visual", "generic_slideshow"]},
    # FrameWala: sirf before-after bandish khatm (Rishabh brief) —
    # variety styles allowed, fake demo ab bhi BAN.
    "editing": {"allowed": ["before_after", "real_work", "settings_overlay",
                            "flash_cut", "raw_edited", "animation_2d",
                            "lyric_typography", "pencil_art", "portrait_edit",
                            "wedding_cinematic", "haldi_edit", "color_grade",
                            "vn_template", "party_edit", "long_video",
                            "photo_post", "portrait_grade", "bicycle_crop",
                            "architecture_perspective",
                            "night_market_low_light", "monsoon_bw",
                            "sprinter_panning", "macro_marigold",
                            "narmada_panorama", "thali_white_balance",
                            "bhopal_hdr", "bee_falls_nd", "hanle_milky_way",
                            "potter_flash", "cpl_glass_bangles",
                            "aperture_old_delhi", "kite_silhouette",
                            "ai_before_after"],
                "banned": ["fake_ai_demo", "ai_visual"]},
}

_FROZEN_RULES = types.MappingProxyType({
    ch: types.MappingProxyType({
        "allowed": tuple(rule["allowed"]),
        "banned": tuple(rule["banned"]),
    })
    for ch, rule in FORMAT_RULES.items()
})

_MAX_INPUT_BYTES = 50 * 1024 * 1024  # 50MB
_PHOTO_EVIDENCE_MARKER = b"CHANNEL-MANAGER-PHOTO-EVIDENCE-V1:"


def embed_photo_evidence_jpeg(data, evidence):
    """JPEG COM segment mein photo evidence embed karo, pixels ko re-encode kiye bina."""
    if not isinstance(data, bytes) or len(data) < 4 \
            or not data.startswith(b"\xff\xd8") \
            or not data.endswith(b"\xff\xd9"):
        raise ValueError("valid JPEG bytes chahiye")
    if not isinstance(evidence, dict) \
            or evidence.get("schema") != "channel-manager.photo-evidence.v1":
        raise ValueError("photo evidence schema galat hai")
    if _find_photo_evidence_jpeg_segment(data) is not None:
        raise ValueError("photo evidence pehle se embedded hai")
    try:
        payload = _PHOTO_EVIDENCE_MARKER + json.dumps(
            evidence, ensure_ascii=False, sort_keys=True,
            separators=(",", ":")).encode("utf-8")
    except (TypeError, ValueError, UnicodeEncodeError) as exc:
        raise ValueError("photo evidence JSON encode nahi hua") from exc
    segment_length = len(payload) + 2
    if segment_length > 65535:
        raise ValueError("photo evidence JPEG limit se bada hai")
    segment = b"\xff\xfe" + segment_length.to_bytes(2, "big") + payload
    return data[:2] + segment + data[2:]


def _find_photo_evidence_jpeg_segment(data):
    if not isinstance(data, bytes) or len(data) < 4 \
            or not data.startswith(b"\xff\xd8"):
        return None
    index = 2
    while index < len(data):
        marker_start = index
        if data[index] != 0xff:
            return None
        while index < len(data) and data[index] == 0xff:
            index += 1
        if index >= len(data):
            return None
        marker = data[index]
        index += 1
        if marker == 0xda:
            return None
        if marker in (0xd8, 0xd9, 0x01) or 0xd0 <= marker <= 0xd7:
            if marker == 0xd9:
                return None
            continue
        if index + 2 > len(data):
            return None
        segment_length = int.from_bytes(data[index:index + 2], "big")
        if segment_length < 2:
            return None
        segment_end = index + segment_length
        if segment_end > len(data):
            return None
        payload = data[index + 2:segment_end]
        if marker == 0xfe and payload.startswith(_PHOTO_EVIDENCE_MARKER):
            try:
                evidence = json.loads(
                    payload[len(_PHOTO_EVIDENCE_MARKER):].decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                evidence = None
            if (not isinstance(evidence, dict)
                    or evidence.get("schema")
                    != "channel-manager.photo-evidence.v1"):
                evidence = None
            return evidence, marker_start, segment_end
        index = segment_end
    return None


def read_photo_evidence_jpeg(data):
    """JPEG COM segment se validated JSON evidence padho."""
    found = _find_photo_evidence_jpeg_segment(data)
    return found[0] if found else None


def strip_photo_evidence_jpeg(data):
    """Embedded evidence segment hata kar exact pre-metadata JPEG bytes do."""
    found = _find_photo_evidence_jpeg_segment(data)
    if not found or found[0] is None:
        raise ValueError("embedded photo evidence nahi mila")
    _evidence, start, end = found
    return data[:start] + data[end:]


def _normalise_format(fmt):
    norm = unicodedata.normalize("NFKC", fmt)
    norm = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", norm)
    norm = norm.lower()
    norm = re.sub(r"[_\-]", " ", norm)
    norm = re.sub(r"\s+", " ", norm).strip()
    return norm


def _ban_pattern(word):
    clean = re.sub(r"[\W_]+", "", word.lower())
    inner = r"[\s._\-]*".join(re.escape(c) for c in clean)
    return (
        r"(?i)(?<![A-Za-z0-9])"
        r"(?P<neg>(?:not|no|never)\s+|non[\s._\-]*)?"
        r"(?P<ban>" + inner + r")"
        r"(?P<free>[\s._\-]*free)?"
        r"(?![A-Za-z0-9])"
    )


def _genuine_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is None and m.group("free") is None:
            return True
    return False


def _negated_ban_hit(norm, word):
    pat = re.compile(_ban_pattern(word))
    for m in pat.finditer(norm):
        if m.group("neg") is not None or m.group("free") is not None:
            return True
    return False


def _only_negated_bans(norm, banned_words):
    any_neg = False
    for w in banned_words:
        if _negated_ban_hit(norm, w):
            any_neg = True
        if _genuine_ban_hit(norm, w):
            return False
    return any_neg


def _is_banned_format(norm, banned_words):
    combined = list(dict.fromkeys(list(banned_words) + _REAL_BAN))
    if any(_genuine_ban_hit(norm, w) for w in combined):
        return True
    if banned_style_in(norm):
        return not _only_negated_bans(norm, combined)
    return False


def check_format(channel, fmt):
    """Exact naam hi nahi — 'painting style', 'Anime Visual',
    'cartoon_photo' jaise roop bhi pakde jayenge."""
    if not isinstance(channel, str) or channel not in _FROZEN_RULES:
        raise ValueError(
            f"channel galat: {channel} (chalega: {', '.join(_FROZEN_RULES)})"
        )

    if not isinstance(fmt, str):
        raise ValueError("format string hona chahiye")
    if not fmt.strip():
        raise ValueError("format khaali hai")
    if len(fmt) > 200:
        raise ValueError("format 200 chars se zyada lamba hai")

    rule = _FROZEN_RULES[channel]
    norm = _normalise_format(fmt)

    # Exact allowed naam (jaise snap comedy ka animation_2d) banned
    # substring jaanch se nahi rukega — allowed list hi sach hai.
    if norm in {_normalise_format(a) for a in rule["allowed"]}:
        return True
    if _is_banned_format(norm, rule["banned"]):
        raise ValueError(
            f"{channel} par '{fmt}' BAN hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}; "
            "har photo ekdum real-life hogi"
        )

    allowed_normalized = {_normalise_format(a) for a in rule["allowed"]}
    if norm not in allowed_normalized:
        raise ValueError(
            f"{channel} par '{fmt}' allowed format nahi hai — "
            f"chalega sirf: {', '.join(rule['allowed'])}"
        )
    return True


def _validate_seconds(value, maximum, label):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} number hona chahiye")
    if not math.isfinite(value):
        raise ValueError(f"{label} finite hona chahiye")
    if not 0 < value <= maximum:
        raise ValueError(
            f"{label} 0 se bada aur {maximum} se chota/barabar hona chahiye"
        )


def _file_sha256(path, chunk_size=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _validate_media_path(path, label):
    if not isinstance(path, str):
        raise ValueError(f"{label} path string hona chahiye")
    if not path.strip():
        raise ValueError(f"{label} path khaali hai")
    if path.startswith("-"):
        raise ValueError(f"{label} path '-' se shuru nahi ho sakta")
    if "\x00" in path or "\n" in path or "\r" in path:
        raise ValueError(f"{label} path invalid hai")
    if os.path.islink(path):
        raise ValueError(f"{label} symlink nahi ho sakta")
    if not os.path.exists(path):
        raise ValueError(f"{label} file maujood nahi hai")
    if not os.path.isfile(path):
        raise ValueError(f"{label} regular file nahi hai")
    if os.path.getsize(path) > _MAX_INPUT_BYTES:
        raise ValueError(f"{label} file 50MB se badi hai")


def _validate_out_path(out, inputs):
    if not isinstance(out, str):
        raise ValueError("out_mp4 string hona chahiye")
    if not out.strip():
        raise ValueError("out_mp4 khaali hai")
    if out.startswith("-"):
        raise ValueError("out_mp4 '-' se shuru nahi ho sakta")
    if "\x00" in out or "\n" in out or "\r" in out:
        raise ValueError("out_mp4 path invalid hai")
    if not out.lower().endswith(".mp4"):
        raise ValueError("out_mp4 ka suffix .mp4 hona chahiye")

    parent = os.path.dirname(os.path.abspath(out))
    if not os.path.isdir(parent):
        raise ValueError("output folder maujood nahi hai")
    if os.path.islink(out):
        raise ValueError("out_mp4 symlink nahi ho sakta")

    abs_out = os.path.abspath(out)
    norm_out = os.path.normcase(abs_out)
    for inp in inputs:
        abs_inp = os.path.abspath(inp)
        if norm_out == os.path.normcase(abs_inp):
            raise ValueError("out_mp4 input ke barabar nahi ho sakta")
        if os.path.exists(inp) and os.path.exists(out):
            try:
                if os.path.samefile(out, inp):
                    raise ValueError("out_mp4 input ke barabar nahi ho sakta")
            except OSError:
                pass  # C49:SAMEFILE-GUARD


def _run(cmd, timeout=600):
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True,
                       timeout=timeout)
    except (subprocess.CalledProcessError, OSError, subprocess.TimeoutExpired):
        raise ValueError("ffmpeg command fail hua") from None


def _render_video(cmd, out_mp4):
    """Render to same-dir temp .mp4, verify, then atomically replace."""
    parent = os.path.dirname(os.path.abspath(out_mp4))
    try:
        fd, tmp_path = tempfile.mkstemp(suffix=".mp4", prefix=".snap_tmp_", dir=parent)
    except OSError:
        raise ValueError("temporary output file nahi ban paya") from None
    os.close(fd)
    try:
        tmp_cmd = [tmp_path if x == out_mp4 else x for x in cmd]
        _run(tmp_cmd)
        if not os.path.exists(tmp_path):
            raise ValueError("ffmpeg output file nahi bani")
        if os.path.getsize(tmp_path) == 0:
            raise ValueError("ffmpeg output khaali hai")
        with open(tmp_path, "rb") as f:
            head = f.read(12)
        if len(head) < 8 or head[4:8] != b"ftyp":
            raise ValueError("ffmpeg output valid MP4 nahi hai")
        os.replace(tmp_path, out_mp4)
    except BaseException:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except OSError:
            pass  # C49:CLEANUP
        raise
    return out_mp4


def editing_before_after(before_img, after_img, out_mp4, seconds=6, label=True):
    """Raw + edited photo -> split-screen reel (1080x1920).
    Slider ki jagah pakka aadha-aadha split + upar label strip."""
    check_format("editing", "before_after")
    if not isinstance(label, bool):
        raise ValueError("label boolean hona chahiye")
    _validate_seconds(seconds, 600, "seconds")
    _validate_media_path(before_img, "before_img")
    _validate_media_path(after_img, "after_img")
    _validate_out_path(out_mp4, [before_img, after_img])

    # Same file (path alias / hardlink / case-alias) ya identical content block.
    if os.path.normcase(os.path.abspath(before_img)) == os.path.normcase(os.path.abspath(after_img)):
        raise ValueError("before_img aur after_img ek hi file nahi ho sakti")
    try:
        if os.path.samefile(before_img, after_img):
            raise ValueError("before_img aur after_img ek hi file nahi ho sakti")
    except OSError:
        pass  # C49:SAMEFILE-GUARD
    if _file_sha256(before_img) == _file_sha256(after_img):
        raise ValueError("before_img aur after_img ka content same nahi ho sakta")

    vf = ("[0:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[left];"
          "[1:v]scale=540:1600:force_original_aspect_ratio=increase,crop=540:1600[right];"
          "[left][right]hstack=inputs=2,pad=1080:1920:0:160:color=black,format=yuv420p")
    cmd = ["ffmpeg", "-nostdin", "-y", "-loop", "1", "-t", str(seconds), "-i", before_img,
           "-loop", "1", "-t", str(seconds), "-i", after_img,
           "-filter_complex", vf, "-r", "30", "-c:v", "libx264", "-crf", "18",
           "-movflags", "+faststart", out_mp4]
    return _render_video(cmd, out_mp4)


def ramtech_demo_reel(screenshots, out_mp4, seconds_each=3):
    """Asal software screenshot/screen-record frame -> demo reel.
    Painting yahan kabhi nahi — sirf asal UI."""
    check_format("ramtech", "ui_demo")

    if not isinstance(screenshots, (list, tuple)):
        raise ValueError("screenshots list/tuple hona chahiye")
    if not 1 <= len(screenshots) <= 60:
        raise ValueError("screenshots ki sankhya 1-60 honi chahiye")

    _validate_seconds(seconds_each, 60, "seconds_each")
    for idx, s in enumerate(screenshots):
        _validate_media_path(s, f"screenshot[{idx}]")
    _validate_out_path(out_mp4, list(screenshots))

    if len(screenshots) > 1:
        seen_hashes = set()
        for s in screenshots:
            seen_hashes.add(_file_sha256(s))
            if len(seen_hashes) >= 2:
                break
        if len(seen_hashes) < 2:
            raise ValueError("screenshots mein kam se kam 2 alag content hona chahiye")

    inputs, filters = [], []
    for i, s in enumerate(screenshots):
        inputs += ["-loop", "1", "-t", str(seconds_each), "-i", s]
        filters.append(f"[{i}:v]scale=1080:1920:force_original_aspect_ratio=decrease,"
                       f"pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x0b1020,"
                       f"setsar=1,fps=30[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(screenshots)))
    filters.append(f"{concat}concat=n={len(screenshots)}:v=1:a=0,format=yuv420p[out]")

    cmd = ["ffmpeg", "-nostdin", "-y", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[out]", "-c:v", "libx264", "-crf", "18",
           "-movflags", "+faststart", out_mp4]
    return _render_video(cmd, out_mp4)


# ----------------------------------------------------------------------
# Photo post renderer (Instagram 4:5, 1080x1350) — Batch28.
# Mercury draft ka sachha gap: EXPECTED_DIMENSIONS["poster"]/
# ["instagram_preview"] (1080,1350) tha par use consume karne wala
# renderer nahi tha. Draft ke invented hisse NAHI liye:
#  - channel naam asal hain: snap/ramtech/editing (snapbakchod nahi,
#    _FROZEN_RULES/posting.CHANNELS/media_novelty.CHANNELS yahi hain)
#  - banned_style_in(photo_path) galat tha: woh text/prompt jaanch hai
#    (real_photo_rules.banned_style_in(text)); filename style nahi.
#    Yahan source_prompt par wahi jaanch + snap par asal image bytes
#    par validate_real_photo_image (flat cartoon/solid gate).
#  - placeholder khaali JPEG / NotImplementedError nahi: Pillow asal
#    hai (requirements-render.txt pillow==10.2.0, thumbnail_engine/
#    reel_factory yahi istemal karte hain), asal render hota hai.
#  - posting_enabled param nahi: caller True dekar env taale
#    (POSTING_ENABLED/POSTING_NOT_BEFORE) bypass kar sakta tha.
#    Renderer kabhi post nahi karta, hamesha dry_run=True; posting
#    sirf posting.py ke taalon se.
#  - caption chup-chaap truncate nahi: 3 line mein na aaye toh reject.
#  - novelty in-memory global set nahi (restart par bhool jata):
#    caller apne persisted hashes seen_hashes mein de; perceptual
#    repeat gate media_novelty ka hai, ye sirf exact-bytes jaanch hai.
# ----------------------------------------------------------------------

PHOTO_POST_DIMENSIONS = (1080, 1350)
_PHOTO_POST_SAFE_TOP = 80
_PHOTO_POST_SAFE_BOTTOM = 120
_PHOTO_POST_MARGIN_X = 80
_PHOTO_POST_CAPTION_MAX_LINES = 4  # gaane ki 4 line lyrics photo par aayein
_PHOTO_POST_FONT_SIZES = (54, 48, 42, 36, 32, 28)
_PHOTO_POST_CONTRAST_MIN = 4.5
_PHOTO_POST_SCRIM_ALPHA = 0.45
_PHOTO_POST_MAX_PIXELS = 50_000_000
_PHOTO_POST_FORMATS = {"JPEG", "PNG", "WEBP"}
_PHOTO_POST_CAPTION_MAX_CHARS = 500
# thumbnail_engine.FONT_CANDIDATES wale hi asal raste.
_PHOTO_POST_FONTS = {
    "latin": ("/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
              r"C:\Windows\Fonts\arialbd.ttf"),
    # DejaVu has no Devanagari glyphs; never render tofu boxes.
    "devanagari": (
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf",
        "/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf",
        r"C:\Windows\Fonts\Nirmala.ttc"),
}
_HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _photo_post_rejected(reason):
    return {"status": "rejected", "reason": reason, "output_path": None,
            "dimensions": PHOTO_POST_DIMENSIONS, "contrast_ratio": None,
            "novelty_hash": None, "caption_lines": [], "dry_run": True}


def _caption_font(caption, size):
    from PIL import ImageFont
    script = ("devanagari"
              if any("\u0900" <= c <= "\u097f" for c in caption)
              else "latin")
    for path in _PHOTO_POST_FONTS[script]:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except Exception:
                continue
    return None


def _wrap_caption(draw, caption, max_width):
    """Font metrics se wrap; (lines, font, size) ya None agar
    sabse chhote font par bhi 4 line mein na aaye (truncate kabhi
    nahi — aadha caption chup-chaap gayab karna gate dheela hai)."""
    # Lyrics ki explicit line-break barkarar (4 line gaana photo par
    # 4 line hi dikhe, wrap mein ghul kar ek paragraph na bane).
    paras = [para.split() for para in caption.split("\n")]
    paras = [words for words in paras if words]
    if not paras:
        return None
    for size in _PHOTO_POST_FONT_SIZES:
        font = _caption_font(caption, size)
        if font is None:
            return None
        lines, fits = [], True
        for words in paras:
            cur = ""
            for word in words:
                if draw.textlength(word, font=font) > max_width:
                    fits = False
                    break
                trial = f"{cur} {word}".strip()
                if draw.textlength(trial, font=font) <= max_width:
                    cur = trial
                else:
                    lines.append(cur)
                    cur = word
            if not fits:
                break
            if cur:
                lines.append(cur)
        if not fits:
            continue
        if 1 <= len(lines) <= _PHOTO_POST_CAPTION_MAX_LINES:
            return lines, font, size
    return None


def _white_text_contrast(img, box):
    """Safed text vs caption-box ke peeche ka hissa. Averages dhokha
    dete hain (aadha safed aadha kaala average mein pass), isliye
    90th-percentile luminance — chamkeele hisse par bhi text padha
    jaye tabhi pass. WCAG ratio safed (L=1) ke saath."""
    region = img.crop(box).convert("RGB")
    region.thumbnail((180, 180))
    lums = []
    for r, g, b in region.getdata():
        def _lin(v):
            v = v / 255.0
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
        lums.append(0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b))
    if not lums:
        return 0.0
    lums.sort()
    p90 = lums[min(len(lums) - 1, int(0.90 * len(lums)))]
    return round(1.05 / (p90 + 0.05), 2)


def render_photo_post(photo_path, caption, channel, output_dir,
                      source_prompt=None, seen_hashes=None):
    """Asal photo -> 1080x1350 JPEG photo post (sirf file, post nahi).

    Fail-closed gates: channel/format niyam, media path (symlink/
    50MB), decode+format+pixel cap, animated reject, snap par
    real-photo image gate, caption safe-zone (80 upar / 120 neeche /
    80 kinare) ke andar max 3 line, contrast >=4.5 (ek 45% kaala
    scrim, phir bhi kam toh reject), exact-bytes novelty
    (seen_hashes + output_dir mein wahi file pehle se ho toh reject).
    EXIF output mein nahi jata (nayi RGB image se encode hota hai).
    Hamesha dry_run=True — posting is function ka kaam hi nahi.
    """
    try:
        check_format(channel, "photo_post")
    except (ValueError, TypeError) as exc:
        return _photo_post_rejected(str(exc))
    if not isinstance(caption, str):
        return _photo_post_rejected("caption string hona chahiye")
    caption = caption.strip()
    # 18 Dec Rishabh aadesh: photo par title/caption patti SAB
    # HATAO. Khaali caption = saaf photo (koi overlay nahi);
    # caption sirf asal lyric lines ke liye aata hai.
    if len(caption) > _PHOTO_POST_CAPTION_MAX_CHARS:
        return _photo_post_rejected("caption bahut lamba hai")
    # Lyrics ki line-break (\n) control nahi hai — pehle yahi jaanch
    # 4 line lyrics caption ko rok rahi thi (nightly #22).
    if any(unicodedata.category(c).startswith("C")
           and c not in ("\u200c", "\u200d", "\n") for c in caption):
        return _photo_post_rejected("caption mein control/bidi akshar hai")
    if source_prompt is not None:
        if not isinstance(source_prompt, str):
            return _photo_post_rejected("source_prompt string hona chahiye")
        banned = banned_style_in(source_prompt)
        if banned:
            return _photo_post_rejected(f"banned style: {banned}")
    seen = set()
    if seen_hashes is not None:
        if isinstance(seen_hashes, (str, bytes)) or not hasattr(
                seen_hashes, "__iter__"):
            return _photo_post_rejected("seen_hashes galat hai")
        for h in seen_hashes:
            if not isinstance(h, str) or not _HEX64.match(h):
                return _photo_post_rejected("seen_hashes galat hai")
            seen.add(h)
    if not isinstance(output_dir, str) or not output_dir.strip():
        return _photo_post_rejected("output_dir galat hai")
    if os.path.islink(output_dir) or not os.path.isdir(output_dir):
        return _photo_post_rejected("output_dir maujood folder nahi hai")
    try:
        _validate_media_path(photo_path, "photo")
    except ValueError as exc:
        return _photo_post_rejected(str(exc))

    try:
        with open(photo_path, "rb") as f:
            data = f.read()
    except OSError:
        return _photo_post_rejected("photo padhi nahi gayi")
    if channel == "snap":
        # Snap = har photo ekdum real-life (painting/anime/cartoon BAN).
        gate = validate_real_photo_image(data, prompt=source_prompt)
        if not gate.get("is_real_photo"):
            return _photo_post_rejected(
                f"real-photo gate: {gate.get('reason')}")

    try:
        from PIL import Image, ImageDraw, ImageOps
    except Exception:
        return _photo_post_rejected("Pillow nahi mila — render band")
    try:
        with Image.open(io.BytesIO(data)) as src:
            if src.format not in _PHOTO_POST_FORMATS:
                return _photo_post_rejected(
                    f"photo format {src.format} nahi chalega")
            if getattr(src, "n_frames", 1) > 1:
                return _photo_post_rejected("animated image nahi chalegi")
            if src.width <= 0 or src.height <= 0 or \
                    src.width * src.height > _PHOTO_POST_MAX_PIXELS:
                return _photo_post_rejected("photo size seema se bahar hai")
            src.load()
            img = ImageOps.fit(ImageOps.exif_transpose(src).convert("RGB"),
                               PHOTO_POST_DIMENSIONS, Image.LANCZOS)
    except Exception:
        return _photo_post_rejected("photo decode fail — corrupt ho sakti hai")

    lines, contrast = [], None
    if caption:
        draw = ImageDraw.Draw(img)
        max_width = PHOTO_POST_DIMENSIONS[0] - 2 * _PHOTO_POST_MARGIN_X
        wrapped = _wrap_caption(draw, caption, max_width)
        if wrapped is None:
            return _photo_post_rejected(
                "caption 4 line mein nahi aaya ya font nahi mila")
        lines, font, size = wrapped
        line_h = int(size * 1.25)
        pad = 24
        box_h = line_h * len(lines) + 2 * pad
        box_y1 = PHOTO_POST_DIMENSIONS[1] - _PHOTO_POST_SAFE_BOTTOM
        box_y0 = box_y1 - box_h
        if box_y0 < _PHOTO_POST_SAFE_TOP:
            return _photo_post_rejected("caption safe zone se bahar hai")
        box = (_PHOTO_POST_MARGIN_X - pad, box_y0,
               PHOTO_POST_DIMENSIONS[0] - _PHOTO_POST_MARGIN_X + pad, box_y1)
        contrast = _white_text_contrast(img, box)
        if contrast < _PHOTO_POST_CONTRAST_MIN:
            # Ek halki scrim (0.45) bright photo par kaafi nahi thi
            # (nightly #17: contrast 3.8 par asal photo ruk gayi).
            # Asli crop se badhti scrim lagao, har baar naapo — gate
            # wahi 4.5 rahega, jhootha pass nahi, photo Approval
            # tak jayegi jab text asal mein padhne layak ho.
            _orig = img.crop(box)
            scrim = Image.new("RGB", (box[2] - box[0], box[3] - box[1]),
                              (0, 0, 0))
            for _alpha in (_PHOTO_POST_SCRIM_ALPHA, 0.6, 0.75, 0.88):
                img.paste(Image.blend(_orig, scrim, _alpha),
                          (box[0], box[1]))
                contrast = _white_text_contrast(img, box)
                if contrast >= _PHOTO_POST_CONTRAST_MIN:
                    break
            if contrast < _PHOTO_POST_CONTRAST_MIN:
                return _photo_post_rejected(
                    f"contrast scrim ke baad bhi kam hai: {contrast}")
        draw = ImageDraw.Draw(img)
        y = box_y0 + pad
        for line in lines:
            w = draw.textlength(line, font=font)
            draw.text(((PHOTO_POST_DIMENSIONS[0] - w) / 2, y), line,
                      font=font, fill=(255, 255, 255),
                      stroke_width=2, stroke_fill=(0, 0, 0))
            y += line_h

    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=92)
    rendered = buf.getvalue()
    novelty_hash = hashlib.sha256(rendered).hexdigest()
    if novelty_hash in seen:
        return _photo_post_rejected("duplicate photo post (novelty gate)")
    out_path = os.path.join(output_dir,
                            f"photo_post_{novelty_hash[:16]}.jpg")
    if os.path.islink(out_path):
        return _photo_post_rejected(
            "duplicate photo post (output pehle se maujood hai)")
    if os.path.exists(out_path):
        # Apna hi pichhla render (upload fail ke baad retry):
        # bytes ekdum wahi hon toh idempotent ok — pehle retry
        # hamesha "duplicate" par blocked ho jati thi. Alag bytes
        # = asal takraav, reject barkarar. seen_hashes wala
        # duplicate gate upar pehle hi lag chuka hai.
        try:
            with open(out_path, "rb") as _ef:
                _existing = _ef.read()
        except OSError:
            _existing = None
        if _existing != rendered:
            return _photo_post_rejected(
                "duplicate photo post (output pehle se maujood hai)")
        return {"status": "ok", "reason": None, "output_path": out_path,
                "dimensions": PHOTO_POST_DIMENSIONS,
                "contrast_ratio": contrast, "novelty_hash": novelty_hash,
                "caption_lines": lines, "dry_run": True}
    try:
        fd, tmp_path = tempfile.mkstemp(dir=output_dir,
                                        prefix=".photo_post_",
                                        suffix=".jpg")
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(rendered)
            os.replace(tmp_path, out_path)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass  # C49:CLEANUP
            raise
    except OSError:
        return _photo_post_rejected("output file nahi bani")
    return {"status": "ok", "reason": None, "output_path": out_path,
            "dimensions": PHOTO_POST_DIMENSIONS,
            "contrast_ratio": contrast, "novelty_hash": novelty_hash,
            "caption_lines": lines, "dry_run": True}
