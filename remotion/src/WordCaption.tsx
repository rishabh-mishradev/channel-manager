import React from "react";
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from "remotion";

export type CaptionWord = {word: string; start: number; end: number};
export type WordCaptionProps = {words: CaptionWord[]; accent: string};

// Props contract guard (15 Dec draft): words array na ho / item galat
// ho toh crash nahi — sahi item filter, sort, overlap drop. Asal
// jaanch pipeline/remotion_render.py validate_props mein hai.
const cleanWords = (v: unknown): CaptionWord[] => {
  if (!Array.isArray(v)) return [];
  const ok = v.filter(
    (w): w is CaptionWord =>
      !!w && typeof w === "object" &&
      typeof (w as CaptionWord).word === "string" &&
      !!(w as CaptionWord).word.trim() &&
      Number.isFinite((w as CaptionWord).start) &&
      Number.isFinite((w as CaptionWord).end) &&
      (w as CaptionWord).end > (w as CaptionWord).start,
  );
  ok.sort((a, b) => a.start - b.start);
  const out: CaptionWord[] = [];
  for (const w of ok) {
    if (!out.length || w.start >= out[out.length - 1].end) out.push(w);
  }
  return out;
};

// Whisper shabd-timing (pipeline/whisper_captions.py) -> ek samay par
// ek shabd, badi line. Lyrics do baar / overlap kabhi nahi — wahi niyam
// jo ASS caption (clip_engine.word_captions_ass) mein hai.
export const WordCaption: React.FC<WordCaptionProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const words = cleanWords(p.words);
  const accent =
    typeof p.accent === "string" && /^#[0-9a-fA-F]{6}$/.test(p.accent)
      ? p.accent
      : "#f5c518";
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const active = words.find((w) => t >= w.start && t < w.end);
  const wordSize = !active || active.word.length <= 10 ? 104
    : active.word.length <= 18 ? 80 : 60;
  return (
    <AbsoluteFill style={{backgroundColor: "#0b1020", justifyContent: "flex-end", padding: "0 80px 520px"}}>
      <div style={{textAlign: "center", minHeight: 220}}>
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
            {active.word.slice(0, 30)}
          </span>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
