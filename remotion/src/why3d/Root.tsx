import React from "react";
import { Composition } from "remotion";
import { Why3D, type Why3DProps } from "./Why3D";

const empty: Why3DProps = {
  fps: 30, total: 4, audio: "", scenes: [
    { set: "classroom", start: 0, end: 4, text: "", words: [[0.2, 0.8, "Why?"]],
      chars: [{ who: "kid", x: 360, expr: "think", pose: "chin", talking: true }] },
  ],
};

// 720x1280 keeps a CPU-only render practical; --scale=1.5 gives 1080x1920.
export const Why3DRoot: React.FC = () => (
  <Composition id="Why3D" component={Why3D} defaultProps={empty} width={720} height={1280} fps={30}
    durationInFrames={120}
    calculateMetadata={({ props }) => ({ durationInFrames: Math.max(30, Math.round(props.total * props.fps)) })} />
);
