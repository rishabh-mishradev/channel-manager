import React from "react";
import {AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame} from "remotion";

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
const SRC_OK =
  /^[A-Za-z0-9][A-Za-z0-9._-]*(\/[A-Za-z0-9][A-Za-z0-9._-]*)*\.(jpg|jpeg|png|webp)$/i;
const srcOf = (v: unknown): string | null =>
  typeof v === "string" && SRC_OK.test(v) && !v.split("/").includes("..")
    ? v
    : null;
const labelOf = (v: unknown, fallback: string): string =>
  (typeof v === "string" && v.trim() ? v : fallback).slice(0, 24);

// FrameWala channel before/after — pehle aadha BEFORE, phir wipe se AFTER.
export const BeforeAfter: React.FC<BeforeAfterProps> = (props) => {
  const p = (props ?? {}) as Record<string, unknown>;
  const beforeLabel = labelOf(p.beforeLabel, "BEFORE");
  const afterLabel = labelOf(p.afterLabel, "AFTER");
  const accent =
    typeof p.accent === "string" && /^#[0-9a-fA-F]{6}$/.test(p.accent)
      ? p.accent
      : "#f5c518";
  const beforeSrc = srcOf(p.beforeSrc);
  const afterSrc = srcOf(p.afterSrc);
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
          jpg/png/webp naam do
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
