import React from "react";
import { AbsoluteFill, Easing, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

// Animated explainer diagrams for the 3D channel (why3d_video.py): a shot that
// shows HOW something works instead of people talking about it. Six kinds,
// all drawn in SVG from the beat's own labels, on a blueprint background:
//   gears    interlocking gears turning
//   forces   an object with arrows pushing on it
//   steps    a process, box after box with arrows
//   compare  without vs with (cross and tick)
//   layers   a cross-section, layer by layer
//   flow     something travelling through a pipe from A to B

export type DiagramKind = "gears" | "forces" | "steps" | "compare" | "layers" | "flow";
export type DiagramSpec = { kind: DiagramKind; title?: string; labels: string[] };

const BG = "#0f2a44";
const GRID = "rgba(140,190,255,0.12)";
const LINE = "#8fd3ff";
const ACCENT = "#ffc400";
const TEXT = "#ffffff";
const GOOD = "#3ddc84";
const BAD = "#ff5a5f";
const FONT = "'Arial Black', 'DejaVu Sans', Arial, sans-serif";
const clamp = { extrapolateLeft: "clamp", extrapolateRight: "clamp" } as const;
const ease = { ...clamp, easing: Easing.out(Easing.cubic) };

function gearPath(r: number, teeth: number): string {
  const pts: string[] = [];
  const inner = r * 0.82;
  for (let i = 0; i < teeth * 4; i++) {
    const a = (i / (teeth * 4)) * Math.PI * 2;
    const rr = i % 4 === 0 || i % 4 === 1 ? r : inner;
    pts.push(`${(Math.cos(a) * rr).toFixed(1)},${(Math.sin(a) * rr).toFixed(1)}`);
  }
  return `M${pts.join("L")}Z`;
}

const Label: React.FC<{ x: number; y: number; text: string; size: number; show: number; color?: string }> = (
  { x, y, text, size, show, color = TEXT }) => (
  <text x={x} y={y + (1 - show) * size * 0.4} fontFamily={FONT} fontSize={size} fill={color} textAnchor="middle"
    opacity={show} style={{ paintOrder: "stroke" }} stroke={BG} strokeWidth={size * 0.18}>{text}</text>
);

const Arrow: React.FC<{ x1: number; y1: number; x2: number; y2: number; p: number; w: number; color?: string }> = (
  { x1, y1, x2, y2, p, w, color = ACCENT }) => {
  const x = x1 + (x2 - x1) * p;
  const y = y1 + (y2 - y1) * p;
  const a = Math.atan2(y2 - y1, x2 - x1);
  const h = w * 2.6;
  if (p <= 0.01) return null;
  return (
    <g>
      <line x1={x1} y1={y1} x2={x - Math.cos(a) * h * 0.6} y2={y - Math.sin(a) * h * 0.6} stroke={color}
        strokeWidth={w} strokeLinecap="round" />
      <polygon fill={color} points={`${x},${y} ${x - Math.cos(a - 0.45) * h},${y - Math.sin(a - 0.45) * h} ` +
        `${x - Math.cos(a + 0.45) * h},${y - Math.sin(a + 0.45) * h}`} />
    </g>
  );
};

export const Diagram: React.FC<{ spec: DiagramSpec; length: number }> = ({ spec, length }) => {
  const frame = useCurrentFrame();
  const { fps, width: W, height: H } = useVideoConfig();
  const t = frame / fps;
  const tall = H > W;
  const U = tall ? W / 9 : H / 10;
  const labels = (spec.labels || []).filter(Boolean).slice(0, 4);
  const span = Math.max(1.2, length * 0.7);
  const showAt = (i: number, n: number) => interpolate(t, [0.2 + (span * i) / Math.max(1, n), 0.6 + (span * i) / Math.max(1, n)], [0, 1], ease);
  const cx = W / 2;
  const cy = tall ? H * 0.47 : H * 0.55;
  const body: React.ReactNode[] = [];

  if (spec.kind === "gears") {
    const n = Math.max(2, Math.min(3, labels.length || 3));
    const r = [U * 1.7, U * 1.15, U * 1.4];
    // Centres one meshing distance apart (radii minus the tooth overlap).
    const pos: [number, number][] = tall
      ? [[cx - U * 0.9, cy - U * 2.3], [cx + U * 0.77, cy - U * 0.31], [cx - U * 0.71, cy + U * 1.45]]
      : [[cx - U * 2.6, cy], [cx - U * 0.16, cy - U * 0.89], [cx + U * 2.0, cy - U * 0.1]];
    for (let i = 0; i < n; i++) {
      const dir = i % 2 === 0 ? 1 : -1;
      const speed = (1.7 / r[i]) * U * 40;
      const show = showAt(i, n);
      body.push(
        <g key={`g${i}`} transform={`translate(${pos[i][0]},${pos[i][1]}) scale(${0.6 + 0.4 * show})`} opacity={show}>
          <path d={gearPath(r[i], 10 + i * 2)} transform={`rotate(${dir * t * speed})`} fill={i === 0 ? ACCENT : LINE}
            stroke={BG} strokeWidth={U * 0.06} />
          <circle r={r[i] * 0.22} fill={BG} />
        </g>,
      );
      // Tall: the label beside its gear, on the open side; wide: under it.
      const side = i === 1 ? 1 : -1;
      const lx = tall ? pos[i][0] + side * (r[i] + U * 1.25) : pos[i][0];
      const ly = tall ? pos[i][1] + U * 0.15 : pos[i][1] + r[i] + U * 0.75;
      if (labels[i]) body.push(<Label key={`gl${i}`} x={Math.max(U * 1.2, Math.min(W - U * 1.2, lx))} y={ly} text={labels[i]} size={U * 0.42} show={show} />);
    }
  } else if (spec.kind === "forces") {
    const bw = Math.max(U * 3.2, (labels[0] || "").length * U * 0.34 + U * 0.8);
    const bh = U * 2.2;
    const grow = interpolate(t, [0.1, 0.5], [0, 1], ease);
    body.push(<rect key="obj" x={cx - (bw / 2) * grow} y={cy - (bh / 2) * grow} width={bw * grow} height={bh * grow}
      rx={U * 0.35} fill="rgba(143,211,255,0.18)" stroke={LINE} strokeWidth={U * 0.08} />);
    if (labels[0]) body.push(<Label key="ol" x={cx} y={cy + U * 0.18} text={labels[0]} size={U * 0.5} show={grow} />);
    const dirs: [number, number][] = [[-1, 0], [1, 0], [0, -1], [0, 1]];
    const forces = labels.slice(1);
    const count = Math.max(2, forces.length || 2);
    for (let i = 0; i < Math.min(4, count); i++) {
      const [dx, dy] = dirs[i];
      const p = showAt(i + 1, count + 1);
      const pulse = 1 + Math.sin(t * 6 + i) * 0.04;
      const near = dx ? bw / 2 + U * 0.15 : bh / 2 + U * 0.15;
      // Arrows never leave the frame: the side ones end a margin from the edge.
      const room = dx ? Math.min(U * 2.4, W / 2 - near - U * 0.4) : U * 2.4;
      const far = (near + room) * pulse;
      body.push(<Arrow key={`f${i}`} x1={cx + dx * far} y1={cy + dy * far} x2={cx + dx * near} y2={cy + dy * near} p={p} w={U * 0.16} />);
      const label = forces[i] || "";
      const lx = Math.max(U * 1.5, Math.min(W - U * 1.5, cx + dx * (near + room / 2)));
      if (label) body.push(<Label key={`fl${i}`} x={lx} y={cy + dy * far + (dy ? dy * U * 0.6 : -U * 0.5)} text={label} size={U * 0.38} show={p} color={ACCENT} />);
    }
  } else if (spec.kind === "steps") {
    const items = labels.length ? labels : ["Start", "Then", "Result"];
    const n = items.length;
    const bw = tall ? U * 5.6 : U * 3.0;
    const bh = U * 1.25;
    const gap = tall ? U * 0.95 : U * 0.9;
    const totalLen = tall ? n * bh + (n - 1) * gap : n * bw + (n - 1) * gap;
    items.forEach((label, i) => {
      const p = showAt(i, n);
      const x = tall ? cx - bw / 2 : cx - totalLen / 2 + i * (bw + gap);
      const y = tall ? cy - totalLen / 2 + i * (bh + gap) : cy - bh / 2;
      body.push(
        <g key={`s${i}`} opacity={p} transform={`translate(${(1 - p) * -U * 0.6},0)`}>
          <rect x={x} y={y} width={bw} height={bh} rx={U * 0.25} fill={i === n - 1 ? ACCENT : "rgba(143,211,255,0.16)"}
            stroke={i === n - 1 ? ACCENT : LINE} strokeWidth={U * 0.06} />
          <text x={x + bw / 2} y={y + bh / 2 + U * 0.16} fontFamily={FONT} fontSize={U * 0.42} textAnchor="middle"
            fill={i === n - 1 ? BG : TEXT}>{`${i + 1}. ${label}`}</text>
        </g>,
      );
      if (i < n - 1) {
        const q = showAt(i + 0.6, n);
        body.push(tall
          ? <Arrow key={`sa${i}`} x1={cx} y1={y + bh + U * 0.1} x2={cx} y2={y + bh + gap - U * 0.1} p={q} w={U * 0.1} color={LINE} />
          : <Arrow key={`sa${i}`} x1={x + bw + U * 0.1} y1={cy} x2={x + bw + gap - U * 0.1} y2={cy} p={q} w={U * 0.1} color={LINE} />);
      }
    });
  } else if (spec.kind === "compare") {
    const pw = tall ? U * 6.4 : U * 3.8;
    const ph = tall ? U * 3.4 : U * 4.2;
    const panels: [string, boolean][] = [[labels[0] || "Without", false], [labels[1] || "With", true]];
    panels.forEach(([label, good], i) => {
      const p = showAt(i, 2);
      const x = tall ? cx - pw / 2 : cx + (i === 0 ? -pw - U * 0.4 : U * 0.4);
      const y = tall ? cy + (i === 0 ? -ph - U * 0.3 : U * 0.3) : cy - ph / 2;
      const mx = x + pw / 2;
      const my = y + ph * 0.42;
      const s = U * 0.9;
      const draw = interpolate(t, [0.4 + i * span / 2, 0.9 + i * span / 2], [0, 1], ease);
      body.push(
        <g key={`c${i}`} opacity={p}>
          <rect x={x} y={y} width={pw} height={ph} rx={U * 0.3} fill="rgba(143,211,255,0.1)" stroke={good ? GOOD : BAD} strokeWidth={U * 0.08} />
          {good
            ? <path d={`M${mx - s},${my} L${mx - s * 0.25},${my + s * 0.75} L${mx + s},${my - s * 0.7}`} fill="none" stroke={GOOD}
                strokeWidth={U * 0.22} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />
            : <path d={`M${mx - s * 0.75},${my - s * 0.75} L${mx + s * 0.75},${my + s * 0.75} M${mx + s * 0.75},${my - s * 0.75} L${mx - s * 0.75},${my + s * 0.75}`}
                fill="none" stroke={BAD} strokeWidth={U * 0.22} strokeLinecap="round" pathLength={1} strokeDasharray={1} strokeDashoffset={1 - draw} />}
          <text x={mx} y={y + ph - U * 0.45} fontFamily={FONT} fontSize={U * 0.5} textAnchor="middle" fill={TEXT}>{label}</text>
        </g>,
      );
    });
  } else if (spec.kind === "layers") {
    const items = labels.length ? labels : ["Top", "Middle", "Base"];
    const n = items.length;
    const lw = tall ? U * 6.6 : U * 8;
    const lh = U * 1.15;
    const colors = [ACCENT, "#ff9f43", LINE, "#6c8cff"];
    items.forEach((label, i) => {
      const p = showAt(i, n);
      const y = cy - (n * lh) / 2 + i * lh;
      const x = cx - lw / 2 + (1 - p) * W * 0.6;
      body.push(
        <g key={`l${i}`} opacity={p}>
          <rect x={x} y={y} width={lw} height={lh - U * 0.08} fill={colors[i % colors.length]} rx={U * 0.12} />
          <text x={x + lw / 2} y={y + lh / 2 + U * 0.14} fontFamily={FONT} fontSize={U * 0.42} textAnchor="middle" fill={BG}>{label}</text>
        </g>,
      );
    });
  } else {
    // flow
    const from = labels[0] || "In";
    const to = labels[1] || "Out";
    const mid = labels[2] || "";
    const x1 = tall ? cx : cx - U * 3.6;
    const y1 = tall ? cy - U * 3.2 : cy;
    const x2 = tall ? cx : cx + U * 3.6;
    const y2 = tall ? cy + U * 3.2 : cy;
    const grow = interpolate(t, [0.2, 0.9], [0, 1], ease);
    const d = tall
      ? `M${x1},${y1} C${cx + U * 2.6},${cy - U * 1.4} ${cx - U * 2.6},${cy + U * 1.4} ${x2},${y2}`
      : `M${x1},${y1} C${cx - U * 1.2},${cy - U * 2.4} ${cx + U * 1.2},${cy + U * 2.4} ${x2},${y2}`;
    body.push(<path key="pipe" d={d} fill="none" stroke="rgba(143,211,255,0.35)" strokeWidth={U * 0.7} strokeLinecap="round"
      pathLength={1} strokeDasharray={1} strokeDashoffset={1 - grow} />);
    for (let k = 0; k < 6; k++) {
      const q = ((t * 0.45 + k / 6) % 1);
      // A point on the curve without the DOM: same cubic as the path.
      const [ax, ay, bx, by, ccx, ccy] = tall
        ? [cx + U * 2.6, cy - U * 1.4, cx - U * 2.6, cy + U * 1.4, x2, y2]
        : [cx - U * 1.2, cy - U * 2.4, cx + U * 1.2, cy + U * 2.4, x2, y2];
      const u = 1 - q;
      const px = u ** 3 * x1 + 3 * u * u * q * ax + 3 * u * q * q * bx + q ** 3 * ccx;
      const py = u ** 3 * y1 + 3 * u * u * q * ay + 3 * u * q * q * by + q ** 3 * ccy;
      body.push(<circle key={`d${k}`} cx={px} cy={py} r={U * 0.18} fill={ACCENT} opacity={grow * (q < 0.95 ? 1 : (1 - q) * 20)} />);
    }
    body.push(<circle key="n1" cx={x1} cy={y1} r={U * 0.55} fill={LINE} opacity={grow} />);
    body.push(<circle key="n2" cx={x2} cy={y2} r={U * 0.55} fill={GOOD} opacity={grow} />);
    body.push(<Label key="l1" x={x1 + (tall ? U * 1.9 : 0)} y={y1 + (tall ? U * 0.15 : U * 1.25)} text={from} size={U * 0.45} show={grow} />);
    body.push(<Label key="l2" x={x2 - (tall ? U * 1.9 : 0)} y={y2 + (tall ? U * 0.15 : U * 1.25)} text={to} size={U * 0.45} show={grow} />);
    if (mid) body.push(<Label key="l3" x={cx} y={cy + (tall ? 0 : -U * 1.6)} text={mid} size={U * 0.4} show={showAt(1, 2)} color={ACCENT} />);
  }

  const titleShow = interpolate(t, [0, 0.35], [0, 1], ease);
  const step = U * 0.6;
  return (
    <AbsoluteFill style={{ background: BG }}>
      <svg width={W} height={H} viewBox={`0 0 ${W} ${H}`}>
        <defs>
          <pattern id="grid" width={step} height={step} patternUnits="userSpaceOnUse">
            <path d={`M${step},0 L0,0 0,${step}`} fill="none" stroke={GRID} strokeWidth={2} />
          </pattern>
        </defs>
        <rect width={W} height={H} fill="url(#grid)" />
        {spec.title ? (
          <text x={W / 2} y={tall ? H * 0.13 : H * 0.14} fontFamily={FONT} fontSize={U * 0.62} textAnchor="middle"
            fill={ACCENT} opacity={titleShow}>{spec.title.toUpperCase()}</text>
        ) : null}
        {body}
      </svg>
    </AbsoluteFill>
  );
};
