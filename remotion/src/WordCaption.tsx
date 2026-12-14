import React from "react";
import {AbsoluteFill, useCurrentFrame, useVideoConfig} from "remotion";

export type CaptionWord = {word: string; start: number; end: number};
export type WordCaptionProps = {words: CaptionWord[]; accent: string};

// Whisper shabd-timing (pipeline/whisper_captions.py) -> ek samay par
// ek shabd, badi line. Lyrics do baar / overlap kabhi nahi — wahi niyam
// jo ASS caption (clip_engine.word_captions_ass) mein hai.
export const WordCaption: React.FC<WordCaptionProps> = ({words, accent}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const t = frame / fps;
  const active = words.find((w) => t >= w.start && t < w.end);
  return (
    <AbsoluteFill style={{backgroundColor: "#0b1020", justifyContent: "flex-end", padding: "0 80px 520px"}}>
      <div style={{textAlign: "center", minHeight: 220}}>
        {active ? (
          <span
            style={{
              color: "#ffffff",
              backgroundColor: "rgba(0,0,0,0.55)",
              borderBottom: `10px solid ${accent}`,
              fontSize: 104,
              fontWeight: 800,
              padding: "8px 28px",
              borderRadius: 18,
            }}
          >
            {active.word}
          </span>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
