import React from "react";
import {AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig} from "remotion";

export type HookCardProps = {
  title: string;
  subtitle: string;
  channel: string;
  accent: string;
};

// Pehle 3 second ka hook card — bada saaf text, safe zone ke andar
// (upar 280px / neeche 420px khaali, IG UI wahan aata hai).
export const HookCard: React.FC<HookCardProps> = ({title, subtitle, channel, accent}) => {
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
        <div style={{color: "#ffffff", fontSize: 96, fontWeight: 800, lineHeight: 1.15}}>{title}</div>
        {subtitle ? (
          <div style={{color: "#c9d4ff", fontSize: 52, marginTop: 40, lineHeight: 1.3}}>{subtitle}</div>
        ) : null}
        <div style={{width: 180, height: 10, backgroundColor: accent, margin: "56px auto 0", borderRadius: 5}} />
      </div>
    </AbsoluteFill>
  );
};
