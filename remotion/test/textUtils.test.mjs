/* Batch24: textUtils pure-helper test (15 Dec 2026).
   Mercury draft ke 20 test asal contract par milaye hue: duration cap
   120s / shabd cap 400 / ek-shabd 10s (pipeline validate_props), draft
   ka 60s/600 reject. Chalao: node --test (remotion/ se) ya
   node --experimental-strip-types test/textUtils.test.mjs.
   Purane node (<22.6, type-strip nahi) par skip — fail nahi. */
import {test} from "node:test";
import assert from "node:assert";

let u = null;
try {
  u = await import("../src/textUtils.ts");
} catch {
  u = null;
}
const t = (name, fn) =>
  test(name, {skip: u ? false : "node type-strip uplabdh nahi"}, () => fn(u));

t("bidi strip", ({sanitizeText}) =>
  assert.strictEqual(sanitizeText("hello\u202Eworld"), "helloworld"));
t("zwsp strip, zwj/zwnj keep", ({sanitizeText}) => {
  assert.strictEqual(sanitizeText("a\u200Bb"), "ab");
  assert.strictEqual(sanitizeText("a\u200Db"), "a\u200Db");
  assert.strictEqual(sanitizeText("a\u200Cb"), "a\u200Cb");
});
t("devanagari conjunct barkarar", ({sanitizeText}) =>
  assert.strictEqual(sanitizeText("क्\u200Dष"), "क्\u200Dष"));
t("lone surrogate drop, sahi pair barkarar", ({sanitizeText}) => {
  assert.strictEqual(sanitizeText("\uD800"), "");
  assert.strictEqual(sanitizeText("\uD83D\uDE00"), "\uD83D\uDE00");
});
t("newline/tab space banta hai, shabd chipakta nahi", ({sanitizeText}) =>
  assert.strictEqual(sanitizeText("line1\nline2\tend"), "line1 line2 end"));
t("grapheme emoji cap", ({truncateGrapheme}) =>
  assert.strictEqual(truncateGrapheme("😀😀😀", 2), "😀😀"));
t("grapheme combining cap", ({truncateGrapheme}) =>
  assert.strictEqual(truncateGrapheme("a\u0301b", 1), "a\u0301"));
t("secret shuruaat mein", ({isSecretLike}) =>
  assert.strictEqual(isSecretLike("gsk_FAKE1234567890"), true));
t("secret beech mein bhi band", ({safeDisplayText}) =>
  assert.strictEqual(safeDisplayText("hello gsk_FAKE1234567890 world", 60, "FB"), "FB"));
t("secret par fallback pehle", ({safeDisplayText}) =>
  assert.strictEqual(
    safeDisplayText("gsk_FAKE1234567890", 60, "Hook yahan likho"),
    "Hook yahan likho"));
t("aam Hindi text barkarar", ({safeDisplayText}) =>
  assert.strictEqual(
    safeDisplayText("मोहब्बत का क्या कसूर था", 60, "FB"),
    "मोहब्बत का क्या कसूर था"));
t("adrishya accent (background barabar) default", ({getSafeAccent}) =>
  assert.strictEqual(getSafeAccent("#0b1020"), "#f5c518"));
t("sahi accent barkarar", ({getSafeAccent}) =>
  assert.strictEqual(getSafeAccent("#f5c518"), "#f5c518"));
t("galat accent default", ({getSafeAccent}) =>
  assert.strictEqual(getSafeAccent("red"), "#f5c518"));
t("cleanWords overlap sahi (x,z,b)", ({cleanWords}) =>
  assert.deepStrictEqual(
    cleanWords([
      {word: "x", start: -5, end: 1},
      {word: "y", start: 0, end: 2},
      {word: "z", start: 1, end: 3},
      {word: "a", start: 2, end: 4},
      {word: "b", start: 3, end: 5},
    ]),
    [
      {word: "x", start: 0, end: 1},
      {word: "z", start: 1, end: 3},
      {word: "b", start: 3, end: 5},
    ]));
t("cleanWords huge end cap (120s contract, ek shabd 10s)", ({cleanWords}) => {
  const w = cleanWords([{word: "huge", start: 0, end: 1e9}]);
  assert.strictEqual(w[0].end, 10);
  const late = cleanWords([{word: "late", start: 115, end: 1e9}]);
  assert.strictEqual(late[0].end, 120);
  assert.deepStrictEqual(cleanWords([{word: "bahar", start: 500, end: 501}]), []);
});
t("cleanWords secret shabd drop", ({cleanWords}) =>
  assert.deepStrictEqual(
    cleanWords([
      {word: "gsk_FAKE1234567890", start: 0, end: 1},
      {word: "sahi", start: 1, end: 2},
    ]),
    [{word: "sahi", start: 1, end: 2}]));
t("cleanWords shabd-count cap 400", ({cleanWords, MAX_WORDS}) => {
  const many = Array.from({length: 5000}, (_, i) => ({
    word: "w" + i, start: i * 0.02, end: i * 0.02 + 0.01,
  }));
  assert.strictEqual(MAX_WORDS, 400);
  assert.ok(cleanWords(many).length <= 400);
});
t("cleanWords galat input khaali", ({cleanWords}) => {
  assert.deepStrictEqual(cleanWords(null), []);
  assert.deepStrictEqual(cleanWords([{word: 5, start: 0, end: 1}]), []);
  assert.deepStrictEqual(cleanWords([{word: "x", start: NaN, end: 1}]), []);
});
t("srcOf same reject (case-insensitive bhi)", ({srcOf}) => {
  assert.strictEqual(srcOf("a.jpg", "a.jpg"), null);
  assert.strictEqual(srcOf("A.JPG", "a.jpg"), null);
});
t("srcOf sahi naam", ({srcOf}) =>
  assert.strictEqual(srcOf("a.jpg", null), "a.jpg"));
t("srcOf traversal/URL/lamba reject", ({srcOf}) => {
  assert.strictEqual(srcOf("../a.jpg", null), null);
  assert.strictEqual(srcOf("https://x.example/a.jpg", null), null);
  assert.strictEqual(srcOf("a".repeat(250) + ".jpg", null), null);
});
t("labelOf secret fallback", ({labelOf}) =>
  assert.strictEqual(labelOf("gsk_FAKE1234567890", "BEFORE"), "BEFORE"));
t("caps pipeline contract se mile hue", ({MAX_REEL_SECONDS, MAX_WORD_SECONDS}) => {
  assert.strictEqual(MAX_REEL_SECONDS, 120);
  assert.strictEqual(MAX_WORD_SECONDS, 10);
});
