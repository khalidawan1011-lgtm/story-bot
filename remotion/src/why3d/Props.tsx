import React, { useMemo } from "react";
import * as THREE from "three";

// Everyday objects for any "why is X made like this" topic, built from
// primitives. Each stands on y = 0, about 0.5 m tall, centred on x = 0, z = 0,
// so a set can put it on a pedestal, a table or the floor at any scale.
// src/why3d_video.py PROPS lists the same names: keep the two in step.

export type PropName =
  | "pencil" | "ball" | "box" | "bottle" | "mug" | "can" | "book" | "phone" | "bulb" | "clock"
  | "key" | "coin" | "gear" | "question" | "battery" | "plant";

type G = React.ComponentProps<"group">;

const mat = (color: string, rough = 0.55, metal = 0, extra: Partial<THREE.MeshStandardMaterialParameters> = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: metal, ...extra });

const useM = () => useMemo(() => ({
  yellow: mat("#f6c21c", 0.45), pink: mat("#f29bb0"), wood: mat("#e9c28f", 0.7), lead: mat("#3a3a3a", 0.4),
  steel: mat("#b8bec8", 0.3, 0.7), dark: mat("#2b2f36", 0.45), red: mat("#e0453a", 0.45), blue: mat("#2f7fd6", 0.4),
  green: mat("#3fa35a", 0.55), white: mat("#f4f1ea", 0.5), brown: mat("#8a5a34", 0.7), gold: mat("#f2b632", 0.25, 0.8),
  glass: mat("#cfe9ff", 0.08, 0, { transparent: true, opacity: 0.55 }),
  glow: mat("#fff2c2", 0.3, 0, { emissive: "#ffd56b", emissiveIntensity: 1.6 }),
  screen: mat("#16324f", 0.2, 0, { emissive: "#2f7fd6", emissiveIntensity: 0.5 }),
  orange: mat("#f07c1e", 0.5), cream: mat("#f6ead2", 0.8), soil: mat("#5b3a24", 0.9),
}), []);

type M = ReturnType<typeof useM>;

const Pencil: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.06, 0]} rotation={[0, 0.5, 0]}>
    <mesh rotation={[0, 0, Math.PI / 2]} material={m.yellow} castShadow><cylinderGeometry args={[0.05, 0.05, 0.62, 6]} /></mesh>
    <mesh position={[0.37, 0, 0]} rotation={[0, 0, -Math.PI / 2]} material={m.wood} castShadow><coneGeometry args={[0.049, 0.12, 6]} /></mesh>
    <mesh position={[0.42, 0, 0]} rotation={[0, 0, -Math.PI / 2]} material={m.lead}><coneGeometry args={[0.018, 0.035, 12]} /></mesh>
    <mesh position={[-0.33, 0, 0]} rotation={[0, 0, Math.PI / 2]} material={m.steel}><cylinderGeometry args={[0.052, 0.052, 0.05, 20]} /></mesh>
    <mesh position={[-0.38, 0, 0]} rotation={[0, 0, Math.PI / 2]} material={m.pink}><cylinderGeometry args={[0.05, 0.05, 0.06, 20]} /></mesh>
  </group>
);

const Ball: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.24, 0]}>
    <mesh material={m.red} castShadow><sphereGeometry args={[0.24, 40, 28]} /></mesh>
    <mesh rotation={[Math.PI / 2, 0, 0]} material={m.white}><torusGeometry args={[0.241, 0.018, 8, 48]} /></mesh>
  </group>
);

const Box: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.2, 0]} rotation={[0, 0.5, 0]}>
    <mesh material={m.brown} castShadow receiveShadow><boxGeometry args={[0.5, 0.4, 0.4]} /></mesh>
    <mesh position={[0, 0.001, 0]} material={m.cream}><boxGeometry args={[0.08, 0.405, 0.405]} /></mesh>
  </group>
);

const Bottle: React.FC<{ m: M }> = ({ m }) => (
  <group>
    <mesh position={[0, 0.17, 0]} material={m.glass} castShadow><cylinderGeometry args={[0.1, 0.1, 0.34, 32]} /></mesh>
    <mesh position={[0, 0.38, 0]} material={m.glass}><cylinderGeometry args={[0.035, 0.1, 0.1, 32]} /></mesh>
    <mesh position={[0, 0.46, 0]} material={m.blue}><cylinderGeometry args={[0.04, 0.04, 0.05, 20]} /></mesh>
    <mesh position={[0, 0.17, 0]} material={m.blue}><cylinderGeometry args={[0.102, 0.102, 0.1, 32]} /></mesh>
  </group>
);

const Mug: React.FC<{ m: M }> = ({ m }) => (
  <group rotation={[0, -0.6, 0]}>
    <mesh position={[0, 0.17, 0]} material={m.white} castShadow><cylinderGeometry args={[0.15, 0.13, 0.34, 32]} /></mesh>
    <mesh position={[0, 0.335, 0]} material={m.brown}><cylinderGeometry args={[0.135, 0.135, 0.01, 32]} /></mesh>
    <mesh position={[0.17, 0.18, 0]} material={m.white} castShadow><torusGeometry args={[0.08, 0.022, 10, 24]} /></mesh>
  </group>
);

const Can: React.FC<{ m: M }> = ({ m }) => (
  <group>
    <mesh position={[0, 0.2, 0]} material={m.red} castShadow><cylinderGeometry args={[0.12, 0.12, 0.36, 32]} /></mesh>
    <mesh position={[0, 0.39, 0]} material={m.steel}><cylinderGeometry args={[0.1, 0.12, 0.03, 32]} /></mesh>
    <mesh position={[0, 0.01, 0]} material={m.steel}><cylinderGeometry args={[0.12, 0.1, 0.03, 32]} /></mesh>
    <mesh position={[0, 0.2, 0]} material={m.white}><cylinderGeometry args={[0.121, 0.121, 0.06, 32]} /></mesh>
  </group>
);

const Book: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.06, 0]} rotation={[0, 0.4, 0]}>
    <mesh material={m.blue} castShadow><boxGeometry args={[0.46, 0.12, 0.34]} /></mesh>
    <mesh position={[0.012, 0, 0]} material={m.cream}><boxGeometry args={[0.44, 0.1, 0.33]} /></mesh>
    <mesh position={[0, 0.17, 0]} rotation={[0, -0.3, 0]} material={m.red} castShadow><boxGeometry args={[0.4, 0.1, 0.3]} /></mesh>
  </group>
);

const Phone: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.28, 0]} rotation={[-0.15, 0.3, 0]}>
    <mesh material={m.dark} castShadow><boxGeometry args={[0.28, 0.55, 0.035]} /></mesh>
    <mesh position={[0, 0, 0.019]} material={m.screen}><planeGeometry args={[0.25, 0.5]} /></mesh>
  </group>
);

const Bulb: React.FC<{ m: M }> = ({ m }) => (
  <group>
    <mesh position={[0, 0.07, 0]} material={m.steel}><cylinderGeometry args={[0.07, 0.06, 0.14, 24]} /></mesh>
    <mesh position={[0, 0.26, 0]} material={m.glow}><sphereGeometry args={[0.16, 32, 24]} /></mesh>
    <pointLight position={[0, 0.28, 0.2]} intensity={1.2} distance={1.5} color="#ffd56b" />
  </group>
);

const Clock: React.FC<{ m: M; t: number }> = ({ m, t }) => (
  <group position={[0, 0.27, 0]}>
    <mesh rotation={[Math.PI / 2, 0, 0]} material={m.red} castShadow><cylinderGeometry args={[0.26, 0.26, 0.08, 40]} /></mesh>
    <mesh position={[0, 0, 0.041]} material={m.white}><circleGeometry args={[0.22, 40]} /></mesh>
    <mesh position={[0, 0, 0.045]} rotation={[0, 0, -t * 1.5]} material={m.dark}>
      <boxGeometry args={[0.018, 0.34, 0.01]} />
    </mesh>
    <mesh position={[0, 0.06, 0.047]} material={m.dark}><boxGeometry args={[0.022, 0.13, 0.01]} /></mesh>
    {[-1, 1].map((s) => (
      <mesh key={s} position={[s * 0.16, 0.25, 0]} material={m.steel}><sphereGeometry args={[0.07, 20, 14]} /></mesh>
    ))}
  </group>
);

const Key: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.36, 0]} rotation={[0, 0, -0.6]}>
    <mesh material={m.gold} castShadow><torusGeometry args={[0.1, 0.035, 12, 32]} /></mesh>
    <mesh position={[0, -0.25, 0]} material={m.gold} castShadow><boxGeometry args={[0.05, 0.32, 0.03]} /></mesh>
    <mesh position={[0.05, -0.36, 0]} material={m.gold}><boxGeometry args={[0.07, 0.04, 0.03]} /></mesh>
    <mesh position={[0.045, -0.28, 0]} material={m.gold}><boxGeometry args={[0.05, 0.035, 0.03]} /></mesh>
  </group>
);

const Coin: React.FC<{ m: M; t: number }> = ({ m, t }) => (
  <group position={[0, 0.26, 0]} rotation={[Math.PI / 2, 0, t * 1.2]}>
    <mesh material={m.gold} castShadow><cylinderGeometry args={[0.24, 0.24, 0.04, 48]} /></mesh>
    <mesh position={[0, 0.022, 0]} material={m.gold}><torusGeometry args={[0.19, 0.012, 8, 40]} /></mesh>
  </group>
);

const Gear: React.FC<{ m: M; t: number }> = ({ m, t }) => (
  <group position={[0, 0.27, 0]} rotation={[0, 0, t * 0.8]}>
    <mesh rotation={[Math.PI / 2, 0, 0]} material={m.steel} castShadow><cylinderGeometry args={[0.2, 0.2, 0.07, 32]} /></mesh>
    {Array.from({ length: 12 }).map((_, i) => {
      const a = (i / 12) * Math.PI * 2;
      return <mesh key={i} position={[Math.cos(a) * 0.22, Math.sin(a) * 0.22, 0]} rotation={[0, 0, a]} material={m.steel} castShadow>
        <boxGeometry args={[0.07, 0.06, 0.07]} /></mesh>;
    })}
    <mesh rotation={[Math.PI / 2, 0, 0]} material={m.dark}><cylinderGeometry args={[0.06, 0.06, 0.08, 20]} /></mesh>
  </group>
);

const Question: React.FC<{ m: M }> = ({ m }) => {
  const curve = useMemo(() => new THREE.TorusGeometry(0.13, 0.045, 14, 40, Math.PI * 1.45), []);
  return (
    <group position={[0, 0.12, 0]}>
      <mesh position={[0, 0.3, 0]} rotation={[0, 0, -Math.PI * 0.45]} geometry={curve} material={m.orange} castShadow />
      <mesh position={[0.01, 0.12, 0]} material={m.orange} castShadow><cylinderGeometry args={[0.045, 0.045, 0.12, 16]} /></mesh>
      <mesh position={[0.01, -0.03, 0]} material={m.orange} castShadow><sphereGeometry args={[0.055, 20, 16]} /></mesh>
    </group>
  );
};

const Battery: React.FC<{ m: M }> = ({ m }) => (
  <group position={[0, 0.07, 0]} rotation={[0, 0.5, Math.PI / 2]}>
    <mesh material={m.dark} castShadow><cylinderGeometry args={[0.08, 0.08, 0.45, 32]} /></mesh>
    <mesh position={[0, 0.12, 0]} material={m.orange}><cylinderGeometry args={[0.081, 0.081, 0.2, 32]} /></mesh>
    <mesh position={[0, 0.245, 0]} material={m.steel}><cylinderGeometry args={[0.03, 0.03, 0.04, 16]} /></mesh>
  </group>
);

const Plant: React.FC<{ m: M }> = ({ m }) => (
  <group>
    <mesh position={[0, 0.1, 0]} material={m.orange} castShadow><cylinderGeometry args={[0.14, 0.1, 0.2, 24]} /></mesh>
    <mesh position={[0, 0.2, 0]} material={m.soil}><cylinderGeometry args={[0.13, 0.13, 0.02, 24]} /></mesh>
    {[0, 1, 2, 3, 4].map((i) => (
      <mesh key={i} position={[Math.cos(i * 1.3) * 0.06, 0.34, Math.sin(i * 1.3) * 0.06]}
        rotation={[Math.sin(i * 1.3) * 0.5, 0, -Math.cos(i * 1.3) * 0.5]} scale={[0.6, 1.6, 0.25]} material={m.green} castShadow>
        <sphereGeometry args={[0.08, 16, 12]} />
      </mesh>
    ))}
  </group>
);

export const ObjectProp: React.FC<{ name: string; t: number } & G> = ({ name, t, ...rest }) => {
  const m = useM();
  const body = (() => {
    switch (name) {
      case "pencil": return <Pencil m={m} />;
      case "ball": return <Ball m={m} />;
      case "box": return <Box m={m} />;
      case "bottle": return <Bottle m={m} />;
      case "mug": return <Mug m={m} />;
      case "can": return <Can m={m} />;
      case "book": return <Book m={m} />;
      case "phone": return <Phone m={m} />;
      case "bulb": return <Bulb m={m} />;
      case "clock": return <Clock m={m} t={t} />;
      case "key": return <Key m={m} />;
      case "coin": return <Coin m={m} t={t} />;
      case "gear": return <Gear m={m} t={t} />;
      case "battery": return <Battery m={m} />;
      case "plant": return <Plant m={m} />;
      default: return <Question m={m} />;
    }
  })();
  return <group {...rest}>{body}</group>;
};

/** A white card with 1-3 words, so the object of the video is named on screen. */
export const LabelSign: React.FC<{ text: string } & G> = ({ text, ...rest }) => {
  const tex = useMemo(() => {
    const c = document.createElement("canvas");
    c.width = 1024; c.height = 288;
    const g = c.getContext("2d")!;
    g.fillStyle = "#fffaf0";
    g.beginPath(); g.roundRect(8, 8, 1008, 272, 48); g.fill();
    g.lineWidth = 14; g.strokeStyle = "#2a2230"; g.stroke();
    const word = text.toUpperCase().slice(0, 22);
    let size = 170;
    g.font = `900 ${size}px Arial Black, Arial, sans-serif`;
    while (g.measureText(word).width > 900 && size > 60) { size -= 8; g.font = `900 ${size}px Arial Black, Arial, sans-serif`; }
    g.fillStyle = "#2a2230"; g.textAlign = "center"; g.textBaseline = "middle";
    g.fillText(word, 512, 150);
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  }, [text]);
  return (
    <group {...rest}>
      <mesh castShadow><planeGeometry args={[1.0, 0.28]} /><meshStandardMaterial map={tex} transparent roughness={0.6} /></mesh>
    </group>
  );
};
