"""
Tests for realworld_analytics.py hardening patch.
Offline, stdlib only.

Covers every gap from the hardening spec:
  1. CSV numeric validation (fractional counts, retention, avg_percentage_viewed)
  2. Duplicate/unknown headers rejected
  3. Source metadata validation
  4. Title validation (controls, bidi, surrogates, secrets; Devanagari preserved)
  5. Input text validation (non-str, NUL, lone surrogate, empty/header-only)
  6. channel_deep_analysis validation (malformed records, duplicates, timezone)
  7. Findings/experiments honesty (IDEA_ONLY, insufficient_evidence)
  8. render_channel_report_md validation + markdown escaping + redaction
  9. write_outputs validation (symlink/hardlink refusal, atomic write, JSON)
 10. metrics_dictionary units clarification
"""

import unittest
import json
import math
import sys, os as _os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, _os.path.join(_os.path.dirname(__file__), "..", ".."))

from pipeline.realworld_analytics import (
    parse_csv_metrics_strict,
    metrics_dictionary,
    channel_deep_analysis,
    render_channel_report_md,
    write_outputs,
    ALLOWED_CHANNELS,
    ALLOWED_PLATFORMS,
    CONFIDENCE_LOW,
    CONFIDENCE_PRELIMINARY,
    CONFIDENCE_STRONG,
    CONFIDENCE_NO_DATA,
)


VALID_SHA = "a" * 64


def _base_kwargs(**overrides):
    kwargs = {
        "channel": "snapbakchod",
        "platform": "youtube",
        "source_id": "src1",
        "file_name": "test.csv",
        "file_sha256": VALID_SHA,
        "export_start": "2025-11-01",
        "export_end": "2025-11-30",
        "imported_at": "2025-12-01T00:00:00",
    }
    kwargs.update(overrides)
    return kwargs


HEADER = ("title,views,reach,likes,comments,shares,saves,"
          "retention,avg_percentage_viewed\n")


# =====================================================================
# Gap 1: CSV numeric validation
# =====================================================================
class TestGap1_CSVNumericValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_fractional_views_rejected(self):
        csv_text = HEADER + "A,10.5,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("integer", result["errors"][0]["error"])

    def test_fractional_likes_rejected(self):
        csv_text = HEADER + "A,100,10,1.5,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("integer", result["errors"][0]["error"])

    def test_retention_5_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("between 0 and 1", result["errors"][0]["error"])

    def test_retention_negative_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,-0.1,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("negative value", result["errors"][0]["error"])

    def test_avg_percentage_viewed_9999_rejected(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,9999\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("between 0 and 100", result["errors"][0]["error"])

    def test_avg_percentage_viewed_0_6_accepted(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,0.6\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertAlmostEqual(result["records"][0]["avg_percentage_viewed"], 0.6)

    def test_integer_float_string_accepted(self):
        csv_text = HEADER + "A,100.0,10.0,1.0,1.0,1.0,1.0,0.5,50.0\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        rec = result["records"][0]
        self.assertEqual(rec["views"], 100)
        self.assertEqual(rec["reach"], 10)
        self.assertEqual(rec["likes"], 1)

    def test_nan_rejected(self):
        csv_text = HEADER + "A,NaN,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("NaN", result["errors"][0]["error"])

    def test_inf_rejected(self):
        csv_text = HEADER + "A,inf,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("infinity", result["errors"][0]["error"])

    def test_negative_views_rejected(self):
        csv_text = HEADER + "A,-5,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("negative", result["errors"][0]["error"])

    def test_huge_count_rejected(self):
        csv_text = HEADER + f"A,{10**16},10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("too large", result["errors"][0]["error"])

    def test_zero_views_accepted(self):
        csv_text = HEADER + "A,0,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["views"], 0)

    def test_error_message_does_not_echo_raw_value(self):
        csv_text = HEADER + "A,notanumber,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["errors"]), 1)
        self.assertNotIn("notanumber", result["errors"][0]["error"])

    def test_derived_rates_finite_or_none(self):
        csv_text = HEADER + "A,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        rec = result["records"][0]
        for key in ["views_per_day", "engagement_by_views", "comment_rate", "share_rate"]:
            val = rec[key]
            if val is not None:
                self.assertTrue(math.isfinite(val), f"{key} must be finite")


# =====================================================================
# Gap 2: Duplicate / unknown headers
# =====================================================================
class TestGap2_HeaderValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_duplicate_header_rejected(self):
        csv_text = "title,views,views,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,1,2,1,1,1,1,0.5,50\n"
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("duplicate column", str(ctx.exception))

    def test_unknown_column_rejected(self):
        csv_text = HEADER.replace("avg_percentage_viewed", "avg_percentage_viewed,extra") + "A,1,2,1,1,1,1,0.5,50,99\n"
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("unknown columns", str(ctx.exception))

    def test_header_strip_and_bom_only(self):
        csv_text = "\ufeff" + HEADER + "A,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)

    def test_case_sensitive_header(self):
        # "Title" is not "title" — should be rejected as unknown
        csv_text = "Title,views,reach,likes,comments,shares,saves,retention,avg_percentage_viewed\nA,1,2,1,1,1,1,0.5,50\n"
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(csv_text, **self.kwargs)


# =====================================================================
# Gap 3: Source metadata validation
# =====================================================================
class TestGap3_SourceMetadataValidation(unittest.TestCase):

    def test_invalid_sha256_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_sha256="abc123"))
        self.assertIn("64 hex", str(ctx.exception))

    def test_sha256_non_hex_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_sha256="z" * 64))

    def test_file_name_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="../../etc/passwd"))

    def test_file_name_not_csv_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="data.txt"))

    def test_file_name_control_char_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(file_name="bad\n.csv"))

    def test_secret_like_source_id_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345"))

    def test_source_id_invalid_chars_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="src id!"))

    def test_source_id_too_long_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(source_id="x" * 129))

    def test_imported_at_before_export_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(
                HEADER,
                **_base_kwargs(imported_at="2025-11-15T00:00:00"))

    def test_export_end_before_start_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(
                HEADER,
                **_base_kwargs(export_start="2025-11-30", export_end="2025-11-01"))

    def test_timezone_aware_dates_accepted(self):
        kwargs = _base_kwargs(
            export_start="2025-11-01T00:00:00+05:30",
            export_end="2025-11-30T00:00:00+05:30",
            imported_at="2025-12-01T00:00:00+05:30",
        )
        result = parse_csv_metrics_strict(HEADER + "A,100,10,1,1,1,1,0.5,50\n", **kwargs)
        self.assertEqual(len(result["records"]), 1)


# =====================================================================
# Gap 4: Title validation
# =====================================================================
class TestGap4_TitleValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_title_with_newline_rejected(self):
        csv_text = HEADER + '"A\nB",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("control", result["errors"][0]["error"])

    def test_title_with_bidi_rejected(self):
        csv_text = HEADER + '"A\u202eB",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("bidirectional", result["errors"][0]["error"])

    def test_title_with_lone_surrogate_rejected(self):
        csv_text = HEADER + '"A\ud800B",100,10,1,1,1,1,0.5,50\n'
        with self.assertRaises(ValueError) as ctx:
            parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertIn("lone surrogate", str(ctx.exception))

    def test_title_with_secret_rejected(self):
        csv_text = HEADER + '"ghp_' '1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("secret", result["errors"][0]["error"])

    def test_title_too_long_rejected(self):
        long_title = "x" * 501
        csv_text = HEADER + f'"{long_title}",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertIn("too long", result["errors"][0]["error"])

    def test_devanagari_title_preserved(self):
        csv_text = HEADER + "वीडियो,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], "वीडियो")

    def test_devanagari_zwj_preserved(self):
        title = "क\u200dष"  # ZWJ U+200D
        csv_text = HEADER + f"{title},100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], title)

    def test_devanagari_zwnj_preserved(self):
        title = "क\u200cष"  # ZWNJ U+200C
        csv_text = HEADER + f"{title},100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], title)

    def test_emoji_title_preserved(self):
        csv_text = HEADER + "🎉 Video,100,10,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 1)
        self.assertEqual(result["records"][0]["title"], "🎉 Video")

    def test_error_message_does_not_echo_title(self):
        csv_text = HEADER + '"Bad\u202eTitle",100,10,1,1,1,1,0.5,50\n'
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["errors"]), 1)
        self.assertNotIn("Bad", result["errors"][0]["error"])
        self.assertNotIn("\u202e", result["errors"][0]["error"])


# =====================================================================
# Gap 5: Input text validation
# =====================================================================
class TestGap5_InputTextValidation(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_non_str_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(12345, **self.kwargs)

    def test_nul_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("A\x00B", **self.kwargs)

    def test_lone_surrogate_input_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("A\ud800B", **self.kwargs)

    def test_empty_text_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("", **self.kwargs)

    def test_whitespace_only_rejected(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict("   \n  ", **self.kwargs)

    def test_header_only_returns_zero_records_with_error(self):
        result = parse_csv_metrics_strict(HEADER, **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)
        self.assertIn("no data rows", result["errors"][0]["error"])
        self.assertEqual(result["source"]["record_count"], 0)

    def test_size_cap_chars(self):
        big = "x" * (1_000_001)
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(big, **self.kwargs)

    def test_size_cap_bytes(self):
        # 1M chars of 4-byte UTF-8 = 4MB > 2MB byte cap
        big = "\U0001F600" * 600_000
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(big, **self.kwargs)


# =====================================================================
# Gap 6: channel_deep_analysis validation
# =====================================================================
def _make_record(title="A", views=100, channel="snapbakchod", platform="youtube",
                 export_end="2025-11-30", source_id="src1", **overrides):
    rec = {
        "title": title,
        "views": views,
        "reach": 10,
        "likes": 1,
        "comments": 1,
        "shares": 1,
        "saves": 1,
        "retention": 0.5,
        "avg_percentage_viewed": 50,
        "channel": channel,
        "platform": platform,
        "source_id": source_id,
        "export_end": export_end,
    }
    if isinstance(views, (int, float)) and not isinstance(views, bool):
        rec["views_per_day"] = views / 29 if views is not None else None
        rec["engagement_by_views"] = 3 / views if views else None
        rec["comment_rate"] = 1 / views if views else None
        rec["share_rate"] = 1 / views if views else None
    else:
        rec["views_per_day"] = None
        rec["engagement_by_views"] = None
        rec["comment_rate"] = None
        rec["share_rate"] = None
    rec.update(overrides)
    return rec


class TestGap6_ChannelDeepAnalysisValidation(unittest.TestCase):

    def test_records_must_be_list(self):
        with self.assertRaises(ValueError):
            channel_deep_analysis({"title": "A"}, "snapbakchod", today="2025-12-01")

    def test_non_dict_record_rejected(self):
        with self.assertRaises(ValueError) as ctx:
            channel_deep_analysis(["not a dict"], "snapbakchod", today="2025-12-01")
        self.assertIn("0", str(ctx.exception))

    def test_nan_views_rejected(self):
        rec = _make_record(views=float("nan"))
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_inf_views_rejected(self):
        rec = _make_record(views=float("inf"))
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_negative_views_rejected(self):
        rec = _make_record(views=-100)
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_bool_views_rejected(self):
        rec = _make_record(views=True)
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_string_views_rejected(self):
        rec = _make_record(views="100")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_missing_title_rejected(self):
        rec = _make_record()
        del rec["title"]
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_garbage_platform_rejected(self):
        rec = _make_record(platform="tiktok")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_invalid_export_end_rejected(self):
        rec = _make_record(export_end="not-a-date")
        with self.assertRaises(ValueError):
            channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")

    def test_duplicate_records_deduped(self):
        recs = [_make_record(title="A", source_id="src1") for _ in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["duplicates_excluded"], 9)
        self.assertEqual(analysis["primary_28d"]["count"], 1)
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_LOW)

    def test_timezone_aware_export_end_vs_naive_today(self):
        rec = _make_record(export_end="2025-11-30T00:00:00+05:30")
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_naive_export_end_vs_timezone_aware_today(self):
        rec = _make_record(export_end="2025-11-30")
        analysis = channel_deep_analysis(
            [rec], "snapbakchod", today="2025-12-01T00:00:00+05:30")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_views_none_excluded_from_median_top_weak(self):
        recs = [
            _make_record(title="A", views=None, views_per_day=None),
            _make_record(title="B", views=100),
            _make_record(title="C", views=200),
            _make_record(title="D", views=300),
        ]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 4)
        self.assertEqual(analysis["primary_28d"]["median_views"], 200)
        self.assertEqual(len(analysis["primary_28d"]["top3"]), 3)
        self.assertEqual(analysis["primary_28d"]["top3"][0]["title"], "D")
        # Missing views counted in findings
        missing = [f for f in analysis["findings"] if f.get("missing_metric_count", 0) > 0]
        self.assertTrue(missing)

    def test_missing_optional_metrics_allowed(self):
        rec = _make_record(likes=None, comments=None, shares=None, saves=None,
                           engagement_by_views=None, comment_rate=None, share_rate=None)
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 1)

    def test_mixed_channel_records_raise(self):
        recs = [_make_record(title="A"), _make_record(title="B", channel="ramtech")]
        with self.assertRaises(ValueError):
            channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")

    def test_future_record_excluded(self):
        rec = _make_record(export_end="2026-01-15")
        analysis = channel_deep_analysis([rec], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["count"], 0)
        self.assertEqual(analysis["secondary_90d"]["count"], 0)
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)

    def test_weak3_weakest_first(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(6)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["weak3"][0]["title"], "V0")
        self.assertEqual(analysis["primary_28d"]["top3"][0]["title"], "V5")


# =====================================================================
# Gap 7: Findings/experiments honesty
# =====================================================================
class TestGap7_FindingsExperimentsHonesty(unittest.TestCase):

    def test_all_experiments_idea_only_insufficient_evidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(len(analysis["experiments"]), 3)
        for exp in analysis["experiments"]:
            self.assertEqual(exp["type"], "IDEA_ONLY")
            self.assertTrue(exp["insufficient_evidence"])
            self.assertNotIn("will increase", exp["hypothesis"].lower())
            self.assertNotIn("will affect", exp["hypothesis"].lower())

    def test_supporting_record_ids_deduped(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1), source_id="same") for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for f in analysis["findings"]:
            ids = f.get("supporting_record_ids", [])
            self.assertEqual(len(ids), len(set(ids)), f"duplicate ids in finding: {f}")

    def test_supporting_record_ids_no_secrets(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1), source_id="ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345") for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for f in analysis["findings"]:
            for sid in f.get("supporting_record_ids", []):
                self.assertNotIn("ghp_", sid)

    def test_format_comparison_only_allowed_platforms(self):
        recs = [
            _make_record(title="A", views=100, platform="youtube"),
            _make_record(title="B", views=200, platform="instagram"),
        ]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for p in analysis["primary_28d"]["format_comparison"]:
            self.assertIn(p, ALLOWED_PLATFORMS)

    def test_format_comparison_finite_or_none(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(5)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        for p, data in analysis["primary_28d"]["format_comparison"].items():
            if data["avg_views"] is not None:
                self.assertTrue(math.isfinite(data["avg_views"]))
            if data["median_views"] is not None:
                self.assertTrue(math.isfinite(data["median_views"]))


# =====================================================================
# Gap 8: render_channel_report_md validation + escaping
# =====================================================================
class TestGap8_RenderReport(unittest.TestCase):

    def _minimal_analysis(self):
        return {
            "channel": "snapbakchod",
            "today": "2025-12-01",
            "primary_28d": {
                "records": [],
                "count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "top3": [],
                "weak3": [],
                "median_views": None,
                "format_comparison": {},
            },
            "secondary_90d": {"records": [], "count": 0},
            "findings": [{
                "finding": "No data",
                "supporting_record_ids": [],
                "sample_size": 0,
                "data_period": "28d",
                "missing_metric_count": 0,
                "confidence": CONFIDENCE_NO_DATA,
                "limitations": ["none"],
                "recommended_action": "collect data",
            }],
            "experiments": [],
        }

    def test_malformed_analysis_raises_valueerror(self):
        with self.assertRaises(ValueError):
            render_channel_report_md("not a dict")
        with self.assertRaises(ValueError):
            render_channel_report_md({"channel": "snapbakchod"})
        with self.assertRaises(ValueError):
            render_channel_report_md({"channel": "snapbakchod", "primary_28d": {}, "secondary_90d": {}, "findings": [], "experiments": []})

    def test_markdown_injection_neutralized(self):
        analysis = self._minimal_analysis()
        analysis["findings"] = [{
            "finding": "Top performer: A\n## Fake Heading\n# Another",
            "supporting_record_ids": [],
            "sample_size": 1,
            "data_period": "28d",
            "missing_metric_count": 0,
            "confidence": CONFIDENCE_LOW,
            "limitations": ["none"],
            "recommended_action": "act",
        }]
        md, _ = render_channel_report_md(analysis)
        self.assertNotIn("\n## Fake Heading", md)
        self.assertNotIn("\n# Another", md)

    def test_secrets_redacted_in_markdown(self):
        analysis = self._minimal_analysis()
        analysis["findings"] = [{
            "finding": "Token: ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345",
            "supporting_record_ids": [],
            "sample_size": 1,
            "data_period": "28d",
            "missing_metric_count": 0,
            "confidence": CONFIDENCE_LOW,
            "limitations": ["none"],
            "recommended_action": "act",
        }]
        md, _ = render_channel_report_md(analysis)
        self.assertNotIn("ghp_1234567890", md)
        self.assertIn("[REDACTED]", md)

    def test_manifest_shape_unchanged(self):
        analysis = self._minimal_analysis()
        md, manifest = render_channel_report_md(analysis)
        self.assertEqual(manifest["output_dir"], "output/realworld-bulk-1/analytics/snapbakchod")
        self.assertEqual(len(manifest["files"]), 3)
        self.assertEqual(manifest["files"][0]["name"], "snapbakchod_report.md")
        self.assertEqual(manifest["files"][1]["name"], "snapbakchod_findings.json")
        self.assertEqual(manifest["files"][2]["name"], "snapbakchod_experiments.json")


# =====================================================================
# Gap 9: write_outputs validation
# =====================================================================
class TestGap9_WriteOutputs(unittest.TestCase):

    def _valid_analysis(self):
        return {
            "channel": "snapbakchod",
            "findings": [{"finding": "test", "sample_size": 1}],
            "experiments": [{"id": "exp1", "type": "IDEA_ONLY"}],
        }

    def test_write_outputs_creates_files(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            write_outputs(tmpdir, self._valid_analysis(), "# Report")
            base = Path(tmpdir)
            self.assertTrue((base / "snapbakchod_report.md").exists())
            self.assertTrue((base / "snapbakchod_findings.json").exists())
            self.assertTrue((base / "snapbakchod_experiments.json").exists())

    def test_non_finite_number_rejected(self):
        analysis = self._valid_analysis()
        analysis["findings"] = [{"finding": "test", "value": float("nan")}]
        with self.assertRaises(ValueError):
            write_outputs(tempfile.mkdtemp(), analysis, "# Report")

    def test_non_json_serializable_rejected(self):
        analysis = self._valid_analysis()
        analysis["findings"] = [{"finding": "test", "value": object()}]
        with self.assertRaises(ValueError):
            write_outputs(tempfile.mkdtemp(), analysis, "# Report")

    def test_markdown_must_be_str(self):
        with self.assertRaises(TypeError):
            write_outputs(tempfile.mkdtemp(), self._valid_analysis(), 123)

    def test_out_dir_must_not_be_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            f = Path(tmpdir) / "afile"
            f.write_text("x")
            with self.assertRaises(ValueError):
                write_outputs(str(f), self._valid_analysis(), "# Report")

    def test_refuses_symlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "target.txt"
            target.write_text("data")
            link = Path(tmpdir) / "snapbakchod_report.md"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, self._valid_analysis(), "# Report")

    def test_refuses_hardlink(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            target = Path(tmpdir) / "target.txt"
            target.write_text("data")
            link = Path(tmpdir) / "snapbakchod_report.md"
            _os.link(target, link)
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, self._valid_analysis(), "# Report")

    def test_secrets_redacted_before_write(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            analysis = self._valid_analysis()
            analysis["findings"] = [{"finding": "ghp_" "1234567890abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ012345"}]
            write_outputs(tmpdir, analysis, "# Report")
            content = (Path(tmpdir) / "snapbakchod_findings.json").read_text()
            self.assertNotIn("ghp_1234567890", content)
            self.assertIn("[REDACTED]", content)

    def test_atomic_write_no_partial_on_failure(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            # Force failure by making findings non-serializable
            analysis = self._valid_analysis()
            analysis["findings"] = [{"finding": "test", "value": object()}]
            with self.assertRaises(ValueError):
                write_outputs(tmpdir, analysis, "# Report")
            # No files should exist
            base = Path(tmpdir)
            self.assertFalse((base / "snapbakchod_report.md").exists())
            self.assertFalse((base / "snapbakchod_findings.json").exists())
            self.assertFalse((base / "snapbakchod_experiments.json").exists())

    def test_overwrite_regular_file_allowed(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            write_outputs(tmpdir, self._valid_analysis(), "# Report v1")
            write_outputs(tmpdir, self._valid_analysis(), "# Report v2")
            content = (Path(tmpdir) / "snapbakchod_report.md").read_text()
            self.assertIn("v2", content)


# =====================================================================
# Gap 10: metrics_dictionary units
# =====================================================================
class TestGap10_MetricsDictionary(unittest.TestCase):

    def test_units_clarified(self):
        d = metrics_dictionary()
        self.assertEqual(d["views"]["units"], "count")
        self.assertEqual(d["views"]["type"], "integer")
        self.assertEqual(d["retention"]["units"], "0-1")
        self.assertEqual(d["avg_percentage_viewed"]["units"], "0-100 percent")
        self.assertIn("unit_ambiguity", d["avg_percentage_viewed"])
        self.assertIn("NOT VERIFIED", d["avg_percentage_viewed"]["unit_ambiguity"])

    def test_derived_requires_accurate(self):
        d = metrics_dictionary()
        self.assertEqual(d["engagement_by_views"]["requires"], ["views", "likes", "comments", "shares"])
        self.assertEqual(d["views_per_day"]["requires"], ["views", "export_start", "export_end"])
        self.assertEqual(d["comment_rate"]["requires"], ["views", "comments"])
        self.assertEqual(d["share_rate"]["requires"], ["views", "shares"])


# =====================================================================
# Regression: existing behaviour preserved
# =====================================================================
class TestRegression_PreservedBehaviour(unittest.TestCase):

    def setUp(self):
        self.kwargs = _base_kwargs()

    def test_valid_parse(self):
        csv_text = HEADER + (
            "Video A,1000,500,50,10,5,20,0.5,0.6\n"
            "Video B,2000,800,100,20,10,30,0.6,0.7\n"
            "Video C,3000,1200,150,30,15,40,0.7,0.8\n"
        )
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 3)
        self.assertEqual(len(result["errors"]), 0)
        rec = result["records"][0]
        self.assertAlmostEqual(rec["views_per_day"], 1000 / 29, places=5)
        self.assertAlmostEqual(rec["engagement_by_views"], 0.065, places=5)

    def test_duplicate_dedupe_with_real_row_number(self):
        csv_text = (
            HEADER
            + "Bad,-1,1,1,1,1,1,0.5,50\n"
            + "A,100,200,1,1,1,1,0.5,50\n"
            + "A,100,200,1,1,1,1,0.5,50\n"
        )
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        dup = [e for e in result["errors"] if "duplicate" in e["error"]]
        self.assertEqual(dup[0]["row"], 4)
        self.assertNotIn("_row", result["records"][0])

    def test_wrong_channel_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(channel="invalid"))

    def test_wrong_platform_raises(self):
        with self.assertRaises(ValueError):
            parse_csv_metrics_strict(HEADER, **_base_kwargs(platform="tiktok"))

    def test_views_reach_separate(self):
        csv_text = HEADER + "A,100,200,1,1,1,1,0.5,50\n"
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        rec = result["records"][0]
        self.assertEqual(rec["views"], 100)
        self.assertEqual(rec["reach"], 200)
        self.assertNotEqual(rec["views"], rec["reach"])

    def test_max_rows(self):
        lines = [HEADER.rstrip("\n")]
        for i in range(10001):
            lines.append(f"Video{i},{i},0,0,0,0,0,0,0")
        csv_text = "\n".join(lines)
        result = parse_csv_metrics_strict(csv_text, **self.kwargs)
        self.assertEqual(len(result["records"]), 10000)
        self.assertGreaterEqual(len(result["errors"]), 1)

    def test_short_row_errors_not_crashes(self):
        result = parse_csv_metrics_strict(HEADER + "OnlyTitle\n", **self.kwargs)
        self.assertEqual(len(result["records"]), 0)
        self.assertEqual(len(result["errors"]), 1)

    def test_no_data_confidence(self):
        analysis = channel_deep_analysis([], "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_NO_DATA)
        self.assertEqual(len(analysis["findings"]), 1)

    def test_low_sample_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(4)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_LOW)

    def test_preliminary_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(7)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_PRELIMINARY)

    def test_strong_confidence(self):
        recs = [_make_record(title=f"V{i}", views=100 * (i + 1)) for i in range(10)]
        analysis = channel_deep_analysis(recs, "snapbakchod", today="2025-12-01")
        self.assertEqual(analysis["primary_28d"]["confidence"], CONFIDENCE_STRONG)


if __name__ == "__main__":
    unittest.main()
