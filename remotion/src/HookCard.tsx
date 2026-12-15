import React from "react";
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from "remotion";
import {getSafeAccent, safeDisplayText} from "./textUtils";

export type HookCardProps = {
  title: string;
  subtitle: string;
  channel: string;
  accent: string;
};

// Props contract guard: galat type/lambai par crash ya safe-zone
// overflow nahi — fallback + font shrink. Batch24: bidi/zero-width/
// secret-jaisa text render nahi hota, grapheme cap surrogate/Devanagari
// nahi todta, adrishya accent default ho jata hai (textUtils). Asal
// jaanch pipeline/remotion_render.py validate_props mein hai.

// Pehle 3 second ka hook card — bada saaf text, safe zone ke andar
// (upar 280px / neeche 420px khaali, IG UI wahan aata hai).
export const HookCard: React.FC<HookCardProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const title = safeDisplayText(p.title, 60, "Hook yahan likho");
  const subtitle = safeDisplayText(p.subtitle, 140, "");
  const channel = safeDisplayText(p.channel, 40, "SnapBakchod");
  const accent = getSafeAccent(p.accent);
  const titleLen = Array.from(title).length;
  const titleSize = titleLen <= 24 ? 96 : titleLen <= 42 ? 76 : 60;
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const pop = spring({frame, fps, config: {damping: 14, stiffness: 160}});
  const fade = interpolate(frame, [0, 12], [0, 1], {extrapolateRight: "clamp"});
  return (
    <AbsoluteFill style={{backgroundColor: "#0b1020", justifyContent: "center", padding: "300px 80px 460px"}}>
      <div style={{opacity: fade, transform: `scale(${0.92 + pop * 0.08})`, textAlign: "center"}}>
        <div style={{color: accent, fontSize: 44, fontWeight: 700, letterSpacing: 4, marginBottom: 36}}>
          {channel.toUpperCase()}
        </div>
        <div style={{color: "#ffffff", fontSize: titleSize, fontWeight: 800, lineHeight: 1.15, wordBreak: "break-word"}}>{title}</div>
        {subtitle ? (
          <div style={{color: "#c9d4ff", fontSize: 52, marginTop: 40, lineHeight: 1.3}}>{subtitle}</div>
        ) : null}
        <div style={{width: 180, height: 10, backgroundColor: accent, margin: "56px auto 0", borderRadius: 5}} />
      </div>
    </AbsoluteFill>
  );
};
