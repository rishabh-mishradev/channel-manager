import React from "react";
import {Composition} from "remotion";
import {HookCard} from "./HookCard";
import {WordCaption} from "./WordCaption";
import {BeforeAfter} from "./BeforeAfter";

// Saare template 1080x1920 (9:16 reel), 30fps. Props pipeline/remotion_render.py
// --props JSON se deta hai; default props sirf studio preview ke liye hain.
export const Root: React.FC = () => (
  <>
    <Composition
      id="HookCard"
      component={HookCard}
      durationInFrames={90}
      fps={30}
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
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{
        words: [
          {word: "ek", start: 0, end: 0.6},
          {word: "shabd", start: 0.6, end: 1.2},
          {word: "ek", start: 1.2, end: 1.8},
          {word: "samay", start: 1.8, end: 2.6},
        ],
        accent: "#f5c518",
      }}
      calculateMetadata={({props}) => {
        // guard: words missing/galat ho toh crash nahi; duration
        // sabse bade end se (last word max maana nahi jata)
        const words = Array.isArray(props?.words) ? props.words : [];
        const maxEnd = words.reduce(
          (m, w) =>
            w && Number.isFinite(w.end) && w.end > m ? w.end : m,
          0,
        );
        const seconds = Math.max(2, maxEnd + 0.5);
        return {durationInFrames: Math.ceil(seconds * 30)};
      }}
    />
    <Composition
      id="BeforeAfter"
      component={BeforeAfter}
      durationInFrames={180}
      fps={30}
      width={1080}
      height={1920}
      defaultProps={{beforeLabel: "BEFORE", afterLabel: "AFTER", accent: "#f5c518"}}
    />
  </>
);
