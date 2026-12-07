import React from "react";
import { Composition } from "remotion";
import { Why3D, type Why3DProps } from "./Why3D";

const empty: Why3DProps = {
  fps: 30, total: 4, audio: "", scenes: [
    { set: "studio", start: 0, end: 4, text: "", words: [[0.2, 0.8, "Why?"]], prop: { name: "pencil", label: "Pencils" },
      chars: [{ who: "kid", expr: "think", pose: "chin", talking: true }] },
  ],
};

const meta = ({ props }: { props: Why3DProps }) => ({ durationInFrames: Math.max(30, Math.round(props.total * props.fps)) });

// 720x1280 (Short) and 1280x720 (long video) keep a CPU-only render practical;
// --scale=1.5 gives 1080x1920 / 1920x1080 (thumbnails use that).
export const Why3DRoot: React.FC = () => (
  <>
    <Composition id="Why3D" component={Why3D} defaultProps={empty} width={720} height={1280} fps={30}
      durationInFrames={120} calculateMetadata={meta} />
    <Composition id="Why3DWide" component={Why3D} defaultProps={empty} width={1280} height={720} fps={30}
      durationInFrames={120} calculateMetadata={meta} />
  </>
);
