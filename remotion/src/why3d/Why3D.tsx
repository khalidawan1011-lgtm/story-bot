import React from "react";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";
import {
  AbsoluteFill, Audio, Easing, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import { Character, type Expr, type Pose, type Who } from "./Character";
import { Boards, Classroom, DeskClose, Factory, FloorShot, Street } from "./Sets";

// A "why is it made like this" Short in 3D: one set per scene, our own
// cast talking in it, word-by-word captions. scripts/why3d_sample.py writes the
// timeline (voice, scenes, word timings) passed in as props.

export type CharSpec = { who: Who; x: number; expr: Expr; pose: Pose; talking: boolean };
export type SceneSpec = {
  set: "classroom" | "floor" | "factory" | "desk" | "boards" | "street";
  start: number; end: number; text: string; chars: CharSpec[]; words: [number, number, string][];
};
export type Why3DProps = { fps: number; total: number; audio: string; scenes: SceneSpec[]; note?: string };

type Vec = [number, number, number];
type Shot = { from: Vec; to: Vec; look: Vec; lookTo?: Vec; fov?: number };

// Camera per set; `i` varies the move so repeated sets do not look the same.
const shotFor = (set: SceneSpec["set"], i: number): Shot => {
  const alt = i % 2 === 0;
  switch (set) {
    case "classroom":
      return alt
        ? { from: [0.0, 1.32, 4.4], to: [0.15, 1.24, 3.85], look: [0, 1.05, 0] }
        : { from: [-0.8, 1.4, 4.2], to: [-0.35, 1.3, 3.9], look: [0.1, 1.0, 0] };
    case "floor":
      return { from: [-1.0, 0.95, 1.7], to: [-0.75, 0.7, 1.35], look: [0.1, 0.45, 0.2], lookTo: [0.1, 0.25, 0.3] };
    case "factory":
      return alt
        ? { from: [0.6, 1.5, 4.3], to: [0.2, 1.35, 3.7], look: [0, 1.05, 0] }
        : { from: [-0.4, 1.2, 3.6], to: [0.0, 1.25, 3.2], look: [0, 1.15, 0] };
    case "desk":
      return { from: [0.35, 1.15, 0.95], to: [0.12, 0.98, 0.6], look: [0.03, 0.77, 0.08], fov: 38 };
    case "boards":
      return { from: [-0.1, 2.0, 3.3], to: [0.05, 1.8, 2.9], look: [0.0, 1.05, -0.4] };
    case "street":
      return { from: [0, 1.3, 5.4], to: [0, 1.22, 4.7], look: [0, 1.15, 0] };
  }
};

const Camera: React.FC<{ shot: Shot; progress: number }> = ({ shot, progress }) => {
  const camera = useThree((s) => s.camera) as THREE.PerspectiveCamera;
  const t = Easing.inOut(Easing.sin)(progress);
  const lerp = (a: Vec, b: Vec): Vec => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
  camera.position.set(...lerp(shot.from, shot.to));
  camera.lookAt(...lerp(shot.look, shot.lookTo ?? shot.look));
  if (camera.fov !== (shot.fov ?? 40)) { camera.fov = shot.fov ?? 40; camera.updateProjectionMatrix(); }
  camera.updateMatrixWorld();
  return null;
};

/** x in the 720-wide layout of the script -> metres across the set. */
const worldX = (x: number) => ((x - 360) / 360) * 0.95;

const SceneView: React.FC<{ scene: SceneSpec; index: number; prev?: SceneSpec }> = ({ scene, index, prev }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  const length = scene.end - scene.start;
  const shot = shotFor(scene.set, index);
  const abs = scene.start + t;
  const speaking = scene.words.some(([a, b]) => abs >= a && abs <= b + 0.06);
  const before = new Set((prev?.chars ?? []).map((c) => c.who));
  const SetView = ({ classroom: Classroom, floor: FloorShot, factory: Factory, desk: DeskClose, boards: Boards, street: Street } as Record<string, React.FC<{ t: number }>>)[scene.set];
  // the floor shot keeps the kid far back; the board shot has the boss at the side
  const place = (c: CharSpec): { x: number; z: number; rotY: number } => {
    if (scene.set === "floor") return { x: 1.0, z: -2.3, rotY: -0.35 };
    if (scene.set === "boards") return { x: -0.1, z: -0.95, rotY: 0.15 };
    return { x: worldX(c.x), z: 0, rotY: 0 };
  };
  return (
    <AbsoluteFill>
      <ThreeCanvas width={width} height={height} shadows camera={{ fov: 40, near: 0.03, far: 120, position: [0, 1.3, 4.5] }}
        gl={{ antialias: true, preserveDrawingBuffer: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.05 }}>
        <Camera shot={shot} progress={Math.min(1, t / Math.max(0.5, length))} />
        {/* soft front fill so faces stay bright under any set light */}
        <directionalLight position={[0.5, 2.2, 6]} intensity={0.75} color="#fff3e6" />
        <SetView t={t} />
        {scene.chars.filter(() => scene.set !== "floor").map((c, k) => {
          const p = place(c);
          return (
            <Character key={c.who} who={c.who} x={p.x} z={p.z} rotY={p.rotY} expr={c.expr} pose={c.pose}
              talking={c.talking} speaking={c.talking && speaking} t={t} phase={k * 1.7 + index}
              walkIn={before.has(c.who) || scene.set === "floor" ? 0 : 0.55} />
          );
        })}
      </ThreeCanvas>
    </AbsoluteFill>
  );
};

const fontCss = (file: string, family: string) => `@font-face{font-family:'${family}';src:url('${staticFile(file)}');}`;

const Captions: React.FC<{ scenes: SceneSpec[] }> = ({ scenes }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const t = frame / fps;
  let word: [number, number, string] | undefined;
  for (const s of scenes) for (const w of s.words) if (t >= w[0] && t < w[1] + 0.12) word = w;
  if (!word) return null;
  const pop = spring({ frame: frame - Math.round(word[0] * fps), fps, config: { damping: 14, stiffness: 260 } });
  const text = word[2].replace(/[.,!?;:]+$/g, "");
  const size = Math.round(width * 0.115);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "flex-start", paddingTop: height * 0.66 }}>
      <style>{fontCss("Montserrat-ExtraBold.ttf", "CapFont")}</style>
      <div style={{
        fontFamily: "CapFont", fontSize: size, color: "#fff", WebkitTextStroke: `${size * 0.11}px #000`,
        paintOrder: "stroke fill", textShadow: `0 ${size * 0.06}px ${size * 0.12}px rgba(0,0,0,0.55)`,
        transform: `scale(${0.85 + 0.15 * pop})`, letterSpacing: "0.01em",
      }}>{text}</div>
    </AbsoluteFill>
  );
};

const Note: React.FC<{ text: string }> = ({ text }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const o = interpolate(frame, [0, 6, fps * 2.6, fps * 3], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  return (
    <AbsoluteFill style={{ alignItems: "center", paddingTop: height * 0.05, opacity: o }}>
      <style>{fontCss("Montserrat-ExtraBold.ttf", "CapFont")}</style>
      <div style={{ fontFamily: "CapFont", fontSize: width * 0.034, color: "#fff", background: "rgba(0,0,0,0.45)",
        padding: `${width * 0.01}px ${width * 0.025}px`, borderRadius: width * 0.02 }}>{text}</div>
    </AbsoluteFill>
  );
};

export const Why3D: React.FC<Why3DProps> = ({ scenes, audio, fps, total, note }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {scenes.map((s, i) => {
        const from = i === 0 ? 0 : Math.round(s.start * fps);
        const to = i === scenes.length - 1 ? durationInFrames : Math.round(scenes[i + 1].start * fps);
        return (
          <Sequence key={i} from={from} durationInFrames={Math.max(1, to - from)}>
            <SceneView scene={i === 0 ? { ...s, start: 0 } : s} index={i} prev={scenes[i - 1]} />
          </Sequence>
        );
      })}
      <Captions scenes={scenes} />
      <Note text={note ?? "dramatized story · real reason"} />
      {audio ? <Audio src={staticFile(audio)} /> : null}
    </AbsoluteFill>
  );
};
