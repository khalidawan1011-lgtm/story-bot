import * as THREE from "three";

// Procedural canvas textures for the Why3D sets: no image files, so every
// frame is the same on any machine. Each is made once and shared.

const cache = new Map<string, THREE.Texture>();

const rng = (seed: number) => {
  let a = (seed >>> 0) || 1;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const make = (key: string, w: number, h: number, draw: (g: CanvasRenderingContext2D, r: () => number) => void,
  repeat: [number, number] = [1, 1]) => {
  const hit = cache.get(key);
  if (hit) return hit;
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  const g = c.getContext("2d")!;
  draw(g, rng(key.length * 7919 + w));
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(...repeat);
  tex.anisotropy = 8;
  cache.set(key, tex);
  return tex;
};

const hsl = (h: number, s: number, l: number) => `hsl(${h},${s}%,${l}%)`;

/** Wooden planks running along u. */
export const woodPlanks = (key: string, hue = 28, light = 42, repeat: [number, number] = [2, 2], planks = 8) =>
  make(`planks:${key}`, 1024, 1024, (g, r) => {
    const ph = 1024 / planks;
    for (let i = 0; i < planks; i++) {
      const l = light + (r() - 0.5) * 10;
      g.fillStyle = hsl(hue + (r() - 0.5) * 6, 55, l);
      g.fillRect(0, i * ph, 1024, ph);
      // grain
      for (let k = 0; k < 26; k++) {
        g.strokeStyle = hsl(hue, 50, l - 6 - r() * 8);
        g.globalAlpha = 0.25 + r() * 0.3;
        g.lineWidth = 1 + r() * 2;
        const y = i * ph + r() * ph;
        g.beginPath();
        g.moveTo(0, y);
        for (let x = 0; x <= 1024; x += 64) g.lineTo(x, y + Math.sin(x / 90 + k) * 3 * r());
        g.stroke();
      }
      g.globalAlpha = 1;
      // seams: one along the plank, a few butt joints
      g.fillStyle = hsl(hue, 45, light - 22);
      g.fillRect(0, i * ph, 1024, 3);
      const joint = r() * 1024;
      g.fillRect(joint, i * ph, 3, ph);
    }
  }, repeat);

/** Plain painted wall with a faint mottle. */
export const wall = (key: string, color: string, repeat: [number, number] = [1, 1]) =>
  make(`wall:${key}`, 512, 512, (g, r) => {
    g.fillStyle = color;
    g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 900; i++) {
      g.fillStyle = r() > 0.5 ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.04)";
      const s = 4 + r() * 30;
      g.beginPath(); g.arc(r() * 512, r() * 512, s, 0, Math.PI * 2); g.fill();
    }
  }, repeat);

/** A clean green chalkboard with soft eraser smudges (no writing). */
export const chalkboard = () =>
  make("chalkboard", 1024, 512, (g, r) => {
    const grad = g.createLinearGradient(0, 0, 0, 512);
    grad.addColorStop(0, "#2f5a43"); grad.addColorStop(1, "#24493a");
    g.fillStyle = grad; g.fillRect(0, 0, 1024, 512);
    for (let i = 0; i < 40; i++) {
      g.fillStyle = `rgba(255,255,255,${0.02 + r() * 0.035})`;
      g.beginPath();
      g.ellipse(r() * 1024, r() * 512, 60 + r() * 140, 14 + r() * 30, r() * 0.6, 0, Math.PI * 2);
      g.fill();
    }
  });

/** Sunset sky, top to horizon. */
export const sunsetSky = () =>
  make("sunset", 64, 1024, (g) => {
    const grad = g.createLinearGradient(0, 0, 0, 1024);
    grad.addColorStop(0, "#5b6fb5");
    grad.addColorStop(0.35, "#c78bb8");
    grad.addColorStop(0.62, "#ffb27a");
    grad.addColorStop(0.8, "#ffd59a");
    grad.addColorStop(1, "#ffe9c2");
    g.fillStyle = grad; g.fillRect(0, 0, 64, 1024);
  });

/** Wood board with a honeycomb of hexagon grooves, as if cut for pencils. */
export const hexBoard = () =>
  make("hexboard", 1024, 1024, (g, r) => {
    g.fillStyle = "#c99a62"; g.fillRect(0, 0, 1024, 1024);
    for (let k = 0; k < 120; k++) {
      g.strokeStyle = `rgba(120,80,40,${0.15 + r() * 0.2})`;
      g.lineWidth = 1 + r() * 2;
      const y = r() * 1024;
      g.beginPath(); g.moveTo(0, y); g.bezierCurveTo(300, y + 10, 700, y - 10, 1024, y + 4); g.stroke();
    }
    const R = 62, dx = R * Math.sqrt(3), dy = R * 1.5;
    for (let row = -1; row < 1024 / dy + 1; row++) {
      for (let col = -1; col < 1024 / dx + 1; col++) {
        const cx = col * dx + (row % 2 ? dx / 2 : 0), cy = row * dy;
        g.beginPath();
        for (let i = 0; i < 6; i++) {
          const a = Math.PI / 6 + i * Math.PI / 3;
          const x = cx + Math.cos(a) * (R - 6), y = cy + Math.sin(a) * (R - 6);
          if (i) g.lineTo(x, y); else g.moveTo(x, y);
        }
        g.closePath();
        const gr = g.createRadialGradient(cx - 10, cy - 10, 4, cx, cy, R);
        gr.addColorStop(0, "#8a5a2c"); gr.addColorStop(1, "#5b3a1b");
        g.fillStyle = gr; g.fill();
        g.strokeStyle = "#e8c48f"; g.lineWidth = 5; g.stroke();
      }
    }
  });

/** Lined notebook paper (no letters). */
export const paper = () =>
  make("paper", 512, 512, (g) => {
    g.fillStyle = "#fbf8ef"; g.fillRect(0, 0, 512, 512);
    g.strokeStyle = "rgba(90,130,200,0.45)"; g.lineWidth = 2;
    for (let y = 60; y < 512; y += 28) { g.beginPath(); g.moveTo(0, y); g.lineTo(512, y); g.stroke(); }
    g.strokeStyle = "rgba(220,80,80,0.6)";
    g.beginPath(); g.moveTo(70, 0); g.lineTo(70, 512); g.stroke();
  });

/** Brick for the street houses. */
export const siding = (key: string, color: string) =>
  make(`siding:${key}`, 256, 256, (g) => {
    g.fillStyle = color; g.fillRect(0, 0, 256, 256);
    g.fillStyle = "rgba(0,0,0,0.12)";
    for (let y = 0; y < 256; y += 32) g.fillRect(0, y, 256, 3);
  }, [2, 2]);

export const asphalt = () =>
  make("asphalt", 512, 512, (g, r) => {
    g.fillStyle = "#56565e"; g.fillRect(0, 0, 512, 512);
    for (let i = 0; i < 2500; i++) {
      g.fillStyle = r() > 0.5 ? "rgba(255,255,255,0.06)" : "rgba(0,0,0,0.08)";
      g.fillRect(r() * 512, r() * 512, 2, 2);
    }
  }, [4, 4]);
