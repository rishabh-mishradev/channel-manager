// textUtils.ts — Remotion templates ke pure helper (Batch24, 15 Dec 2026).
// Mercury draft (docs/MERCURY-REMOTION-TSX-HARDENING-15DEC.md) ko asal
// code se verify karke joda gaya. captionUtils alag file nahi banayi:
// uska "./textUtils.ts" import node-test ke liye chahiye tha par Remotion
// bundler/tsconfig (bundler resolution) extensionless maangta hai — ek
// file dono jagah chalti hai (component "./textUtils", test ".ts" ke saath).
//
// Caps pipeline/remotion_render.py validate_props ke contract se mile
// hue hain (dusri parat, pehli wahi hai): duration 120s (draft ka 60s
// asal 120s contract ko kaat deta, isliye reject), words 400, ek shabd
// zyada se zyada 10s, shabd 30 akshar.
export const MAX_REEL_SECONDS = 120;
export const MAX_WORDS = 400;
export const MAX_WORD_SECONDS = 10;
export const MAX_WORD_LENGTH = 30;
export const MAX_SRC_LENGTH = 200;

export const BACKGROUND_COLOR = "#0b1020";
export const DEFAULT_ACCENT = "#f5c518";
const MIN_CONTRAST = 3.0;

// ZWJ (U+200D) / ZWNJ (U+200C) Devanagari conjunct ke liye zaroori hain.
const ALLOWED_SPECIAL = new Set([0x200c, 0x200d]);

// Bidi control, zero-width, BOM, C0/C1 control — render mein nahi jayenge.
const FORBIDDEN_RANGES: Array<[number, number]> = [
  [0x200b, 0x200b], // zero-width space
  [0x200e, 0x200f], // LRM, RLM
  [0x202a, 0x202e], // LRE, RLE, PDF, LRO, RLO
  [0x2066, 0x2069], // LRI, RLI, FSI, PDI
  [0xfeff, 0xfeff], // BOM
  [0x0000, 0x001f], // C0 controls
  [0x0080, 0x009f], // C1 controls
];

function isForbiddenChar(code: number): boolean {
  if (ALLOWED_SPECIAL.has(code)) return false;
  for (const [lo, hi] of FORBIDDEN_RANGES) {
    if (code >= lo && code <= hi) return true;
  }
  return false;
}

/**
 * Forbidden control / bidi / BOM / lone surrogate hatao; ZWJ/ZWNJ rakho.
 * Tab/newline space banta hai (shabd chipkega nahi).
 */
export function sanitizeText(input: string): string {
  if (typeof input !== "string") return "";
  let result = "";
  for (let i = 0; i < input.length; i++) {
    const code = input.charCodeAt(i);
    if (code >= 0xd800 && code <= 0xdbff) {
      if (i + 1 < input.length) {
        const next = input.charCodeAt(i + 1);
        if (next >= 0xdc00 && next <= 0xdfff) {
          result += input[i] + input[i + 1];
          i++;
          continue;
        }
      }
      continue; // lone high surrogate
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      continue; // lone low surrogate
    }
    if (code === 0x09 || code === 0x0a || code === 0x0d) {
      result += " ";
    } else if (!isForbiddenChar(code)) {
      result += input[i];
    }
  }
  return result;
}

/**
 * Grapheme cluster gin kar kaato — slice(0,max) surrogate pair aur
 * Devanagari akshar todta tha. Intl.Segmenter na ho toh code-point slice.
 */
export function truncateGrapheme(text: string, max: number): string {
  if (max <= 0) return "";
  if (text.length <= max) return text;
  if (typeof Intl !== "undefined" && typeof (Intl as any).Segmenter === "function") {
    try {
      const segmenter = new (Intl as any).Segmenter("en", {granularity: "grapheme"});
      let result = "";
      let count = 0;
      for (const seg of segmenter.segment(text)) {
        if (count >= max) break;
        result += seg.segment;
        count++;
      }
      return result;
    } catch {
      // fallback neeche
    }
  }
  return Array.from(text).slice(0, max).join("");
}

/** API key / secret jaisa text — string mein kahin bhi ho, sirf shuruaat nahi. */
export function isSecretLike(text: string): boolean {
  return /(gsk_|ghp_|github_pat_|hf_|xox[baprs]-)[A-Za-z0-9_-]{8,}/.test(text)
    || /AIza[A-Za-z0-9_-]{10,}/.test(text)
    || /\bsk-[A-Za-z0-9]{10,}/.test(text)
    || /Bearer\s+\S{8,}/i.test(text)
    || /api[_-]?key\s*[:=]\s*\S+/i.test(text)
    || (text.includes("-----BEGIN ") && text.includes("PRIVATE KEY-----"));
}

/**
 * Safe display string: sanitize + secret par fallback + grapheme cap.
 * Khaali/secret ho toh fallback (fallback bhi khaali ho toh "[redacted]").
 */
export function safeDisplayText(value: unknown, maxLength: number, fallback = ""): string {
  if (typeof value !== "string") return fallback;
  const cleaned = sanitizeText(value).trim();
  if (!cleaned) return fallback;
  if (isSecretLike(cleaned)) return fallback || "[redacted]";
  return truncateGrapheme(cleaned, maxLength);
}

function hexToRgb(hex: string): [number, number, number] | null {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return null;
  const int = parseInt(m[1] ?? "0", 16);
  return [(int >> 16) & 255, (int >> 8) & 255, int & 255];
}

function luminance(rgb: [number, number, number]): number {
  const [r, g, b] = rgb.map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG contrast ratio do hex rangon ke beech. */
export function contrastRatio(hex1: string, hex2: string): number {
  const rgb1 = hexToRgb(hex1);
  const rgb2 = hexToRgb(hex2);
  if (!rgb1 || !rgb2) return 0;
  const l1 = luminance(rgb1);
  const l2 = luminance(rgb2);
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

/**
 * Accent jaancho: galat hex ya background (#0b1020) par adrishya rang
 * (contrast < 3) ho toh default peela. Pehle #0b1020 regex pass karke
 * adrishya text ban jata tha.
 */
export function getSafeAccent(value: unknown): string {
  if (typeof value !== "string" || !/^#[0-9a-f]{6}$/i.test(value)) {
    return DEFAULT_ACCENT;
  }
  if (contrastRatio(value, BACKGROUND_COLOR) < MIN_CONTRAST) {
    return DEFAULT_ACCENT;
  }
  return value.toLowerCase();
}

// BeforeAfter pure helper yahan, taaki node test react/remotion import
// kiye bina chale.
const SRC_OK =
  /^[A-Za-z0-9][A-Za-z0-9._-]*(\/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$/i;

/**
 * src sirf public/ ke andar ka relative jpg/png/webp naam, lambai cap ke
 * saath. Dono src ek hi file hon (case-insensitive, pipeline _norm_src
 * jaisa) toh dusra reject — nakli before/after nahi banega.
 */
export function srcOf(v: unknown, otherSrc: string | null): string | null {
  if (typeof v !== "string") return null;
  if (v.length > MAX_SRC_LENGTH) return null;
  if (!SRC_OK.test(v) || v.split("/").includes("..")) return null;
  if (otherSrc !== null && v.toLowerCase() === otherSrc.toLowerCase()) return null;
  return v;
}

export function labelOf(v: unknown, fallback: string): string {
  return safeDisplayText(v, 24, fallback);
}

export interface CaptionWord {
  word: string;
  start: number;
  end: number;
}

/**
 * Caption shabd saaf karo: galat item drop, negative start 0 par clamp,
 * end 120s aur ek-shabd-10s cap ke andar (end=1e9 par duration
 * 30000000015 frame ban jata tha — render hang/quota ka raasta),
 * secret-jaisa shabd drop, sort + overlap drop, kul 400 shabd cap.
 */
export function cleanWords(v: unknown): CaptionWord[] {
  if (!Array.isArray(v)) return [];
  const raw: CaptionWord[] = [];
  for (const item of v) {
    if (!item || typeof item !== "object") continue;
    const w = item as Record<string, unknown>;
    if (typeof w.word !== "string") continue;
    if (typeof w.start !== "number" || !Number.isFinite(w.start)) continue;
    if (typeof w.end !== "number" || !Number.isFinite(w.end)) continue;
    const start = Math.max(0, w.start);
    const end = Math.min(
      MAX_REEL_SECONDS,
      start + MAX_WORD_SECONDS,
      Math.max(start + 0.01, w.end),
    );
    if (end <= start) continue;
    if (isSecretLike(w.word)) continue;
    const word = safeDisplayText(w.word, MAX_WORD_LENGTH);
    if (!word) continue;
    raw.push({word, start, end});
  }
  raw.sort((a, b) => a.start - b.start);
  const out: CaptionWord[] = [];
  for (const w of raw) {
    // noUncheckedIndexedAccess: last undefined ho sakta hai type mein
    const last = out[out.length - 1];
    if (!last || w.start >= last.end) {
      out.push(w);
      if (out.length >= MAX_WORDS) break;
    }
  }
  return out;
}
