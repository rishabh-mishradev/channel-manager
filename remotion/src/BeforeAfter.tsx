import React from "react";
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from "remotion";
import {getSafeAccent, labelOf, srcOf} from "./textUtils";

export type BeforeAfterProps = {
  beforeLabel: string;
  afterLabel: string;
  accent: string;
  beforeSrc?: string;
  afterSrc?: string;
};

// Props contract guard: src sirf public/ ke andar ka relative
// jpg/png/webp naam (lambai cap ke saath) — URL/absolute/traversal band
// (render par network fetch nahi). Dono src ek hi file hon toh bhi
// reject (nakli before/after nahi). Galat/khaali src par laal error
// frame, rang wala nakli card "safal MP4" kabhi nahi. Helper textUtils
// mein hain; asal jaanch pipeline/remotion_render.py validate_props mein.

// FrameWala channel before/after — pehle aadha BEFORE, phir wipe se AFTER.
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
        <div style={{color: "#ffffff", fontSize: 56, fontWeight: 800, textAlign: "center"}}>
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
      <span style={{borderBottom: `10px solid ${accent}`, paddingBottom: 8}}>{text}</span>
    </div>
  );
  const layer = (src: string, bg: string, text: string) => (
    <AbsoluteFill style={{backgroundColor: bg}}>
      <Img src={staticFile(src)} style={{width: "100%", height: "100%", objectFit: "cover"}} />
      {label(text)}
    </AbsoluteFill>
  );
  return (
    <AbsoluteFill style={{backgroundColor: "#111111"}}>
      {layer(beforeSrc, "#2a2f45", beforeLabel)}
      <AbsoluteFill style={{clipPath: `inset(0 ${100 - wipe}% 0 0)`}}>
        {layer(afterSrc, "#123524", afterLabel)}
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
