import React from "react";
import { ThreeCanvas } from "@remotion/three";
import { useThree } from "@react-three/fiber";
import * as THREE from "three";
import {
  AbsoluteFill, Audio, Easing, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig,
} from "remotion";
import { Character, type Expr, type Pose, type Who } from "./Character";
import { Boards, Classroom, DeskClose, Factory, FloorShot, Street } from "./Sets";
import { Kitchen, Lab, PEDESTAL_TOP, Studio, TABLE_TOP, Tabletop, Workshop } from "./GenericSets";
import { LabelSign, ObjectProp } from "./Props";
import { mouthAt, type MouthCue } from "../lipsync";
import { Diagram, type DiagramSpec } from "./Diagram";

// A "why is it made like this" video in 3D: one set per beat, our own cast of
// three (kid, teacher, boss) talking in it, an optional hero object, and
// word-by-word captions. src/why3d_video.py plans the beats and writes these
// props; scripts/why3d_sample.py made the first sample (characters with x).

export type SetName =
  | "classroom" | "floor" | "factory" | "desk" | "boards" | "street"
  | "kitchen" | "workshop" | "lab" | "studio" | "table";
export type CharSpec = { who: Who; x?: number; expr: Expr; pose: Pose; talking: boolean };
export type PropSpec = { name: string; label?: string };
export type SceneSpec = {
  set: SetName; start: number; end: number; text: string; chars: CharSpec[]; words: [number, number, string][];
  prop?: PropSpec | null; shot?: "wide" | "close";
  // An animated explainer diagram instead of the 3D shot (Diagram.tsx).
  diagram?: DiagramSpec | null;
};
export type Why3DProps = {
  fps: number; total: number; audio: string; scenes: SceneSpec[]; note?: string; captions?: boolean;
  mouth?: MouthCue[];
};

type Vec = [number, number, number];
type Shot = { from: Vec; to: Vec; look: Vec; lookTo?: Vec; fov?: number };

// The first sample's hand-placed shots (characters given by x).
const sampleShot = (set: SetName, i: number): Shot => {
  const alt = i % 2 === 0;
  switch (set) {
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
    default:
      return alt
        ? { from: [0.0, 1.32, 4.4], to: [0.15, 1.24, 3.85], look: [0, 1.05, 0] }
        : { from: [-0.8, 1.4, 4.2], to: [-0.35, 1.3, 3.9], look: [0.1, 1.0, 0] };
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

/** x in the 720-wide layout of the sample script -> metres across the set. */
const worldX = (x: number) => ((x - 360) / 360) * 0.95;

type Placed = { who: Who; x: number; z: number; spec: CharSpec };
type Layout = {
  cast: Placed[]; prop?: { pos: Vec; scale: number; spin: boolean; label?: Vec; labelScale: number }; shot: Shot;
  pedestalX?: number;
};

const SAMPLE_SETS = new Set<SetName>(["floor", "desk", "boards"]);

/** Where the cast and the hero object stand, and the camera that frames them. */
const layoutFor = (scene: SceneSpec, index: number, wide: boolean): Layout => {
  const chars = scene.chars ?? [];
  if (SAMPLE_SETS.has(scene.set) || chars.some((c) => typeof c.x === "number")) {
    const cast = chars.map((c) => {
      if (scene.set === "floor") return { who: c.who, x: 1.0, z: -2.3, spec: c };
      if (scene.set === "boards") return { who: c.who, x: -0.1, z: -0.95, spec: c };
      return { who: c.who, x: worldX(c.x ?? 360), z: 0, spec: c };
    });
    return { cast: scene.set === "floor" ? [] : cast, shot: sampleShot(scene.set, index) };
  }
  const side = index % 2 === 0 ? 1 : -1;
  const prop = scene.prop && scene.prop.name ? scene.prop : null;
  if (scene.set === "table") {
    const top = TABLE_TOP;
    return {
      cast: [],
      prop: { pos: [0, top, 0.05], scale: 0.62, spin: false, label: [0, top + 0.5, -0.3], labelScale: 0.34 },
      shot: { from: [0.3 * side, top + 0.55, 1.75], to: [0.12 * side, top + 0.42, 1.42], look: [0, top + 0.2, 0], fov: 38 },
    };
  }
  if (scene.set === "studio") {
    // The pedestal is the star: big object, the cast beside it (never cut by the frame).
    const cast = chars.slice(0, 2);
    const two = cast.length === 2;
    const px = cast.length === 1 ? 0.36 * side : 0;
    const xs = two ? (wide ? [-1.05, 1.05] : [-0.8, 0.8]) : [-0.45 * side];
    const placed = cast.map((c, k) => ({ who: c.who, x: xs[k], z: two ? 0.35 : 0.2, spec: c }));
    const d = two ? (wide ? 4.3 : 5.9) : cast.length ? (wide ? 3.7 : 4.9) : 3.0;
    // frame the middle of the character and the pedestal
    const cx = cast.length === 1 ? (xs[0] + px) / 2 : 0;
    return {
      cast: placed,
      prop: { pos: [px, PEDESTAL_TOP, -0.2], scale: 1.6, spin: true, label: [px, PEDESTAL_TOP + 1.12, -0.25], labelScale: 0.8 },
      shot: { from: [cx + 0.25 * side, 1.5, d * 1.06], to: [cx + 0.05 * side, 1.4, d * 0.94], look: [cx, 1.2, 0] },
      pedestalX: px,
    };
  }
  // classroom, street, factory, kitchen, workshop, lab: the cast in a row,
  // spread so nobody overlaps; the middle one of three stands further back.
  let cast = chars.slice(0, 3);
  if (prop && cast.length > 1) cast = [cast.find((c) => c.talking) ?? cast[0]];
  const n = cast.length;
  const xs = n === 3 ? (wide ? [-1.0, 0, 1.0] : [-0.74, 0, 0.74]) : n === 2 ? (wide ? [-0.62, 0.62] : [-0.5, 0.5])
    : prop ? [wide ? -0.5 : -0.4] : [0];
  const placed = cast.map((c, k) => ({ who: c.who, x: xs[k], z: n === 3 && k === 1 ? -0.9 : 0, spec: c }));
  const close = scene.shot === "close" && n === 1 && !prop;
  if (close) {
    const x = placed[0].x;
    const headY = placed[0].who === "kid" ? 1.36 : 1.68;
    return { cast: placed, shot: { from: [x + 0.25 * side, headY + 0.05, 2.25], to: [x + 0.1 * side, headY, 1.85], look: [x, headY - 0.12, 0] } };
  }
  const d = n === 3 ? (wide ? 4.8 : 6.8) : n === 2 ? (wide ? 4.0 : 5.3) : prop ? (wide ? 3.6 : 4.6) : (wide ? 3.4 : 3.7);
  // a Short is narrow: the prop stands closer in, else a wide one (the "?") is cut at the edge
  const pX = n === 0 ? 0 : wide ? 0.55 : 0.4;
  const cx = prop && n === 1 ? 0.02 : 0;
  const drift = wide ? 0.3 : 0.18;
  if (prop && n === 0) {
    // nobody in the shot: the object stands big on the floor, the camera close on it (not floating mid-air)
    return {
      cast: placed,
      prop: { pos: [0, 0, 0.3], scale: 1.8, spin: true, label: [0, 1.35, 0.5], labelScale: 0.55 },
      shot: { from: [drift * side, 1.05, 3.2], to: [0.06 * side, 0.95, 2.8], look: [0, 0.7, 0] },
    };
  }
  return {
    cast: placed,
    prop: prop ? { pos: [pX, 0.95, 0.45], scale: 1.15, spin: true, label: [pX, 1.88, 0.4], labelScale: 0.62 } : undefined,
    shot: { from: [cx + drift * side, 1.38, d * 1.06], to: [cx + 0.06 * side, 1.3, d * 0.95], look: [cx, 1.05, 0] },
  };
};

const SETS: Record<SetName, React.FC<{ t: number }>> = {
  classroom: Classroom, floor: FloorShot, factory: Factory, desk: DeskClose, boards: Boards, street: Street,
  kitchen: Kitchen, workshop: Workshop, lab: Lab, studio: Studio, table: Tabletop,
};

const SceneView: React.FC<{ scene: SceneSpec; index: number; prev?: SceneSpec; mouth?: MouthCue[] }> = (
  { scene, index, prev, mouth }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const wide = width > height;
  const t = frame / fps;
  const length = scene.end - scene.start;
  const lay = layoutFor(scene, index, wide);
  const abs = scene.start + t;
  const speaking = scene.words.some(([a, b]) => abs >= a && abs <= b + 0.06);
  const lipsync = !!(mouth && mouth.length);
  if (scene.diagram && scene.diagram.kind) {
    return <Diagram spec={scene.diagram} length={length} />;
  }
  const shape = lipsync ? mouthAt(mouth, abs) : null;
  const sample = SAMPLE_SETS.has(scene.set) || (scene.chars ?? []).some((c) => typeof c.x === "number");
  // Someone already on screen stays; anyone new walks in, one after another.
  const sameSet = sample || (prev && prev.set === scene.set);
  const before = new Set(sameSet ? (prev?.chars ?? []).map((c) => c.who) : []);
  const SetView = SETS[scene.set] ?? Classroom;
  let entering = 0;
  const propSpec = scene.prop && scene.prop.name ? scene.prop : null;
  const propName = propSpec?.name ?? "question";
  const lift = lay.prop?.spin ? Math.sin(t * 1.6) * 0.03 : 0;
  return (
    <AbsoluteFill>
      <ThreeCanvas width={width} height={height} shadows camera={{ fov: 40, near: 0.03, far: 120, position: [0, 1.3, 4.5] }}
        gl={{ antialias: true, preserveDrawingBuffer: true, toneMapping: THREE.ACESFilmicToneMapping, toneMappingExposure: 1.05 }}>
        <Camera shot={lay.shot} progress={Math.min(1, t / Math.max(0.5, length))} />
        {/* soft front fill so faces stay bright under any set light */}
        <directionalLight position={[0.5, 2.2, 6]} intensity={0.75} color="#fff3e6" />
        <group position={[lay.pedestalX ?? 0, 0, 0]}><SetView t={t} /></group>
        {lay.prop ? (
          <group>
            <ObjectProp name={propName} t={t} position={[lay.prop.pos[0], lay.prop.pos[1] + lift, lay.prop.pos[2]]}
              rotation={[0, lay.prop.spin ? t * 0.6 : 0.3, 0]} scale={lay.prop.scale} />
            {propSpec?.label && lay.prop.label ? (
              <LabelSign text={propSpec.label} position={lay.prop.label} scale={lay.prop.labelScale} />
            ) : null}
          </group>
        ) : null}
        {lay.cast.map((c, k) => {
          const isNew = !before.has(c.who);
          const delay = isNew && !sample ? (entering++) * 0.45 : 0;
          return (
            <Character key={c.who} who={c.who} x={c.x} z={c.z} rotY={sample ? 0 : c.x > 0.3 ? -0.18 : c.x < -0.3 ? 0.18 : 0}
              expr={c.spec.expr} pose={c.spec.pose} talking={c.spec.talking} speaking={c.spec.talking && speaking}
              t={t} phase={k * 1.7 + index} walkIn={isNew ? (sample ? 0.55 : 0.9) : 0} delay={delay}
              enterDist={sample ? 1.4 : wide ? 3.4 : 2.3} lipsync={lipsync} mouthShape={shape} />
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
  const wide = width > height;
  // Low on the picture, under the faces: 66% down a Short, 80% down a long video.
  const size = Math.round(Math.min(width, height * 0.5625) * 0.115);
  return (
    <AbsoluteFill style={{ alignItems: "center", justifyContent: "flex-start", paddingTop: height * (wide ? 0.8 : 0.66) }}>
      <style>{fontCss("Montserrat-ExtraBold.ttf", "CapFont")}</style>
      <div style={{
        fontFamily: "CapFont", fontSize: size, color: "#fff", WebkitTextStroke: `${size * 0.11}px #000`,
        paintOrder: "stroke fill", textShadow: `0 ${size * 0.06}px ${size * 0.12}px rgba(0,0,0,0.55)`,
        transform: `scale(${0.85 + 0.15 * pop})`, letterSpacing: "0.01em", whiteSpace: "nowrap",
      }}>{text}</div>
    </AbsoluteFill>
  );
};

const Note: React.FC<{ text: string }> = ({ text }) => {
  const frame = useCurrentFrame();
  const { fps, width, height } = useVideoConfig();
  const o = interpolate(frame, [0, 6, fps * 2.6, fps * 3], [0, 1, 1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" });
  const unit = Math.min(width, height * 0.5625);
  return (
    <AbsoluteFill style={{ alignItems: "center", paddingTop: height * 0.05, opacity: o }}>
      <style>{fontCss("Montserrat-ExtraBold.ttf", "CapFont")}</style>
      <div style={{ fontFamily: "CapFont", fontSize: unit * 0.034, color: "#fff", background: "rgba(0,0,0,0.45)",
        padding: `${unit * 0.01}px ${unit * 0.025}px`, borderRadius: unit * 0.02 }}>{text}</div>
    </AbsoluteFill>
  );
};

export const Why3D: React.FC<Why3DProps> = ({ scenes, audio, fps, note, captions = true, mouth }) => {
  const { durationInFrames } = useVideoConfig();
  return (
    <AbsoluteFill style={{ background: "#000" }}>
      {scenes.map((s, i) => {
        const from = i === 0 ? 0 : Math.round(s.start * fps);
        const to = i === scenes.length - 1 ? durationInFrames : Math.round(scenes[i + 1].start * fps);
        return (
          <Sequence key={i} from={from} durationInFrames={Math.max(1, to - from)}>
            <SceneView scene={i === 0 ? { ...s, start: 0 } : s} index={i} prev={scenes[i - 1]} mouth={mouth} />
          </Sequence>
        );
      })}
      {captions ? <Captions scenes={scenes} /> : null}
      {note ? <Note text={note} /> : null}
      {audio ? <Audio src={staticFile(audio)} /> : null}
    </AbsoluteFill>
  );
};
