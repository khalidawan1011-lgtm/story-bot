import React, { useMemo } from "react";
import * as THREE from "three";
import { MOUTH_OPEN, ROUNDED } from "../lipsync";

// Our own cartoon cast, built from primitives: a big round head with a face
// painted on a canvas (so expressions and lip-sync are just redraws), a soft
// capsule body and thin jointed limbs. Everything is driven by `t` (seconds
// since the scene started) so a frame always renders the same.

export type Who = "kid" | "teacher" | "boss";
export type Expr = "happy" | "surprised" | "annoyed" | "think";
export type Pose = "stand" | "wave" | "arms_up" | "point" | "chin" | "hips";

const SKIN = "#ffdcbc";
const INK = "#2a2230";

type Look = {
  scale: number; body: string; legs: string; shoe: string; hat: "cap" | "bun" | "hardhat";
  hatColor: string; glasses?: boolean; dress?: boolean; beard?: string; vest?: boolean; eyeScale: number;
};

const LOOKS: Record<Who, Look> = {
  kid: { scale: 1.0, body: "#2fa35f", legs: "#33415c", shoe: "#f2f2f2", hat: "cap", hatColor: "#d93a3a", eyeScale: 1.08 },
  teacher: { scale: 1.2, body: "#7d4bb0", legs: "#3d2f4f", shoe: "#5a2f2f", hat: "bun", hatColor: "#7a4a26",
    glasses: true, dress: true, eyeScale: 0.92 },
  boss: { scale: 1.26, body: "#f07c1e", legs: "#36465e", shoe: "#4a3424", hat: "hardhat", hatColor: "#f7c928",
    beard: "#a87445", vest: true, eyeScale: 0.95 },
};

const std = (color: string, rough = 0.6) => new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0 });

// ------------------------------------------------------------ face

const FACE = 512;

function drawFace(g: CanvasRenderingContext2D, look: Look, expr: Expr, mouthOpen: number, blink: boolean, gaze: number,
  rounded = false) {
  g.clearRect(0, 0, FACE, FACE);
  const ex = [FACE * 0.33, FACE * 0.67];
  const ey = FACE * 0.43;
  const er = 44 * look.eyeScale * (expr === "surprised" ? 1.15 : 1);
  // cheeks
  for (const x of [FACE * 0.2, FACE * 0.8]) {
    const gr = g.createRadialGradient(x, FACE * 0.62, 4, x, FACE * 0.62, 46);
    gr.addColorStop(0, "rgba(255,140,140,0.55)"); gr.addColorStop(1, "rgba(255,140,140,0)");
    g.fillStyle = gr; g.beginPath(); g.arc(x, FACE * 0.62, 46, 0, Math.PI * 2); g.fill();
  }
  // eyes
  ex.forEach((x, i) => {
    const side = i === 0 ? -1 : 1;
    if (blink) {
      g.strokeStyle = INK; g.lineWidth = 10; g.lineCap = "round";
      g.beginPath(); g.arc(x, ey - 6, er * 0.8, Math.PI * 0.15, Math.PI * 0.85); g.stroke();
    } else {
      g.fillStyle = "#ffffff"; g.strokeStyle = INK; g.lineWidth = 7;
      g.beginPath(); g.ellipse(x, ey, er, er * 1.18, 0, 0, Math.PI * 2); g.fill(); g.stroke();
      const pr = er * 0.58;
      const px = x + gaze * er * 0.3, py = ey + (expr === "think" ? -er * 0.3 : er * 0.08);
      g.fillStyle = "#3b2a20"; g.beginPath(); g.arc(px, py, pr, 0, Math.PI * 2); g.fill();
      g.fillStyle = INK; g.beginPath(); g.arc(px, py, pr * 0.62, 0, Math.PI * 2); g.fill();
      g.fillStyle = "#fff"; g.beginPath(); g.arc(px - pr * 0.35, py - pr * 0.4, pr * 0.3, 0, Math.PI * 2); g.fill();
      g.beginPath(); g.arc(px + pr * 0.35, py + pr * 0.3, pr * 0.12, 0, Math.PI * 2); g.fill();
    }
    // brows
    const by = ey - er * 1.55 - (expr === "surprised" ? 14 : 0);
    const tilt = expr === "annoyed" ? 16 : expr === "think" ? (side < 0 ? -10 : 8) : expr === "happy" ? -4 : 0;
    g.strokeStyle = INK; g.lineWidth = look.beard ? 16 : 11; g.lineCap = "round";
    g.beginPath();
    g.moveTo(x - er * 0.9, by - tilt * side * 0.5 + (side < 0 ? -tilt : tilt) * 0);
    g.quadraticCurveTo(x, by - 12 - (expr === "annoyed" ? -6 : 0), x + er * 0.9, by + tilt * side);
    g.stroke();
    if (look.glasses) {
      g.strokeStyle = "#2b2b36"; g.lineWidth = 9;
      const gw = er * 1.45, gh = er * 1.25;
      g.beginPath(); g.roundRect(x - gw, ey - gh, gw * 2, gh * 2, 26); g.stroke();
    }
  });
  if (look.glasses) {
    g.strokeStyle = "#2b2b36"; g.lineWidth = 9;
    g.beginPath(); g.moveTo(ex[0] + er * 1.45, ey - 8); g.quadraticCurveTo(FACE / 2, ey - 22, ex[1] - er * 1.45, ey - 8); g.stroke();
  }
  // nose: a small soft bump
  g.fillStyle = "rgba(225,150,120,0.55)";
  g.beginPath(); g.ellipse(FACE / 2, FACE * 0.56, 16, 11, 0, 0, Math.PI * 2); g.fill();
  // mouth
  const mx = FACE / 2, my = FACE * 0.7;
  g.lineCap = "round"; g.lineJoin = "round";
  if (mouthOpen > 0.05) {
    // A rounded shape (O, OO) is narrow and tall; the rest are wide.
    const h = 18 + mouthOpen * 46, w = rounded ? 26 + mouthOpen * 10 : 48 + mouthOpen * 8;
    g.fillStyle = "#7a1f2b"; g.strokeStyle = INK; g.lineWidth = 7;
    g.beginPath(); g.ellipse(mx, my + 4, w, h, 0, 0, Math.PI * 2); g.fill(); g.stroke();
    g.fillStyle = "#e86a72";
    g.beginPath(); g.ellipse(mx, my + h * 0.55, w * 0.6, h * 0.35, 0, 0, Math.PI * 2); g.fill();
    g.fillStyle = "#fff"; g.fillRect(mx - w * 0.6, my + 4 - h * 0.92, w * 1.2, Math.max(4, h * 0.22));
  } else if (expr === "surprised") {
    g.fillStyle = "#7a1f2b"; g.strokeStyle = INK; g.lineWidth = 7;
    g.beginPath(); g.ellipse(mx, my + 6, 26, 32, 0, 0, Math.PI * 2); g.fill(); g.stroke();
  } else if (expr === "annoyed") {
    g.strokeStyle = INK; g.lineWidth = 10;
    g.beginPath(); g.moveTo(mx - 50, my + 10); g.quadraticCurveTo(mx, my - 4, mx + 50, my + 4); g.stroke();
  } else if (expr === "think") {
    g.strokeStyle = INK; g.lineWidth = 10;
    g.beginPath(); g.moveTo(mx - 30, my + 6); g.quadraticCurveTo(mx + 10, my + 16, mx + 44, my - 6); g.stroke();
  } else {
    g.fillStyle = "#7a1f2b"; g.strokeStyle = INK; g.lineWidth = 7;
    g.beginPath(); g.moveTo(mx - 62, my - 6); g.quadraticCurveTo(mx, my + 70, mx + 62, my - 6); g.closePath(); g.fill(); g.stroke();
    g.fillStyle = "#fff"; g.fillRect(mx - 50, my - 4, 100, 12);
    g.fillStyle = "#e86a72"; g.beginPath(); g.ellipse(mx, my + 34, 26, 12, 0, 0, Math.PI * 2); g.fill();
  }
}

// ------------------------------------------------------------ limbs

type ArmPose = { fwd: number; out: number; bendX: number; bendZ: number };

const pose = (p: Pose, side: 1 | -1, t: number): ArmPose => {
  const sway = Math.sin(t * 2.2 + side) * 0.04;
  const rest: ArmPose = { fwd: 0.08 + sway, out: 0.16, bendX: 0.18, bendZ: 0 };
  switch (p) {
    case "wave":
      return side === 1 ? { fwd: 0.1, out: 2.45, bendX: 0, bendZ: 0.45 + Math.sin(t * 10) * 0.45 } : rest;
    case "arms_up":
      return { fwd: 0.15, out: 2.55 + Math.sin(t * 7 + side) * 0.12, bendX: 0.1, bendZ: -0.25 };
    case "point":
      return side === 1 ? { fwd: 0.35, out: 1.45, bendX: 0.05, bendZ: 0 } : rest;
    case "chin":
      return side === 1 ? { fwd: 0.55, out: 0.05, bendX: 2.45, bendZ: 0.62 } : { fwd: 0.35, out: 0.25, bendX: 1.6, bendZ: -0.6 };
    case "hips":
      return { fwd: -0.25, out: 0.75, bendX: 0.4, bendZ: -1.9 };
    default:
      return rest;
  }
};

const Arm: React.FC<{ side: 1 | -1; a: ArmPose; mat: THREE.Material; skin: THREE.Material; sleeve: THREE.Material }> =
  ({ side, a, mat, skin, sleeve }) => (
    <group rotation={[-a.fwd, 0, side * a.out]}>
      <mesh position={[0, -0.02, 0]} material={sleeve} castShadow><sphereGeometry args={[0.07, 16, 12]} /></mesh>
      <mesh position={[0, -0.12, 0]} material={mat} castShadow><capsuleGeometry args={[0.03, 0.2, 6, 10]} /></mesh>
      <group position={[0, -0.24, 0]} rotation={[-a.bendX, 0, side * a.bendZ]}>
        <mesh position={[0, -0.11, 0]} material={mat} castShadow><capsuleGeometry args={[0.028, 0.19, 6, 10]} /></mesh>
        <mesh position={[0, -0.23, 0]} material={skin} castShadow><sphereGeometry args={[0.055, 16, 12]} /></mesh>
      </group>
    </group>
  );

// ------------------------------------------------------------ character

export const Character: React.FC<{
  who: Who; x: number; z?: number; rotY?: number; expr: Expr; pose: Pose; talking: boolean;
  speaking: boolean; t: number; phase: number; walkIn?: number; delay?: number; enterDist?: number;
  lipsync?: boolean; mouthShape?: string | null;
}> = ({ who, x, z = 0, rotY = 0, expr, pose: p, speaking, t, phase, walkIn = 0, delay = 0, enterDist = 1.4,
  lipsync = false, mouthShape = null }) => {
  const look = LOOKS[who];
  const mats = useMemo(() => ({
    skin: new THREE.MeshStandardMaterial({ color: SKIN, roughness: 0.5, emissive: "#3a2216", emissiveIntensity: 0.35 }), body: std(look.body, 0.65), legs: std(look.legs, 0.7), shoe: std(look.shoe, 0.5),
    hat: std(look.hatColor, 0.45), ink: std(INK, 0.6), beard: std(look.beard || "#000", 0.85),
    stripe: std("#e9edf2", 0.3), sleeve: std(look.body, 0.65),
  }), [look]);
  const face = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = c.height = FACE;
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    return { c, tex, mat: new THREE.MeshStandardMaterial({ map: tex, transparent: true, roughness: 0.5, depthWrite: false, emissive: "#3a2216", emissiveMap: tex, emissiveIntensity: 0.25 }) };
  }, []);

  // walk in from the nearer side during `walkIn` seconds, starting after
  // `delay` (several newcomers enter one after another, never on top of each other)
  const w = walkIn > 0 ? Math.min(1, Math.max(0, t - delay) / walkIn) : 1;
  const ease = w < 1 ? w * (2 - w) * 0.85 + w * 0.15 : 1;
  const startX = x + (x < -0.05 ? -enterDist : enterDist);
  const px = walkIn > 0 ? startX + (x - startX) * ease : x;
  const walking = walkIn > 0 && w < 1;
  const step = walking ? Math.sin((t - delay) * 13) : 0;

  const blink = ((t + phase) % 3.4) < 0.11;
  // Real mouth shapes from the narration when there are any (lipsync.py), else a flap.
  const mouth = !speaking ? 0 : lipsync ? (mouthShape ? MOUTH_OPEN[mouthShape] ?? 0.4 : 0)
    : 0.35 + 0.65 * Math.abs(Math.sin(t * 17 + phase));
  const g = face.c.getContext("2d")!;
  drawFace(g, look, expr, mouth, blink, expr === "think" ? 0.6 : Math.sin(t * 0.7 + phase) * 0.25,
    speaking && lipsync && !!mouthShape && ROUNDED.has(mouthShape));
  face.tex.needsUpdate = true;

  const breathe = 1 + Math.sin(t * 2.4 + phase) * 0.015;
  // a walk bob: up on every step, a little sway of the body
  const bob = walking ? Math.abs(Math.sin((t - delay) * 13)) * 0.05 : 0;
  const headTilt = expr === "think" ? 0.16 : speaking ? Math.sin(t * 5 + phase) * 0.05 : Math.sin(t * 1.3 + phase) * 0.03;
  const headNod = speaking ? Math.sin(t * 7.5 + phase) * 0.05 : 0;
  const R = 0.31;
  const headY = 1.36;
  const turn = walking ? (x < startX ? -0.7 : 0.7) : 0;

  return (
    <group position={[px, bob, z]} rotation={[0, rotY + turn, 0]} scale={look.scale}>
      {/* contact shadow helper: soft dark disc */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]}>
        <circleGeometry args={[0.28, 32]} />
        <meshBasicMaterial color="#000" transparent opacity={0.22} depthWrite={false} />
      </mesh>
      {/* legs */}
      {([-1, 1] as const).map((s) => (
        <group key={s} position={[s * 0.085, 0.44, 0]} rotation={[s * step * 0.5, 0, 0]}>
          <mesh position={[0, -0.2, 0]} material={mats.legs} castShadow><capsuleGeometry args={[0.036, 0.36, 6, 10]} /></mesh>
          <mesh position={[0, -0.415, 0.05]} scale={[1, 0.6, 1.5]} material={mats.shoe} castShadow>
            <sphereGeometry args={[0.07, 16, 12]} />
          </mesh>
        </group>
      ))}
      {/* body */}
      <group position={[0, 0.44, 0]} scale={[1, breathe, 1]}>
        {look.dress ? (
          <>
            <mesh position={[0, 0.17, 0]} material={mats.body} castShadow><cylinderGeometry args={[0.15, 0.3, 0.42, 32]} /></mesh>
            <mesh position={[0, 0.45, 0]} material={mats.body} castShadow><capsuleGeometry args={[0.16, 0.18, 8, 20]} /></mesh>
          </>
        ) : (
          <mesh position={[0, 0.32, 0]} material={mats.body} castShadow><capsuleGeometry args={[0.2, 0.26, 10, 24]} /></mesh>
        )}
        {look.vest ? (
          <>
            <mesh position={[0, 0.22, 0]} rotation={[Math.PI / 2, 0, 0]} material={mats.stripe}><torusGeometry args={[0.2, 0.018, 8, 40]} /></mesh>
            <mesh position={[0, 0.36, 0]} rotation={[Math.PI / 2, 0, 0]} material={mats.stripe}><torusGeometry args={[0.205, 0.018, 8, 40]} /></mesh>
          </>
        ) : null}
        {/* arms at the shoulders */}
        {([-1, 1] as const).map((s) => (
          <group key={s} position={[s * 0.2, 0.52, 0]}>
            <Arm side={s} a={pose(p, s === 1 ? 1 : -1, t + phase)} mat={mats.body} skin={mats.skin} sleeve={mats.sleeve} />
          </group>
        ))}
      </group>
      {/* head */}
      <group position={[0, headY, 0]} rotation={[headNod, 0, headTilt]}>
        <mesh material={mats.skin} castShadow><sphereGeometry args={[R, 48, 36]} /></mesh>
        <mesh material={face.mat} renderOrder={2}>
          <sphereGeometry args={[R * 1.004, 48, 36, Math.PI / 2 - 1.0, 2.0, Math.PI / 2 - 0.78, 1.6]} />
        </mesh>
        {/* ears */}
        {([-1, 1] as const).map((s) => (
          <mesh key={s} position={[s * R * 0.98, -0.01, 0]} scale={[0.5, 1, 0.8]} material={mats.skin}>
            <sphereGeometry args={[0.07, 16, 12]} />
          </mesh>
        ))}
        {look.beard ? (
          <mesh material={mats.beard} castShadow>
            <sphereGeometry args={[R * 1.04, 40, 24, Math.PI / 2 - 1.15, 2.3, 2.2, 0.7]} />
          </mesh>
        ) : null}
        {look.hat === "cap" ? (
          <group rotation={[-0.12, 0, 0]}>
            <mesh position={[0, 0.02, 0]} material={mats.hat} castShadow>
              <sphereGeometry args={[R * 1.06, 40, 20, 0, Math.PI * 2, 0, 1.12]} />
            </mesh>
            <mesh position={[0, R * 0.47, R * 0.3]} rotation={[0.1, 0, 0]} material={mats.hat} castShadow>
              <cylinderGeometry args={[R * 1.05, R * 1.05, 0.025, 40, 1, false, -Math.PI / 2, Math.PI]} />
            </mesh>
            <mesh position={[0, R * 1.07, 0]} material={mats.hat}><sphereGeometry args={[0.03, 12, 8]} /></mesh>
          </group>
        ) : null}
        {look.hat === "hardhat" ? (
          <group position={[0, R * 0.56, 0]}>
            <mesh material={mats.hat} castShadow scale={[1, 0.95, 1.05]}>
              <sphereGeometry args={[R * 0.9, 40, 20, 0, Math.PI * 2, 0, Math.PI * 0.5]} />
            </mesh>
            <mesh position={[0, 0.0, 0.02]} material={mats.hat} castShadow>
              <cylinderGeometry args={[R * 1.22, R * 1.26, 0.03, 48]} />
            </mesh>
            <mesh position={[0, R * 0.82, 0]} material={mats.hat} scale={[0.22, 0.22, 1.0]}>
              <sphereGeometry args={[R * 1.0, 24, 12, 0, Math.PI * 2, 0, Math.PI * 0.5]} />
            </mesh>
          </group>
        ) : null}
        {look.hat === "bun" ? (
          <group>
            <mesh material={mats.hat} castShadow>
              <sphereGeometry args={[R * 1.04, 40, 24, 0, Math.PI * 2, 0, 1.0]} />
            </mesh>
            <mesh material={mats.hat} castShadow>
              <sphereGeometry args={[R * 1.035, 40, 24, Math.PI / 2 + 1.05, Math.PI * 2 - 2.1, 0, 2.0]} />
            </mesh>
            <mesh position={[0, R * 0.95, -R * 0.45]} material={mats.hat} castShadow><sphereGeometry args={[R * 0.42, 24, 18]} /></mesh>
          </group>
        ) : null}
      </group>
    </group>
  );
};
