import React from "react";
import {AbsoluteFill, Img, interpolate, useCurrentFrame} from "remotion";

export type BeforeAfterProps = {
  beforeLabel: string;
  afterLabel: string;
  accent: string;
  beforeSrc?: string;
  afterSrc?: string;
};

// Editing channel before/after — pehle aadha BEFORE, phir wipe se AFTER.
// Photo props mein public/ ke andar rakhi file ka naam ya URL do;
// khaali ho toh rang wala card (preview), asal photo Rishabh ki haan se hi.
export const BeforeAfter: React.FC<BeforeAfterProps> = ({
  beforeLabel,
  afterLabel,
  accent,
  beforeSrc,
  afterSrc,
}) => {
  const frame = useCurrentFrame();
  const wipe = interpolate(frame, [75, 105], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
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
  const layer = (src: string | undefined, bg: string, text: string) => (
    <AbsoluteFill style={{backgroundColor: bg}}>
      {src ? (
        <Img src={src} style={{width: "100%", height: "100%", objectFit: "cover"}} />
      ) : null}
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
