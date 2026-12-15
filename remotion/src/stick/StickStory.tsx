import React from "react";
import { AbsoluteFill, Composition, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { mouthAt, type MouthCue } from "../lipsync";

// Stick-figure explainer videos (src/stick_video.py, "visuals": "stick").
// Black board, white chalk-like hand-drawn figures, ONE accent colour (yellow).
// Every narration beat is its own little drawing: 0-3 figures in a pose, a
// speech or thought bubble, a few drawn props and a short handwritten caption.
// Lines are drawn on, then "boil" a little (redrawn with new jitter 6 times a
// second) like hand animation. Hard cuts between beats. Plain SVG: cheap on CPU.

type P = [number, number];
type Word = { w: string; t: number };
type Char = { pose: string; variant?: string; x?: number; label?: string; face?: string };
type Bubble = { who: number; text: string; kind: string };
type Prop = { name: string; at?: string };
type Scene = { characters: Char[]; group?: number; bubble?: Bubble | null; props: Prop[]; caption?: string; accent?: string };
type Beat = { text: string; start: number; end: number; words: Word[]; scene: Scene };
export type StickProps = { title: string; seconds: number; wide?: boolean; captions?: boolean; beats: Beat[];
  mouth?: MouthCue[] };

const BG = "#0C0C0E";
const INK = "#F0F0EC";
const ACCENT = "#FFD23F";
const FONT = "StickHand";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;

type Layout = {
  w: number; h: number; unit: number; ground: number; captionY: number; captionSize: number; captionWidth: number;
  subY: number; subSize: number; perGroup: number; bubbleSize: number; xs: number[][];
};
const WIDE: Layout = {
  w: 1920, h: 1080, unit: 60, ground: 850, captionY: 150, captionSize: 88, captionWidth: 1600,
  subY: 985, subSize: 54, perGroup: 5, bubbleSize: 44, xs: [[0.5], [0.33, 0.67], [0.24, 0.5, 0.76]],
};
const TALL: Layout = {
  w: 1080, h: 1920, unit: 90, ground: 1390, captionY: 440, captionSize: 100, captionWidth: 960,
  subY: 1590, subSize: 76, perGroup: 3, bubbleSize: 54, xs: [[0.5], [0.28, 0.72], [0.17, 0.5, 0.83]],
};

// ------------------------------------------------------------------ hand-drawn lines

function rng(seed: number) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function rough(pts: P[], seed: number, amp: number, step = 0.42): P[] {
  const r = rng(seed);
  const out: P[] = [];
  for (let i = 0; i < pts.length - 1; i++) {
    const [x0, y0] = pts[i];
    const [x1, y1] = pts[i + 1];
    const L = Math.hypot(x1 - x0, y1 - y0) || 1e-6;
    const n = Math.max(1, Math.ceil(L / step));
    const nx = -(y1 - y0) / L;
    const ny = (x1 - x0) / L;
    for (let k = i === 0 ? 0 : 1; k <= n; k++) {
      const f = k / n;
      const edge = (i === 0 && k === 0) || (i === pts.length - 2 && k === n);
      const d = (r() - 0.5) * 2 * amp * (edge ? 0.3 : 1);
      out.push([x0 + (x1 - x0) * f + nx * d, y0 + (y1 - y0) * f + ny * d]);
    }
  }
  return out;
}

function pathOf(pts: P[]): string {
  if (pts.length < 2) return "";
  let d = `M${pts[0][0].toFixed(3)},${pts[0][1].toFixed(3)}`;
  for (let i = 1; i < pts.length - 1; i++) {
    const mx = (pts[i][0] + pts[i + 1][0]) / 2;
    const my = (pts[i][1] + pts[i + 1][1]) / 2;
    d += `Q${pts[i][0].toFixed(3)},${pts[i][1].toFixed(3)} ${mx.toFixed(3)},${my.toFixed(3)}`;
  }
  const last = pts[pts.length - 1];
  return d + `L${last[0].toFixed(3)},${last[1].toFixed(3)}`;
}

function lengthOf(pts: P[]): number {
  let s = 0;
  for (let i = 1; i < pts.length; i++) s += Math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]);
  return s;
}

function arc(cx: number, cy: number, rx: number, ry: number, from: number, to: number, n = 22): P[] {
  const out: P[] = [];
  for (let i = 0; i <= n; i++) {
    const a = ((from + ((to - from) * i) / n) * Math.PI) / 180;
    out.push([cx + rx * Math.cos(a), cy + ry * Math.sin(a)]);
  }
  return out;
}
const circle = (cx: number, cy: number, r: number, start = -100) => arc(cx, cy, r, r, start, start + 375, 26);

// A chalk stroke: a firm line and a thinner, offset second pass, drawn on by `p`.
const Stroke: React.FC<{ pts: P[]; seed: number; width: number; color: string; p: number; amp?: number }> = ({
  pts, seed, width, color, p, amp,
}) => {
  if (p <= 0 || pts.length < 2) return null;
  const a = amp ?? width * 0.24;
  const step = width * 2.5;
  const one = rough(pts, seed, a, step);
  const two = rough(pts, seed + 7919, a * 1.3, step);
  const L1 = lengthOf(one) + 0.01;
  const L2 = lengthOf(two) + 0.01;
  const common = { fill: "none", stroke: color, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  return (
    <g>
      <path d={pathOf(one)} {...common} strokeWidth={width} strokeDasharray={L1} strokeDashoffset={L1 * (1 - p)} />
      <path d={pathOf(two)} {...common} strokeWidth={width * 0.5} opacity={0.55}
        strokeDasharray={L2} strokeDashoffset={L2 * (1 - p)} />
    </g>
  );
};

type Drawing = { lines: P[][]; dots?: [number, number, number][]; texts?: { s: string; x: number; y: number; size: number }[] };

const Draw: React.FC<{ d: Drawing; seed: number; width: number; color: string; p: number; boil: number }> = ({
  d, seed, width, color, p, boil,
}) => {
  const n = d.lines.length;
  return (
    <g>
      {d.lines.map((pts, i) => {
        // Strokes follow one another, as a hand draws them.
        const own = Math.max(0, Math.min(1, p * (n * 0.45 + 1) - i * 0.45));
        return <Stroke key={i} pts={pts} seed={seed + i * 101 + boil * 13} width={width} color={color} p={own} />;
      })}
      {p > 0.6 && (d.dots || []).map(([x, y, r], i) => <circle key={`d${i}`} cx={x} cy={y} r={r} fill={color} />)}
      {p > 0.5 && (d.texts || []).map((t, i) => (
        <text key={`t${i}`} x={t.x} y={t.y} fontFamily={FONT} fontSize={t.size} fill={color} textAnchor="middle"
          dominantBaseline="central" opacity={Math.min(1, (p - 0.5) * 3)}>{t.s}</text>
      ))}
    </g>
  );
};

// ------------------------------------------------------------------ figures
// Unit space: head centre (0,0), head radius 1, feet at y = 5.9; +x is "forward".

type Pose = { head: P; neck: P; hip: P; armL: [P, P]; armR: [P, P]; legL: [P, P]; legR: [P, P]; mouth: string; rot?: number; lift?: number };

function pose(name: string, t: number): Pose {
  const base: Pose = {
    head: [0, 0], neck: [0, 1], hip: [0, 3.4],
    armL: [[-0.75, 2.45], [-1.0, 3.35]], armR: [[0.75, 2.45], [1.0, 3.35]],
    legL: [[-0.45, 4.65], [-0.72, 5.9]], legR: [[0.45, 4.65], [0.72, 5.9]], mouth: "smile",
  };
  switch (name) {
    case "wave": {
      const s = Math.sin(t * 9) * 0.28;
      return { ...base, armR: [[1.0, 1.25], [1.35 + s, 0.05]] };
    }
    case "walk": {
      const s = Math.sin(t * 6.5);
      return {
        ...base, lift: Math.abs(Math.cos(t * 6.5)) * 0.12,
        legL: [[0.35 * s, 4.65], [0.85 * s, 5.9]], legR: [[-0.35 * s, 4.65], [-0.85 * s, 5.9]],
        armL: [[-0.45 * s, 2.45], [-0.75 * s, 3.25]], armR: [[0.45 * s, 2.45], [0.75 * s, 3.25]],
      };
    }
    case "run": {
      const s = Math.sin(t * 12);
      return {
        ...base, rot: 12, lift: Math.abs(Math.cos(t * 12)) * 0.3, mouth: "open",
        legL: [[0.75 * s + 0.2, 4.45], [1.35 * s, 5.75]], legR: [[-0.75 * s + 0.2, 4.45], [-1.35 * s, 5.75]],
        armL: [[-0.7 * s, 2.3], [-0.7 * s + 0.55, 1.75]], armR: [[0.7 * s, 2.3], [0.7 * s + 0.55, 1.75]],
      };
    }
    case "think":
      return { ...base, mouth: "flat", head: [0.05, 0.02], armR: [[0.95, 2.4], [0.4, 1.1]], armL: [[0.15, 2.75], [0.85, 2.45]] };
    case "shrug":
      return { ...base, mouth: "flat", head: [0.12, 0.04], armL: [[-1.05, 2.0], [-1.6, 1.35]], armR: [[1.05, 2.0], [1.6, 1.35]] };
    case "point":
      return { ...base, mouth: "open", armR: [[0.95, 1.95], [2.05, 1.65]] };
    case "sad":
      return {
        ...base, mouth: "frown", head: [0.32, 0.42], neck: [0.2, 1.35],
        armL: [[-0.35, 2.6], [-0.42, 3.65]], armR: [[0.55, 2.6], [0.5, 3.65]],
      };
    case "happy": {
      const j = Math.abs(Math.sin(t * 6.5)) * 0.45;
      return { ...base, lift: j, mouth: "grin", armL: [[-0.95, 0.85], [-1.35, -0.35]], armR: [[0.95, 0.85], [1.35, -0.35]] };
    }
    case "sit":
      return {
        ...base, lift: -1.05, mouth: "smile",
        legL: [[1.15, 3.45], [1.2, 4.85]], legR: [[1.35, 3.5], [1.45, 4.85]],
        armL: [[0.35, 2.5], [0.95, 3.1]], armR: [[0.65, 2.5], [1.2, 3.05]],
      };
    case "fall":
      return { ...base, rot: 80, mouth: "open", armL: [[-1.0, 1.6], [-1.6, 0.9]], armR: [[1.0, 1.6], [1.5, 0.8]] };
    case "talk": {
      const s = Math.sin(t * 4) * 0.15;
      return { ...base, mouth: Math.sin(t * 18) > 0 ? "open" : "flat", armR: [[0.95, 2.3], [1.55, 1.85 + s]] };
    }
    default:
      return base;
  }
}

function figureDrawing(pz: Pose, variant: string): Drawing {
  const [hx, hy] = pz.head;
  const sh: P = [pz.neck[0] + (pz.hip[0] - pz.neck[0]) * 0.27, pz.neck[1] + (pz.hip[1] - pz.neck[1]) * 0.27];
  const lines: P[][] = [
    circle(hx, hy, 1),
    [pz.neck, [(pz.neck[0] + pz.hip[0]) / 2 + 0.03, (pz.neck[1] + pz.hip[1]) / 2], pz.hip],
    [sh, pz.armL[0], pz.armL[1]], [sh, pz.armR[0], pz.armR[1]],
    [pz.hip, pz.legL[0], pz.legL[1]], [pz.hip, pz.legR[0], pz.legR[1]],
  ];
  const m: Record<string, P[]> = {
    smile: arc(hx, hy + 0.12, 0.42, 0.33, 25, 155, 10),
    grin: arc(hx, hy + 0.05, 0.5, 0.45, 15, 165, 12),
    frown: arc(hx, hy + 0.72, 0.38, 0.25, 205, 335, 10),
    flat: [[hx - 0.28, hy + 0.45], [hx + 0.3, hy + 0.43]],
    open: circle(hx + 0.05, hy + 0.47, 0.16),
    // Lip-sync shapes (lipsync.ts): a small round O and a wide-open mouth.
    o_small: circle(hx + 0.03, hy + 0.47, 0.09),
    open_big: arc(hx, hy + 0.47, 0.3, 0.24, 0, 360, 14),
  };
  lines.push(m[pz.mouth] || m.smile);
  if (variant === "tuft") {
    lines.push([[hx - 0.25, hy - 0.95], [hx - 0.45, hy - 1.5]], [[hx, hy - 1], [hx + 0.02, hy - 1.6]],
      [[hx + 0.25, hy - 0.95], [hx + 0.5, hy - 1.45]]);
  } else if (variant === "long") {
    lines.push(arc(hx, hy, 1.15, 1.18, 190, 350, 14), [[hx - 1.1, hy - 0.2], [hx - 1.22, hy + 1.7]],
      [[hx + 1.1, hy - 0.2], [hx + 1.22, hy + 1.7]]);
  }
  return { lines, dots: [[hx - 0.36, hy - 0.18, 0.11], [hx + 0.36, hy - 0.18, 0.11]] };
}

// ------------------------------------------------------------------ props (unit box -1..1)

const heart = (s = 1): P[] => {
  const out: P[] = [];
  for (let i = 0; i <= 36; i++) {
    const a = (i / 36) * Math.PI * 2;
    out.push([((16 * Math.sin(a) ** 3) / 17) * s, (-(13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a)) / 17) * s]);
  }
  return out;
};
const box = (x0: number, y0: number, x1: number, y1: number): P[] => [[x0, y0], [x1, y0], [x1, y1], [x0, y1], [x0, y0 + 0.02]];

function propDrawing(name: string, t: number): Drawing {
  switch (name) {
    case "clock": {
      const a = t * 2.2;
      return { lines: [circle(0, 0, 0.95), [[0, 0], [Math.sin(a) * 0.62, -Math.cos(a) * 0.62]], [[0, 0], [0.4, 0.12]],
        [[-0.18, -1.18], [0.18, -1.18]], [[0, -0.97], [0, -1.18]]] };
    }
    case "heart": {
      const s = 1 + Math.max(0, Math.sin(t * 7)) * 0.08;
      return { lines: [heart(0.95 * s)] };
    }
    case "phone": {
      const j = Math.sin(t * 40) * (Math.sin(t * 3) > 0.3 ? 0.05 : 0);
      return { lines: [box(-0.55 + j, -1, 0.55 + j, 1), [[-0.2 + j, 0.8], [0.2 + j, 0.8]], box(-0.4 + j, -0.75, 0.4 + j, 0.6)] };
    }
    case "dots": {
      const on = Math.floor(t * 3) % 4;
      return { lines: [arc(0, 0, 1.05, 0.7, 0, 360, 30)],
        dots: [-0.45, 0, 0.45].map((x, i) => [x, 0, i < on ? 0.14 : 0.09] as [number, number, number]) };
    }
    case "lightbulb": {
      const r = 1.12 + Math.sin(t * 6) * 0.06;
      return { lines: [arc(0, -0.3, 0.68, 0.68, 140, 400, 24), [[-0.38, 0.25], [-0.3, 0.65]], [[0.38, 0.25], [0.3, 0.65]],
        [[-0.3, 0.65], [0.3, 0.65]], [[-0.25, 0.82], [0.25, 0.82]], [[-0.15, 0.98], [0.15, 0.98]],
        [[0, -1.05], [0, -r - 0.1]], [[0.72, -0.85], [0.88 * r * 0.95, -1.0 * r * 0.95]], [[-0.72, -0.85], [-0.88 * r * 0.95, -1.0 * r * 0.95]]] };
    }
    case "question":
      return { lines: [], texts: [{ s: "?", x: 0, y: 0.1, size: 2.4 }] };
    case "exclaim":
      return { lines: [], texts: [{ s: "!", x: 0, y: 0.1, size: 2.4 }] };
    case "check":
      return { lines: [[[-0.8, 0.05], [-0.25, 0.6], [0.9, -0.75]]] };
    case "cross":
      return { lines: [[[-0.7, -0.7], [0.7, 0.7]], [[0.7, -0.7], [-0.7, 0.7]]] };
    case "arrow": {
      const x = Math.min(1, t * 2) * 0.3;
      return { lines: [[[-1 + x, 0], [0.9 + x, 0]], [[0.45 + x, -0.4], [0.92 + x, 0], [0.45 + x, 0.4]]] };
    }
    case "brain": {
      const out: P[] = [];
      for (let i = 0; i <= 40; i++) {
        const a = (i / 40) * Math.PI * 2;
        const rr = 0.86 + 0.07 * Math.abs(Math.sin(a * 3.5));
        out.push([Math.cos(a) * rr * 1.1, Math.sin(a) * rr * 0.8]);
      }
      return { lines: [out, [[0, -0.7], [0.08, -0.25], [-0.06, 0.2], [0, 0.65]], arc(-0.45, -0.1, 0.25, 0.2, 200, 340, 8), arc(0.45, 0.15, 0.25, 0.2, 20, 160, 8)] };
    }
    case "chair":
      return { lines: [[[-0.55, -1], [-0.55, 1]], [[-0.55, 0.05], [0.6, 0.05], [0.6, 1]], [[-0.55, -1], [-0.2, -1]]] };
    case "door":
      return { lines: [box(-0.6, -1.05, 0.6, 1.05), [[-0.9, 1.05], [0.9, 1.05]]], dots: [[0.35, 0.05, 0.08]] };
    case "coffee": {
      const w = Math.sin(t * 4) * 0.08;
      return { lines: [[[-0.6, -0.2], [-0.5, 0.9], [0.45, 0.9], [0.55, -0.2], [-0.6, -0.2]], arc(0.62, 0.3, 0.3, 0.27, -80, 100, 10),
        [[-0.2, -0.4], [-0.1 + w, -0.65], [-0.2, -0.9]], [[0.15, -0.4], [0.25 - w, -0.65], [0.15, -0.95]]] };
    }
    case "calendar":
      return { lines: [box(-0.85, -0.75, 0.85, 0.9), [[-0.85, -0.35], [0.85, -0.35]], [[-0.4, -0.95], [-0.4, -0.6]], [[0.4, -0.95], [0.4, -0.6]]],
        dots: [-0.45, 0, 0.45].flatMap((x) => [0.05, 0.5].map((y) => [x, y, 0.08] as [number, number, number])) };
    case "money":
      return { lines: [box(-1, -0.55, 1, 0.55), circle(0, 0, 0.32)], texts: [{ s: "$", x: 0, y: 0.02, size: 0.55 }] };
    case "trophy":
      return { lines: [[[-0.55, -0.85], [-0.45, -0.1], [0, 0.25], [0.45, -0.1], [0.55, -0.85], [-0.55, -0.85]],
        arc(-0.62, -0.5, 0.28, 0.3, 90, 270, 8), arc(0.62, -0.5, 0.28, 0.3, -90, 90, 8), [[0, 0.25], [0, 0.65]], [[-0.4, 0.75], [0.4, 0.75]]] };
    case "warning":
      return { lines: [[[0, -0.95], [0.95, 0.75], [-0.95, 0.75], [0, -0.95]]], texts: [{ s: "!", x: 0, y: 0.18, size: 1.0 }] };
    case "magnifier":
      return { lines: [circle(-0.2, -0.2, 0.6), [[0.25, 0.25], [0.9, 0.9]]] };
    case "tombstone":
      return { lines: [[[-0.65, 1], [-0.65, -0.35], ...arc(0, -0.35, 0.65, 0.65, 180, 360, 14), [0.65, 1]], [[-0.95, 1], [0.95, 1]]],
        texts: [{ s: "RIP", x: 0, y: -0.05, size: 0.55 }] };
    case "chart_up":
      return { lines: [[[-0.9, -0.9], [-0.9, 0.85], [0.95, 0.85]], [[-0.7, 0.55], [-0.25, 0.15], [0.1, 0.3], [0.75, -0.55]], [[0.45, -0.55], [0.75, -0.55], [0.72, -0.25]]] };
    case "chart_down":
      return { lines: [[[-0.9, -0.9], [-0.9, 0.85], [0.95, 0.85]], [[-0.7, -0.55], [-0.25, -0.15], [0.1, -0.3], [0.75, 0.55]], [[0.45, 0.58], [0.75, 0.55], [0.72, 0.25]]] };
    default:
      return { lines: [], texts: [{ s: "?", x: 0, y: 0.1, size: 2.2 }] };
  }
}

// ------------------------------------------------------------------ scene pieces

function wrap(text: string, max: number): string[] {
  const out: string[] = [];
  let cur = "";
  for (const w of text.split(/\s+/).filter(Boolean)) {
    if (cur && (cur + " " + w).length > max) {
      out.push(cur);
      cur = w;
    } else cur = cur ? cur + " " + w : w;
  }
  if (cur) out.push(cur);
  return out.slice(0, 3);
}

type Placed = { x: number; y: number; flip: boolean; scale: number };

const BubbleView: React.FC<{ b: Bubble; at: Placed; L: Layout; lt: number; color: string; boil: number; seed: number }> = ({
  b, at, L, lt, color, boil, seed,
}) => {
  const p = interpolate(lt, [0.3, 0.75], [0, 1], clamp);
  if (p <= 0) return null;
  const size = L.bubbleSize;
  const lines = wrap(b.text, 16);
  const longest = Math.max(...lines.map((l) => l.length), 3);
  const rx = Math.max(size * 2.2, longest * size * 0.27 + size * 0.9);
  const ry = Math.max(size * 1.15, lines.length * size * 0.62 + size * 0.55);
  const U = L.unit * at.scale;
  const headTop = at.y - U;
  const side = at.x > L.w / 2 ? -1 : 1;
  let cx = at.x + side * (rx * 0.55);
  cx = Math.max(rx + 20, Math.min(L.w - rx - 20, cx));
  const cy = headTop - ry - U * 0.75;
  const pop = interpolate(lt, [0.3, 0.45, 0.55], [0.6, 1.08, 1], clamp);
  const shape: Drawing = { lines: [arc(cx, cy, rx, ry, -95, 272, 34)] };
  const tip: P = [at.x + side * U * 0.35, headTop - U * 0.15];
  if (b.kind === "thought") {
    shape.lines.push(circle(cx + (tip[0] - cx) * 0.55, cy + ry + (tip[1] - cy - ry) * 0.35, size * 0.22),
      circle(cx + (tip[0] - cx) * 0.8, cy + ry + (tip[1] - cy - ry) * 0.75, size * 0.13));
  } else {
    shape.lines.push([[cx + (tip[0] - cx) * 0.25 - side * size * 0.35, cy + ry * 0.92], tip, [cx + (tip[0] - cx) * 0.25 + side * size * 0.35, cy + ry * 0.9]]);
  }
  return (
    <g transform={`translate(${cx},${cy}) scale(${pop}) translate(${-cx},${-cy})`}>
      <Draw d={shape} seed={seed} width={size * 0.11} color={color} p={p} boil={boil} />
      {p > 0.7 && lines.map((l, i) => (
        <text key={i} x={cx} y={cy + (i - (lines.length - 1) / 2) * size * 1.05} fontFamily={FONT} fontSize={size}
          fill={INK} textAnchor="middle" dominantBaseline="central">{l}</text>
      ))}
    </g>
  );
};

const Caption: React.FC<{ text: string; L: Layout; lt: number; accent: boolean; boil: number; seed: number }> = ({ text, L, lt, accent, boil, seed }) => {
  const lines = wrap(text, L.w > L.h ? 30 : 16).slice(0, 2);
  const reveal = interpolate(lt, [0.1, 0.6], [0, 1], clamp);
  if (reveal <= 0) return null;
  const size = L.captionSize;
  const longest = Math.max(...lines.map((l) => l.length));
  const halfW = Math.min(L.captionWidth / 2, longest * size * 0.23);
  const under: P[] = [[L.w / 2 - halfW, L.captionY + (lines.length - 0.35) * size * 1.02], [L.w / 2 + halfW, L.captionY + (lines.length - 0.42) * size * 1.02]];
  const id = `cap${seed}`;
  return (
    <g>
      <defs><clipPath id={id}><rect x={0} y={0} width={L.w * reveal} height={L.h} /></clipPath></defs>
      <g clipPath={`url(#${id})`}>
        {lines.map((l, i) => (
          <text key={i} x={L.w / 2} y={L.captionY + i * size * 1.02} fontFamily={FONT} fontSize={size} fill={INK}
            textAnchor="middle" dominantBaseline="central">{l}</text>
        ))}
      </g>
      <Stroke pts={under} seed={seed + boil * 7} width={size * 0.08} color={accent ? ACCENT : "#777"} p={interpolate(lt, [0.5, 0.9], [0, 1], clamp)} />
    </g>
  );
};

const Subtitle: React.FC<{ beat: Beat | undefined; t: number; L: Layout }> = ({ beat, t, L }) => {
  if (!beat || !beat.words.length || t > beat.end + 0.2) return null;
  const words = beat.words;
  let current = 0;
  words.forEach((w, i) => { if (w.t <= t) current = i; });
  const groups = Math.max(1, Math.ceil(words.length / L.perGroup));
  const per = words.length / groups;
  const g = Math.min(groups - 1, Math.floor(current / per));
  const chunk = Math.round(g * per);
  const shown = words.slice(chunk, Math.round((g + 1) * per));
  return (
    <div style={{ position: "absolute", left: 40, right: 40, top: L.subY - L.subSize / 2, textAlign: "center",
      fontFamily: FONT, fontSize: L.subSize, lineHeight: 1.1, color: INK }}>
      {shown.map((w, i) => (
        <span key={i} style={{ display: "inline-block", margin: `0 ${L.subSize * 0.16}px`, color: chunk + i === current ? ACCENT : INK }}>{w.w}</span>
      ))}
    </div>
  );
};

function propSpot(at: string | undefined, i: number, count: number, placed: Placed[], L: Layout, hasBubble: boolean,
  crowd: boolean): [number, number, number] {
  const U = L.unit;
  const mid = L.ground - U * 3.6;
  const big = U * 1.25;
  if (!placed.length) {
    const x = L.w * (count === 1 ? 0.5 : 0.3 + (0.4 * i) / Math.max(1, count - 1));
    // Over a crowd the props float above the heads; alone they fill the board.
    return crowd ? [x, L.ground - U * 6.4, U * 1.15] : [x, mid - U * 0.5, U * 2.2];
  }
  const first = placed[0];
  switch (at) {
    case "hand":
      return [first.x + (first.flip ? -1 : 1) * U * 2.2, first.y + U * 1.3, U * 0.85];
    case "above":
      // A bubble already sits above the head: the prop goes to the other side of it.
      if (hasBubble) return [first.x + (first.x > L.w / 2 ? 1 : -1) * U * 2.3, first.y - U * 1.5, U * 0.9];
      return [first.x, first.y - U * 3.1, U * 1.1];
    case "left":
      return [L.w * 0.14, mid, big];
    case "right":
      return [L.w * 0.86, mid, big];
    case "center":
      if (placed.length >= 2 && L.w < L.h) return [L.w * 0.5, first.y - U * 1.7, U * 0.95];
      return [L.w * 0.5, placed.length >= 2 ? mid - U * 1.2 : mid, big];
    case "top":
      return [L.w * 0.5, L.ground - U * 8.6, big];
    default: {
      if (placed.length >= 3) {
        // Three figures fill the floor: props go over their heads, between the bubbles.
        return [L.w * (count === 1 ? 0.5 : 0.37 + (0.26 * i) / Math.max(1, count - 1)), first.y - U * 2.9, U * 0.95];
      }
      if (placed.length === 2) {
        // A Short has little room between two figures: props float above their heads.
        if (L.w < L.h) return [L.w * (count === 1 ? 0.5 : 0.38 + (0.24 * i) / Math.max(1, count - 1)), first.y - U * (hasBubble ? 0.2 : 1.4), U * 0.9];
        return [L.w * 0.5, mid - U * (hasBubble ? 0.2 : 1.6) + i * U * 2.4, U * 1.1];
      }
      const sides = first.x <= L.w * 0.5 ? [0.76, 0.24] : [0.24, 0.76];
      if (i >= 2) return hasBubble ? [L.w * 0.5, first.y - U * 3.6, U * 0.8] : [first.x, first.y - U * 3.2, U * 0.95];
      return [L.w * sides[i], mid - (L.w > L.h ? 0 : U * 1.8), big];
    }
  }
}

// ------------------------------------------------------------------ the video

const StickStory: React.FC<StickProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const t = frame / fps;
  const L = p.wide ? WIDE : TALL;
  const boil = Math.floor(frame / 5);
  const idx = p.beats.reduce((acc, b, i) => (b.start - 0.05 <= t ? i : acc), 0);
  const beat = p.beats[idx];
  const font = `@font-face{font-family:'${FONT}';src:url('${staticFile("PatrickHand-Regular.ttf")}');}`;
  if (!beat) return <AbsoluteFill style={{ backgroundColor: BG }}><style>{font}</style></AbsoluteFill>;
  const begin = idx === 0 ? 0 : beat.start - 0.05;
  const lt = t - begin;
  const sc = beat.scene;
  const prev = idx > 0 ? p.beats[idx - 1].scene : undefined;
  const accent = sc.accent || "";
  const U = L.unit;
  const width = 0.17;
  const seedBase = idx * 9973 + 17;

  // Figures: drawn on when the cast changes, cut straight to the new pose when it stays.
  const chars = (sc.characters || []).slice(0, 3);
  const sameCast = prev && (prev.characters || []).length === chars.length && !!chars.length && (prev.group || 0) === (sc.group || 0);
  const drawP = sameCast ? 1 : interpolate(lt, [0, 0.55], [0, 1], clamp);
  const xs = L.xs[Math.max(0, chars.length - 1)] || [0.5];
  const placed: Placed[] = chars.map((c, i) => {
    const fx = typeof c.x === "number" && c.x > 0.05 && c.x < 0.95 ? c.x : xs[i];
    let x = L.w * fx;
    const flip = c.face === "left" ? true : c.face === "right" ? false : chars.length > 1 && fx > 0.5;
    const dir = flip ? -1 : 1;
    if (c.pose === "walk") x += dir * interpolate(lt, [0, Math.max(1, beat.end - begin)], [-U * 1.6, U * 1.6], clamp);
    if (c.pose === "run") x += dir * interpolate(lt, [0, 0.7], [-L.w * 0.35, 0], { ...clamp, easing: (v) => 1 - (1 - v) ** 3 });
    // Three figures on a narrow Short are drawn smaller so they do not touch.
    const scale = L.w < L.h && chars.length >= 3 ? 0.72 : 1;
    return { x, y: L.ground - 5.9 * U * scale, flip, scale };
  });

  const items: React.ReactNode[] = [];
  chars.forEach((c, i) => {
    const pz = pose(c.pose, lt + i * 0.37);
    if (c.pose === "talk" && p.mouth && p.mouth.length) {
      // The talking figure mouths the narration's real sounds (lipsync.py).
      const shape = mouthAt(p.mouth, t);
      pz.mouth = !shape || shape === "A" ? "flat" : shape === "D" ? "open_big"
        : shape === "E" || shape === "F" || shape === "B" || shape === "G" ? "o_small" : "open";
    }
    const at = placed[i];
    const bob = Math.sin((t + i) * 2.4) * 0.035 - (pz.lift || 0);
    const u = U * at.scale;
    const color = accent === `char:${i}` ? ACCENT : INK;
    const d = figureDrawing(pz, c.variant || "plain");
    const rot = pz.rot || 0;
    const extras: React.ReactNode[] = [];
    if (c.pose === "run" || c.pose === "walk") {
      const n = c.pose === "run" ? 3 : 2;
      for (let k = 0; k < n; k++) {
        extras.push(<Stroke key={`m${k}`} pts={[[-1.9 - k * 0.15, 1.6 + k * 0.9], [-1.25 - k * 0.15, 1.6 + k * 0.9]]}
          seed={seedBase + 300 + k + boil} width={0.1} color="#9a9a9a" p={drawP} />);
      }
    }
    if (c.pose === "sit") extras.push(<Stroke key="seat" pts={[[-0.2, 3.5], [1.7, 3.5]]} seed={seedBase + 51} width={width} color={INK} p={drawP} />,
      <Stroke key="leg1" pts={[[-0.05, 3.5], [-0.05, 4.85]]} seed={seedBase + 52} width={width} color={INK} p={drawP} />,
      <Stroke key="leg2" pts={[[1.55, 3.5], [1.55, 4.85]]} seed={seedBase + 53} width={width} color={INK} p={drawP} />);
    items.push(
      <g key={`c${i}`} transform={`translate(${at.x},${at.y + bob * u + (c.pose === "sit" ? 1.05 * u : 0)}) scale(${u * (at.flip ? -1 : 1)},${u})${c.pose === "fall" ? " translate(-2.6,0)" : ""} rotate(${rot},0,5.9)`}>
        {extras}
        <Draw d={d} seed={seedBase + i * 503 + boil * 3} width={width} color={color} p={drawP} boil={0} />
      </g>,
    );
    if (c.label) {
      items.push(<text key={`l${i}`} x={at.x} y={L.ground + U * 0.95} fontFamily={FONT} fontSize={U * 0.78}
        fill={ACCENT} textAnchor="middle" opacity={drawP}>{c.label}</text>);
    }
  });

  // A crowd: a row of small figures (the cast stays readable in front).
  const group = Math.max(0, Math.min(7, sc.group || 0));
  if (group >= 2) {
    const gs = chars.length ? 0.5 : 0.62;
    const gw = U * gs * 2.3;
    const left = L.w / 2 - ((group - 1) * gw) / 2;
    // With a figure in front, the crowd stands in two clusters beside it, never behind it.
    const clear = U * 2.6;
    const half = Math.ceil(group / 2);
    for (let k = 0; k < group; k++) {
      const gx = chars.length
        ? (k < half ? placed[0].x - clear - (half - 1 - k) * gw : placed[0].x + clear + (k - half) * gw)
        : left + k * gw;
      const gy = L.ground - 5.9 * U * gs;
      const pz = pose(k % 3 === 1 ? "talk" : "stand", lt + k * 0.5);
      items.push(
        <g key={`g${k}`} transform={`translate(${gx},${gy + Math.sin(t * 2 + k) * 2}) scale(${U * gs},${U * gs})`} opacity={chars.length ? 0.55 : 1}>
          <Draw d={figureDrawing(pz, k % 3 === 2 ? "long" : k % 4 === 1 ? "tuft" : "plain")} seed={seedBase + 2000 + k * 77 + boil}
            width={width * 1.1} color={accent === `group:${k}` ? ACCENT : INK} p={interpolate(lt, [k * 0.06, 0.5 + k * 0.06], [0, 1], clamp)} boil={0} />
        </g>,
      );
    }
  }

  // Props.
  const props = (sc.props || []).slice(0, 3);
  props.forEach((pr, i) => {
    const [x, y, s] = propSpot(pr.at, i, props.length, placed, L, !!sc.bubble, group >= 2);
    const pp = interpolate(lt, [0.2 + i * 0.12, 0.75 + i * 0.12], [0, 1], clamp);
    const pop = interpolate(lt, [0.2 + i * 0.12, 0.38 + i * 0.12, 0.5 + i * 0.12], [0.4, 1.1, 1], clamp);
    const color = accent === `prop:${i}` || (accent === "prop" && i === 0) ? ACCENT : INK;
    const bob = Math.sin(t * 2.1 + i) * 0.04;
    items.push(
      <g key={`p${i}`} transform={`translate(${x},${y + bob * s}) scale(${s * pop})`}>
        <Draw d={propDrawing(pr.name, Math.max(0, lt - 0.2))} seed={seedBase + 4000 + i * 131 + boil * 5} width={(0.15 * U) / s}
          color={color} p={pp} boil={0} />
      </g>,
    );
  });

  if (sc.bubble && sc.bubble.text && placed.length) {
    const who = Math.max(0, Math.min(placed.length - 1, sc.bubble.who || 0));
    items.push(<BubbleView key="b" b={sc.bubble} at={placed[who]} L={L} lt={lt} color={accent === "bubble" ? ACCENT : INK}
      boil={boil} seed={seedBase + 6000} />);
  }
  if (sc.caption) {
    items.push(<Caption key="cap" text={sc.caption} L={L} lt={lt} accent={accent === "caption" || !accent} boil={boil} seed={seedBase + 7000} />);
  }

  return (
    <AbsoluteFill style={{ backgroundColor: BG }}>
      <style>{font}</style>
      <svg width={L.w} height={L.h} viewBox={`0 0 ${L.w} ${L.h}`} style={{ position: "absolute", inset: 0 }}>
        {items}
      </svg>
      {p.captions !== false && <Subtitle beat={beat} t={t} L={L} />}
    </AbsoluteFill>
  );
};

const empty: StickProps = { title: "", seconds: 5, beats: [] };
const duration = ({ props }: { props: StickProps }) => ({ durationInFrames: Math.max(30, Math.round(props.seconds * 30)) });

// StickStory: the vertical Short. StickStoryWide: the 16:9 long video.
export const StickRoot: React.FC = () => (
  <>
    <Composition id="StickStory" component={StickStory} defaultProps={empty} width={TALL.w} height={TALL.h} fps={30}
      durationInFrames={150} calculateMetadata={duration} />
    <Composition id="StickStoryWide" component={StickStory} defaultProps={{ ...empty, wide: true }} width={WIDE.w}
      height={WIDE.h} fps={30} durationInFrames={150} calculateMetadata={duration} />
  </>
);
