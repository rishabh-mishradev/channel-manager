import React from "react";
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from "remotion";
import {cleanWords, getSafeAccent} from "./textUtils";

export type CaptionWord = {word: string; start: number; end: number};
export type WordCaptionProps = {words: CaptionWord[]; accent: string};

// Props contract guard: words array na ho / item galat ho toh crash
// nahi — cleanWords (textUtils) sahi item filter, negative-start clamp,
// 120s/10s/400-shabd cap, secret shabd drop, sort, overlap drop karta
// hai. Asal jaanch pipeline/remotion_render.py validate_props mein hai.

// Whisper shabd-timing (pipeline/whisper_captions.py) -> ek samay par
// ek shabd, badi line. Lyrics do baar / overlap kabhi nahi — wahi niyam
// jo ASS caption (clip_engine.word_captions_ass) mein hai.
export const WordCaption: React.FC<WordCaptionProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const words = cleanWords(p.words);
  const accent = getSafeAccent(p.accent);
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const active = words.find((w) => t >= w.start && t < w.end);
  const wordLen = active ? Array.from(active.word).length : 0;
  const wordSize = !active || wordLen <= 10 ? 104 : wordLen <= 18 ? 80 : 60;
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
            {active.word}
          </span>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
