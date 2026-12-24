# Mercury Remotion TSX hardening draft (15 Dec 2026)

Gap (probe se sabit, repeat nahi): `remotion/src/*.tsx` (Root/HookCard/WordCaption/BeforeAfter) par dedicated semantic hardening pehle nahi tha — props-contract guard pehli parat thi, ye uske aage ki kamiyan hain.
- Bidi U+202E / zero-width / secret-like text title/subtitle/channel/word/label mein verbatim render hota tha.
- `slice(0,max)` surrogate pair todta tha (59 akshar + emoji = lone high surrogate), Devanagari grapheme bhi kat sakta tha.
- WordCaption: negative start accept, word-count cap nahi (100000 shabd probe mein bache), shabd lambai bina cap.
- Root calculateMetadata: word end=1e9 par durationInFrames=30000000015 — render hang/quota jalne ka raasta.
- BeforeAfter: beforeSrc === afterSrc accept (nakli before/after), src lambai bina cap.
- Accent `#0b1020` (background ke barabar, adrishya) regex pass kar jata tha.

Mercury: low, max 65536, ek-ek call, 2 round kul 27,411 token (20,539 + 6,872). R1 overlay jaanch mein chookein miliं: secret sirf shuruaat mein pakda jata tha (beech wala `gsk_FAKE...` leak, probe se sabit), cleanWords test ki ummeed galat thi (x,y,a — asal sahi x,z,b), calculateMetadata mein invented `composition` param (Remotion 4 mein hota hi nahi, runtime crash), HookCard font bina wajah bahut chhota (title 96->64, quality regression), test import `dist/BeforeAfter.js` invented (react import + tsconfig ESNext/bundler se plain node require tootta). R2 sudhaar as-is reject: duplicate function definition, invented cleanWords signature (string->string[]), bidi strip gayab, ZWJ/ZWNJ todne wala code khud note karke chhoda. Sirf iraada liya; neeche ka code R1 + Muse adaptation hai, har adaptation code comment mein chihnit hai.

Jaanch (offline /tmp overlay, asal code untouched, network-zero): adapted pure helper test **20/20 PASS** (`node --experimental-strip-types`, textUtils+captionUtils import; bidi/ZWSP strip, ZWJ/ZWNJ + Devanagari conjunct barkarar, lone surrogate drop, grapheme emoji/combining, secret shuruaat+beech dono band, fallback precedence, accent contrast, cleanWords overlap x/z/b sahi, huge end 60s cap, secret shabd drop, count cap 600, srcOf same/traversal reject, labelOf fallback). TSX component compile/render jaanch nahi hui (remotion node_modules VM par nahi).

Behaviour owner ko batana hai: duration cap 60s (MAX_REEL_SECONDS, owner confirm kare — lambi song video isse kat jayegi, ye sirf WordCaption composition hai); word cap 600, shabd 30 grapheme; secret-like text fallback se badlega, secret shabd drop hoga; kam contrast accent #f5c518 ho jayega; same before/after src par laal error frame; HookCard asal font size/cap barkarar (60/140/40 grapheme).

NOT VERIFIED: asal Remotion render, Chromium Devanagari shaping, Windows, Intl.Segmenter purane Chromium mein (fallback code-point slice hai), calculateMetadata asal Remotion 4.0.290 signature par live jaanch. Kuch post/push/deploy/network nahi, posting taale band.

Apply notes: nayi file `remotion/src/textUtils.ts` + `captionUtils.ts`, chaaro TSX badlo, test `remotion/tests/` mein rakho aur `node --experimental-strip-types` se chalao (captionUtils ka `./textUtils.ts` import sirf node test ke liye hai — Remotion bundler ke liye apply lane `./textUtils` kare aur test import bhi milaye, ya dono jagah chalne wala roop pakka kare). remotion/ ka deploy mirror nahi hai.

---

## `remotion/src/textUtils.ts`

```typescript
// textUtils.ts
// Pure helper functions shared across Remotion components.

export const MAX_REEL_SECONDS = 60; // Reasonable reel limit; owner can adjust.
export const MAX_WORDS = 600; // 60s reel, ~10 shabd/sec se zyada kabhi nahi
export const MAX_WORD_LENGTH = 30; // render slice bhi 30 hai
export const MAX_SRC_LENGTH = 200;

export const BACKGROUND_COLOR = '#0b1020';
export const DEFAULT_ACCENT = '#f5c518';
const MIN_CONTRAST = 3.0;

// Characters that are allowed to pass through in Devanagari text.
// ZWJ (U+200D) and ZWNJ (U+200C) are required for conjuncts.
const ALLOWED_SPECIAL = new Set([0x200c, 0x200d]);

// Bidi controls, zero-width characters, BOM, and C0/C1 controls to strip.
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
 * Remove forbidden control characters, bidi controls, BOM, and lone surrogates.
 * Keeps ZWJ and ZWNJ.
 */
export function sanitizeText(input: string): string {
  if (typeof input !== 'string') return '';
  let result = '';
  for (let i = 0; i < input.length; i++) {
    const code = input.charCodeAt(i);
    // Check for lone surrogates.
    if (code >= 0xd800 && code <= 0xdbff) {
      // High surrogate: must be followed by low surrogate.
      if (i + 1 < input.length) {
        const next = input.charCodeAt(i + 1);
        if (next >= 0xdc00 && next <= 0xdfff) {
          // Valid pair: keep both.
          result += input[i] + input[i + 1];
          i++; // skip next
          continue;
        }
      }
      // Lone high surrogate -> drop.
      continue;
    } else if (code >= 0xdc00 && code <= 0xdfff) {
      // Lone low surrogate -> drop.
      continue;
    }
    if (!isForbiddenChar(code)) {
      result += input[i];
    }
  }
  return result;
}

/**
 * Truncate a string to a maximum number of grapheme clusters.
 * Uses Intl.Segmenter when available, otherwise falls back to code-point slicing.
 */
export function truncateGrapheme(text: string, max: number): string {
  if (max <= 0) return '';
  if (text.length <= max) return text; // fast path
  // Try Intl.Segmenter
  if (typeof Intl !== 'undefined' && typeof (Intl as any).Segmenter === 'function') {
    try {
      const segmenter = new (Intl as any).Segmenter('en', { granularity: 'grapheme' });
      const iter = segmenter.segment(text);
      let result = '';
      let count = 0;
      for (const seg of iter) {
        if (count >= max) break;
        result += seg.segment;
        count++;
      }
      return result;
    } catch {
      // fall through to fallback
    }
  }
  // Fallback: slice by code points (Array.from handles surrogate pairs).
  const chars = Array.from(text);
  return chars.slice(0, max).join('');
}

/**
 * Detect strings that resemble API keys or secrets.
 */
export function isSecretLike(text: string): boolean {
  // Muse adaptation: pattern string mein kahin bhi ho, sirf shuruaat nahi
  return /(gsk_|ghp_|github_pat_|hf_|xox[baprs]-)[A-Za-z0-9_-]{8,}/.test(text)
    || /AIza[A-Za-z0-9_-]{10,}/.test(text)
    || /\bsk-[A-Za-z0-9]{10,}/.test(text)
    || /Bearer\s+\S{8,}/i.test(text)
    || /api[_-]?key\s*[:=]\s*\S+/i.test(text)
    || text.includes('-----BEGIN ') && text.includes('PRIVATE KEY-----');
}

/**
 * Return a safe display string: sanitized, secret-masked, truncated.
 * If the sanitized string is empty or secret-like, returns fallback.
 */
export function safeDisplayText(
  value: unknown,
  maxLength: number,
  fallback = '',
): string {
  if (typeof value !== 'string') return fallback;
  let cleaned = sanitizeText(value).trim();
  if (!cleaned) return fallback;
  if (isSecretLike(cleaned)) return fallback || '[redacted]';
  return truncateGrapheme(cleaned, maxLength);
}

/**
 * Convert a hex color to RGB.
 */
function hexToRgb(hex: string): [number, number, number] | null {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m) return null;
  const int = parseInt(m[1], 16);
  return [(int >> 16) & 255, (int >> 8) & 255, int & 255];
}

/**
 * Compute relative luminance per WCAG.
 */
function luminance(rgb: [number, number, number]): number {
  const [r, g, b] = rgb.map((v) => {
    const s = v / 255;
    return s <= 0.03928 ? s / 12.92 : Math.pow((s + 0.055) / 1.055, 2.4);
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/**
 * Contrast ratio between two hex colors (WCAG).
 */
export function contrastRatio(hex1: string, hex2: string): number {
  const rgb1 = hexToRgb(hex1);
  const rgb2 = hexToRgb(hex2);
  if (!rgb1 || !rgb2) return 0;
  const l1 = luminance(rgb1);
  const l2 = luminance(rgb2);
  const lighter = Math.max(l1, l2);
  const darker = Math.min(l1, l2);
  return (lighter + 0.05) / (darker + 0.05);
}

/**
 * Validate an accent color and ensure sufficient contrast against background.
 * Returns a safe hex color.
 */
export function getSafeAccent(value: unknown): string {
  if (typeof value !== 'string' || !/^#[0-9a-f]{6}$/i.test(value)) {
    return DEFAULT_ACCENT;
  }
  if (contrastRatio(value, BACKGROUND_COLOR) < MIN_CONTRAST) {
    return DEFAULT_ACCENT;
  }
  return value.toLowerCase();
}

/**
 * Clamp a number to [min, max].
 */
export function clamp(num: number, min: number, max: number): number {
  return Math.min(Math.max(num, min), max);
}

// Muse adaptation: BeforeAfter ke pure helper yahan, taaki node test
// react/remotion import kiye bina chale.
const SRC_OK =
  /^[A-Za-z0-9][A-Za-z0-9._-]*(\/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$/i;
export function srcOf(v: unknown, otherSrc: string | null): string | null {
  if (typeof v !== "string") return null;
  if (v.length > MAX_SRC_LENGTH) return null;
  if (!SRC_OK.test(v) || v.split("/").includes("..")) return null;
  if (otherSrc !== null && v === otherSrc) return null;
  return v;
}
export function labelOf(v: unknown, fallback: string): string {
  return safeDisplayText(v, 24, fallback);
}
```

## `remotion/src/captionUtils.ts`

```typescript
// captionUtils.ts
import {
  MAX_REEL_SECONDS,
  MAX_WORDS,
  MAX_WORD_LENGTH,
  safeDisplayText,
  isSecretLike,
} from './textUtils.ts';

export interface CaptionWord {
  word: string;
  start: number;
  end: number;
}

/**
 * Clean and validate caption words array.
 * - Rejects non-objects, missing fields, non-finite numbers.
 * - Requires start >= 0 and end > start.
 * - Caps start/end to sane limits.
 * - Sanitizes word text, masks secrets, truncates to MAX_WORD_LENGTH graphemes.
 * - Sorts by start, drops overlaps.
 * - Caps total word count to MAX_WORDS.
 */
export function cleanWords(v: unknown): CaptionWord[] {
  if (!Array.isArray(v)) return [];
  const MAX_END = MAX_REEL_SECONDS; // 60 seconds
  const raw: CaptionWord[] = [];
  for (const item of v) {
    if (!item || typeof item !== 'object') continue;
    const w = item as Record<string, unknown>;
    if (typeof w.word !== 'string') continue;
    if (typeof w.start !== 'number' || !Number.isFinite(w.start)) continue;
    if (typeof w.end !== 'number' || !Number.isFinite(w.end)) continue;
    const start = Math.max(0, w.start); // clamp negative to 0
    const end = Math.min(MAX_END, Math.max(start + 0.01, w.end)); // ensure end > start and cap
    if (end <= start) continue;
    if (isSecretLike(w.word)) continue; // secret shabd render nahi, drop
    const word = safeDisplayText(w.word, MAX_WORD_LENGTH);
    if (!word) continue;
    raw.push({ word, start, end });
  }
  raw.sort((a, b) => a.start - b.start);
  const out: CaptionWord[] = [];
  for (const w of raw) {
    if (!out.length || w.start >= out[out.length - 1].end) {
      out.push(w);
      if (out.length >= MAX_WORDS) break;
    }
  }
  return out;
}
```

## `remotion/src/Root.tsx`

```tsx
import React from "react";
import { Composition } from "remotion";
import { HookCard } from "./HookCard";
import { WordCaption } from "./WordCaption";
import { BeforeAfter } from "./BeforeAfter";
import { cleanWords } from "./captionUtils";
import { MAX_REEL_SECONDS } from "./textUtils";

// Saare template 1080x1920 (9:16 reel), 30fps. Props pipeline/remotion_render.py
// --props JSON se deta hai; default props sirf studio preview ke liye hain.
const FPS = 30;

export const Root: React.FC = () => (
  <>
    <Composition
      id="HookCard"
      component={HookCard}
      durationInFrames={90}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{
        title: "Hook yahan likho",
        subtitle: "",
        channel: "SnapBakchod",
        accent: "#f5c518",
      }}
    />
    <Composition
      id="WordCaption"
      component={WordCaption}
      durationInFrames={150}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{
        words: [
          { word: "ek", start: 0, end: 0.6 },
          { word: "shabd", start: 0.6, end: 1.2 },
          { word: "ek", start: 1.2, end: 1.8 },
          { word: "samay", start: 1.8, end: 2.6 },
        ],
        accent: "#f5c518",
      }}
      calculateMetadata={({ props }) => {
        const fps = FPS; // Muse adaptation: Remotion calculateMetadata mein composition param nahi hota
        const words = cleanWords(props?.words);
        const maxEnd = words.reduce((m, w) => Math.max(m, w.end), 0);
        const seconds = Math.min(MAX_REEL_SECONDS, Math.max(2, maxEnd + 0.5));
        return { durationInFrames: Math.ceil(seconds * fps) };
      }}
    />
    <Composition
      id="BeforeAfter"
      component={BeforeAfter}
      durationInFrames={180}
      fps={FPS}
      width={1080}
      height={1920}
      defaultProps={{ beforeLabel: "BEFORE", afterLabel: "AFTER", accent: "#f5c518" }}
    />
  </>
);
```

## `remotion/src/HookCard.tsx`

```tsx
import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { safeDisplayText, getSafeAccent, truncateGrapheme } from "./textUtils";

export type HookCardProps = {
  title: string;
  subtitle: string;
  channel: string;
  accent: string;
};

// Pure helper for font sizing based on title length and subtitle presence.
export function computeTitleSize(title: string, hasSubtitle: boolean): number {
  const len = Array.from(title).length;
  let size = len <= 24 ? 96 : len <= 42 ? 76 : 60; // asal size, Muse adaptation
  return size;
}

export function computeSubtitleSize(): number {
  return 52; // asal subtitle size
}

// Props contract guard (15 Dec draft): galat type/lambai par crash ya
// safe-zone overflow nahi — fallback + font shrink. Asal jaanch
// pipeline/remotion_render.py validate_props mein hai; ye dusri parat.
export const HookCard: React.FC<HookCardProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const title = safeDisplayText(p.title, 60, "Hook yahan likho");
  const subtitle = safeDisplayText(p.subtitle, 140, "");
  const channel = safeDisplayText(p.channel, 40, "SnapBakchod");
  const accent = getSafeAccent(p.accent);

  const titleSize = computeTitleSize(title, subtitle.length > 0);
  const subtitleSize = computeSubtitleSize();

  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 14, stiffness: 160 } });
  const fade = interpolate(frame, [0, 12], [0, 1], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#0b1020", justifyContent: "center", padding: "300px 80px 460px" }}>
      <div style={{ opacity: fade, transform: `scale(${0.92 + pop * 0.08})`, textAlign: "center" }}>
        <div style={{ color: accent, fontSize: 44, fontWeight: 700, letterSpacing: 4, marginBottom: 36 }}>
          {channel.toUpperCase()}
        </div>
        <div style={{ color: "#ffffff", fontSize: titleSize, fontWeight: 800, lineHeight: 1.15, wordBreak: "break-word" }}>
          {title}
        </div>
        {subtitle ? (
          <div style={{ color: "#c9d4ff", fontSize: subtitleSize, marginTop: 40, lineHeight: 1.3 }}>
            {subtitle}
          </div>
        ) : null}
        <div style={{ width: 180, height: 10, backgroundColor: accent, margin: "56px auto 0", borderRadius: 5 }} />
      </div>
    </AbsoluteFill>
  );
};
```

## `remotion/src/WordCaption.tsx`

```tsx
import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { cleanWords } from "./captionUtils";
import { getSafeAccent, truncateGrapheme } from "./textUtils";

export type CaptionWord = { word: string; start: number; end: number };
export type WordCaptionProps = { words: CaptionWord[]; accent: string };

// Re-export for convenience/testing
export { cleanWords } from "./captionUtils";

// Props contract guard (15 Dec draft): words array na ho / item galat
// ho toh crash nahi — sahi item filter, sort, overlap drop. Asal
// jaanch pipeline/remotion_render.py validate_props mein hai.
export const WordCaption: React.FC<WordCaptionProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const words = cleanWords(p.words);
  const accent = getSafeAccent(p.accent);

  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const active = words.find((w) => t >= w.start && t < w.end);
  const wordText = active ? truncateGrapheme(active.word, 30) : "";
  const wordSize = !active || Array.from(wordText).length <= 10 ? 104
    : Array.from(wordText).length <= 18 ? 80 : 60;

  return (
    <AbsoluteFill style={{ backgroundColor: "#0b1020", justifyContent: "flex-end", padding: "0 80px 520px" }}>
      <div style={{ textAlign: "center", minHeight: 220 }}>
        {active ? (
          <span
            style={{
              color: "#ffffff",
              backgroundColor: "rgba(0,0,0,0.55)",
              borderBottom: `10px solid ${accent}`,
              fontSize: wordSize,
              fontWeight: 800,
              padding: "8px 28px",
              borderRadius: 18,
              wordBreak: "break-word",
            }}
          >
            {wordText}
          </span>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
```

## `remotion/src/BeforeAfter.tsx`

```tsx
import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { getSafeAccent, srcOf, labelOf } from "./textUtils"; // Muse adaptation: pure helper textUtils mein

export type BeforeAfterProps = {
  beforeLabel: string;
  afterLabel: string;
  accent: string;
  beforeSrc?: string;
  afterSrc?: string;
};


// Props contract guard (15 Dec draft): src sirf public/ ke andar ka
// relative jpg/png/webp naam — URL/absolute/traversal band (render
// par network fetch nahi). Galat/khaali src par laal error frame,
// rang wala nakli card "safal MP4" kabhi nahi. Asal jaanch
// pipeline/remotion_render.py validate_props mein hai.
export const BeforeAfter: React.FC<BeforeAfterProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const beforeLabel = labelOf(p.beforeLabel, "BEFORE");
  const afterLabel = labelOf(p.afterLabel, "AFTER");
  const accent = getSafeAccent(p.accent);

  const beforeSrc = srcOf(p.beforeSrc, null);
  const afterSrc = srcOf(p.afterSrc, beforeSrc);

  const frame = useCurrentFrame();
  const wipe = interpolate(frame, [75, 105], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  if (!beforeSrc || !afterSrc) {
    return (
      <AbsoluteFill
        style={{
          backgroundColor: "#7f1d1d",
          justifyContent: "center",
          alignItems: "center",
          padding: "0 80px",
        }}
      >
        <div style={{ color: "#ffffff", fontSize: 56, fontWeight: 800, textAlign: "center" }}>
          BeforeAfter src galat/khaali hai — public/ ke andar ka relative
          jpg/png/webp naam do (dono src alag hone chahiye)
        </div>
      </AbsoluteFill>
    );
  }

  const label = (text: string) => (
    <div
      style={{
        position: "absolute",
        top: 320,
        left: 0,
        right: 0,
        textAlign: "center",
        color: "#ffffff",
        fontSize: 84,
        fontWeight: 800,
        letterSpacing: 6,
        textShadow: "0 4px 24px rgba(0,0,0,0.8)",
      }}
    >
      <span style={{ borderBottom: `10px solid ${accent}`, paddingBottom: 8 }}>{text}</span>
    </div>
  );

  const layer = (src: string, bg: string, text: string) => (
    <AbsoluteFill style={{ backgroundColor: bg }}>
      <Img src={staticFile(src)} style={{ width: "100%", height: "100%", objectFit: "cover" }} />
      {label(text)}
    </AbsoluteFill>
  );

  return (
    <AbsoluteFill style={{ backgroundColor: "#111111" }}>
      {layer(beforeSrc, "#2a2f45", beforeLabel)}
      <AbsoluteFill style={{ clipPath: `inset(0 ${100 - wipe}% 0 0)` }}>
        {layer(afterSrc, "#123524", afterLabel)}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
```

## Test (pure helper, node --experimental-strip-types)

```javascript
import assert from 'node:assert';
import {sanitizeText,truncateGrapheme,isSecretLike,safeDisplayText,getSafeAccent,srcOf,labelOf,MAX_REEL_SECONDS} from './textUtils.ts';
import {cleanWords} from './captionUtils.ts';
let n=0; const t=(name,fn)=>{fn();n++;};
t('bidi strip',()=>assert.strictEqual(sanitizeText('hello\u202Eworld'),'helloworld'));
t('zwsp strip, zwj/zwnj keep',()=>{assert.strictEqual(sanitizeText('a\u200Bb'),'ab');assert.strictEqual(sanitizeText('a\u200Db'),'a\u200Db');assert.strictEqual(sanitizeText('a\u200Cb'),'a\u200Cb');});
t('devanagari conjunct',()=>assert.strictEqual(sanitizeText('क्\u200Dष'),'क्\u200Dष'));
t('lone surrogate',()=>{assert.strictEqual(sanitizeText('\uD800'),'');assert.strictEqual(sanitizeText('\uD83D\uDE00'),'\uD83D\uDE00');});
t('grapheme emoji',()=>assert.strictEqual(truncateGrapheme('😀😀😀',2),'😀😀'));
t('grapheme combining',()=>assert.strictEqual(truncateGrapheme('a\u0301b',1),'a\u0301'));
t('secret start',()=>assert.strictEqual(isSecretLike('gsk_FAKE1234567890'),true));
t('secret middle',()=>assert.strictEqual(safeDisplayText('hello gsk_FAKE1234567890 world',60,'FB'),'FB'));
t('secret fallback precedence',()=>assert.strictEqual(safeDisplayText('gsk_FAKE1234567890',60,'Hook yahan likho'),'Hook yahan likho'));
t('normal hindi',()=>assert.strictEqual(safeDisplayText('मोहब्बत का क्या कसूर था',60,'FB'),'मोहब्बत का क्या कसूर था'));
t('accent bg fallback',()=>assert.strictEqual(getSafeAccent('#0b1020'),'#f5c518'));
t('accent ok',()=>assert.strictEqual(getSafeAccent('#f5c518'),'#f5c518'));
t('cleanWords overlap correct',()=>assert.deepStrictEqual(
  cleanWords([{word:'x',start:-5,end:1},{word:'y',start:0,end:2},{word:'z',start:1,end:3},{word:'a',start:2,end:4},{word:'b',start:3,end:5}]),
  [{word:'x',start:0,end:1},{word:'z',start:1,end:3},{word:'b',start:3,end:5}]));
t('cleanWords huge end cap',()=>assert.strictEqual(cleanWords([{word:'huge',start:0,end:1e9}])[0].end,MAX_REEL_SECONDS));
t('cleanWords secret drop',()=>assert.deepStrictEqual(cleanWords([{word:'gsk_FAKE1234567890',start:0,end:1},{word:'sahi',start:1,end:2}]),[{word:'sahi',start:1,end:2}]));
t('cleanWords count cap',()=>assert.ok(cleanWords(Array.from({length:5000},(_,i)=>({word:'w'+i,start:i*0.1,end:i*0.1+0.05}))).length<=600));
t('srcOf same reject',()=>assert.strictEqual(srcOf('a.jpg','a.jpg'),null));
t('srcOf ok',()=>assert.strictEqual(srcOf('a.jpg',null),'a.jpg'));
t('srcOf traversal',()=>assert.strictEqual(srcOf('../a.jpg',null),null));
t('labelOf secret fallback',()=>assert.strictEqual(labelOf('gsk_FAKE1234567890','BEFORE'),'BEFORE'));
console.log(n+'/'+n+' PASS');
```
