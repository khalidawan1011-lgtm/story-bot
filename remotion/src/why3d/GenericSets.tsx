import React, { useMemo } from "react";
import * as THREE from "three";
import { wall, woodPlanks } from "./textures";

// Places that fit any "why is it made like this" topic: a home kitchen, a
// workshop, an office/lab, a plain studio with a pedestal, and a table
// close-up. Same units as Sets.tsx: metres, the cast stands on y = 0 around
// z = 0 facing +z. The hero object is put in by Why3D.tsx (Props.tsx).

const std = (color: string, rough = 0.7, extra: Partial<THREE.MeshStandardMaterialParameters> = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0, ...extra });

const Sun: React.FC<{ pos: [number, number, number]; color?: string; intensity?: number; size?: number }> =
  ({ pos, color = "#ffe1b8", intensity = 2.3, size = 5 }) => {
    const light = useMemo(() => {
      const l = new THREE.DirectionalLight(color, intensity);
      l.position.set(...pos);
      l.castShadow = true;
      l.shadow.mapSize.set(1024, 1024);
      l.shadow.bias = -0.0004;
      l.shadow.normalBias = 0.02;
      const c = l.shadow.camera as THREE.OrthographicCamera;
      c.left = -size; c.right = size; c.top = size; c.bottom = -size; c.near = 0.5; c.far = 40;
      return l;
    }, [pos.join(), color, intensity, size]);
    return (<><primitive object={light} /><primitive object={light.target} /></>);
  };

// ------------------------------------------------------------ kitchen

export const Kitchen: React.FC<{ t: number }> = () => {
  const m = useMemo(() => ({
    floor: new THREE.MeshStandardMaterial({ map: woodPlanks("kfloor", 30, 58, [3, 3], 9), roughness: 0.55 }),
    wall: new THREE.MeshStandardMaterial({ map: wall("kwall", "#cfe6e0", [2, 1]), roughness: 0.9 }),
    tile: std("#f3f1ea", 0.35), cab: std("#4f8fa8", 0.55), top: std("#efe6d6", 0.35), steel: std("#b9c0c8", 0.3, { metalness: 0.6 }),
    fridge: std("#f4f4f2", 0.35), handle: std("#8d949c", 0.3, { metalness: 0.6 }), wood: std("#b07a4a", 0.6),
    glass: new THREE.MeshStandardMaterial({ color: "#fff8e1", emissive: "#ffeab0", emissiveIntensity: 1.2 }),
    fruit: std("#e0453a", 0.5), fruit2: std("#f6c21c", 0.5),
  }), []);
  return (
    <group>
      <color attach="background" args={["#cfe6e0"]} />
      <fog attach="fog" args={["#d8ebe6", 7, 18]} />
      <hemisphereLight args={["#fff6e8", "#6d5a48", 0.95]} />
      <Sun pos={[-4, 6, 4]} />
      <pointLight position={[0.5, 2.6, 1.2]} intensity={4} distance={7} color="#ffe2b0" />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[16, 14]} /></mesh>
      <mesh position={[0, 2, -2.6]} material={m.wall} receiveShadow><planeGeometry args={[16, 4]} /></mesh>
      {/* counter run along the back wall */}
      <mesh position={[0.2, 0.45, -2.25]} material={m.cab} castShadow receiveShadow><boxGeometry args={[4.2, 0.9, 0.6]} /></mesh>
      <mesh position={[0.2, 0.93, -2.25]} material={m.top} castShadow receiveShadow><boxGeometry args={[4.3, 0.06, 0.66]} /></mesh>
      {[-1.5, -0.5, 0.5, 1.5].map((x) => (
        <mesh key={x} position={[x + 0.2, 0.6, -1.94]} material={m.handle}><boxGeometry args={[0.22, 0.03, 0.03]} /></mesh>
      ))}
      <mesh position={[0.2, 1.45, -2.57]} material={m.tile}><planeGeometry args={[4.3, 1.0]} /></mesh>
      {/* wall cupboards and a window */}
      <mesh position={[-1.0, 2.25, -2.4]} material={m.cab} castShadow><boxGeometry args={[1.6, 0.7, 0.35]} /></mesh>
      <mesh position={[1.4, 2.25, -2.4]} material={m.cab} castShadow><boxGeometry args={[1.2, 0.7, 0.35]} /></mesh>
      <mesh position={[0.25, 1.75, -2.58]} material={m.glass}><planeGeometry args={[0.8, 0.6]} /></mesh>
      {/* fridge */}
      <group position={[2.85, 0, -2.2]}>
        <mesh position={[0, 0.95, 0]} material={m.fridge} castShadow receiveShadow><boxGeometry args={[0.8, 1.9, 0.7]} /></mesh>
        <mesh position={[-0.3, 1.25, 0.36]} material={m.handle}><boxGeometry args={[0.03, 0.4, 0.03]} /></mesh>
        <mesh position={[-0.3, 0.55, 0.36]} material={m.handle}><boxGeometry args={[0.03, 0.3, 0.03]} /></mesh>
      </group>
      {/* stove and a pot */}
      <mesh position={[-0.9, 0.97, -2.2]} material={m.steel}><boxGeometry args={[0.6, 0.02, 0.5]} /></mesh>
      <mesh position={[-0.9, 1.08, -2.2]} material={m.steel} castShadow><cylinderGeometry args={[0.16, 0.15, 0.2, 28]} /></mesh>
      {/* table with a fruit bowl at the side */}
      <group position={[-2.3, 0, -0.6]}>
        <mesh position={[0, 0.74, 0]} material={m.wood} castShadow receiveShadow><boxGeometry args={[1.0, 0.05, 0.8]} /></mesh>
        {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sz], i) => (
          <mesh key={i} position={[sx * 0.43, 0.37, sz * 0.33]} material={m.wood} castShadow><boxGeometry args={[0.05, 0.74, 0.05]} /></mesh>
        ))}
        <mesh position={[0.1, 0.82, 0]} material={m.fruit} castShadow><sphereGeometry args={[0.07, 18, 14]} /></mesh>
        <mesh position={[0.22, 0.81, 0.06]} material={m.fruit2} castShadow><sphereGeometry args={[0.065, 18, 14]} /></mesh>
      </group>
    </group>
  );
};

// ------------------------------------------------------------ workshop / factory

export const Workshop: React.FC<{ t: number }> = ({ t }) => {
  const m = useMemo(() => ({
    floor: std("#6f6a62", 0.85), wall: new THREE.MeshStandardMaterial({ map: wall("wwall", "#9a8b78", [3, 1]), roughness: 0.9 }),
    metal: std("#7a828e", 0.4, { metalness: 0.5 }), belt: std("#2b2b2e", 0.7), yellow: std("#f2b632", 0.5),
    crate: new THREE.MeshStandardMaterial({ map: woodPlanks("crate", 32, 52, [1, 1], 5), roughness: 0.6 }),
    bench: new THREE.MeshStandardMaterial({ map: woodPlanks("bench", 26, 40, [1, 1], 6), roughness: 0.6 }),
    lamp: new THREE.MeshStandardMaterial({ color: "#fff4d6", emissive: "#ffe6a8", emissiveIntensity: 1.4 }),
    box: std("#c99a62", 0.75),
  }), []);
  const beltShift = (t * 0.35) % 0.5;
  return (
    <group>
      <color attach="background" args={["#4a4038"]} />
      <fog attach="fog" args={["#4a4038", 6, 15]} />
      <hemisphereLight args={["#ffe2bc", "#2f2a26", 0.7]} />
      <Sun pos={[-4, 7, 3]} intensity={1.9} color="#ffe0b0" />
      {[-1.6, 0.6, 2.6].map((x) => (
        <group key={x} position={[x, 2.8, -0.4]}>
          <mesh material={m.metal}><coneGeometry args={[0.24, 0.2, 24, 1, true]} /></mesh>
          <mesh position={[0, -0.06, 0]} material={m.lamp}><sphereGeometry args={[0.07, 16, 12]} /></mesh>
          <pointLight position={[0, -0.2, 0]} intensity={4} distance={5} color="#ffd59a" />
        </group>
      ))}
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[16, 14]} /></mesh>
      <mesh position={[0, 2.2, -3]} material={m.wall} receiveShadow><planeGeometry args={[16, 4.4]} /></mesh>
      {/* safety line on the floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.004, -1.0]} material={m.yellow}><planeGeometry args={[10, 0.08]} /></mesh>
      {/* conveyor belt with boxes moving along it */}
      <group position={[0, 0, -1.9]}>
        <mesh position={[0, 0.7, 0]} material={m.belt} receiveShadow castShadow><boxGeometry args={[5.2, 0.08, 0.7]} /></mesh>
        {[-2.4, -0.8, 0.8, 2.4].map((x) => (
          <mesh key={x} position={[x, 0.33, 0]} material={m.metal} castShadow><boxGeometry args={[0.08, 0.66, 0.6]} /></mesh>
        ))}
        {[-2, -1, 0, 1, 2].map((k) => (
          <mesh key={k} position={[k * 1.0 + beltShift * 2 - 0.5, 0.88, 0]} material={m.box} castShadow>
            <boxGeometry args={[0.36, 0.28, 0.36]} />
          </mesh>
        ))}
      </group>
      {/* shelves of crates */}
      {[-2.9, 2.9].map((x) => (
        <group key={x} position={[x, 0, -1.2]}>
          {[0, 1].map((r) => [0, 1].map((c) => (
            <mesh key={`${r}${c}`} position={[c * 0.55 - 0.27, 0.25 + r * 0.5, 0]} material={m.crate} castShadow receiveShadow>
              <boxGeometry args={[0.5, 0.46, 0.5]} />
            </mesh>
          )))}
        </group>
      ))}
      {/* a big machine with a spinning wheel */}
      <group position={[-2.0, 0, -2.5]}>
        <mesh position={[0, 0.75, 0]} material={m.metal} castShadow receiveShadow><boxGeometry args={[1.0, 1.5, 0.6]} /></mesh>
        <mesh position={[0.2, 1.75, 0.2]} rotation={[0, 0, t * 1.4]} material={m.yellow} castShadow>
          <torusGeometry args={[0.28, 0.05, 10, 30]} />
        </mesh>
      </group>
    </group>
  );
};

// ------------------------------------------------------------ office / lab

export const Lab: React.FC<{ t: number }> = ({ t }) => {
  const m = useMemo(() => ({
    floor: std("#d9dde3", 0.6), wall: new THREE.MeshStandardMaterial({ map: wall("lwall", "#eef1f6", [2, 1]), roughness: 0.9 }),
    desk: std("#f6f6f4", 0.4), leg: std("#8d949c", 0.35, { metalness: 0.5 }), screen: std("#132a40", 0.2, { emissive: "#2f7fd6", emissiveIntensity: 0.6 }),
    board: std("#ffffff", 0.5), frame: std("#9aa3ae", 0.4), blue: std("#2f7fd6", 0.45),
    liquid: new THREE.MeshStandardMaterial({ color: "#5fd18b", emissive: "#2fa35f", emissiveIntensity: 0.5, transparent: true, opacity: 0.8 }),
    glass: new THREE.MeshStandardMaterial({ color: "#dff3ff", roughness: 0.1, transparent: true, opacity: 0.45 }),
    plant: std("#3fa35a", 0.6), pot: std("#ffffff", 0.5), lamp: new THREE.MeshStandardMaterial({ color: "#ffffff", emissive: "#f4f8ff", emissiveIntensity: 1.2 }),
  }), []);
  const bubble = (t * 0.6) % 1;
  return (
    <group>
      <color attach="background" args={["#e9eef5"]} />
      <fog attach="fog" args={["#e9eef5", 7, 18]} />
      <hemisphereLight args={["#ffffff", "#8a93a0", 1.0]} />
      <Sun pos={[-4, 6, 4]} intensity={2.0} color="#fff6ea" />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[16, 14]} /></mesh>
      <mesh position={[0, 2, -2.8]} material={m.wall} receiveShadow><planeGeometry args={[16, 4]} /></mesh>
      {[-1.6, 0.4, 2.4].map((x) => (
        <mesh key={x} position={[x, 3.0, -0.8]} material={m.lamp}><boxGeometry args={[1.0, 0.04, 0.25]} /></mesh>
      ))}
      {/* whiteboard with a simple chart */}
      <group position={[-0.6, 1.7, -2.76]}>
        <mesh material={m.frame}><boxGeometry args={[2.1, 1.15, 0.04]} /></mesh>
        <mesh position={[0, 0, 0.025]} material={m.board}><planeGeometry args={[2.0, 1.05]} /></mesh>
        {[0.25, 0.45, 0.35, 0.7].map((h, i) => (
          <mesh key={i} position={[-0.6 + i * 0.4, -0.45 + h / 2, 0.03]} material={m.blue}><planeGeometry args={[0.22, h]} /></mesh>
        ))}
      </group>
      {/* desk with a monitor */}
      <group position={[1.9, 0, -2.0]}>
        <mesh position={[0, 0.75, 0]} material={m.desk} castShadow receiveShadow><boxGeometry args={[1.6, 0.05, 0.7]} /></mesh>
        {[-0.75, 0.75].map((x) => <mesh key={x} position={[x, 0.37, 0]} material={m.leg}><boxGeometry args={[0.05, 0.74, 0.6]} /></mesh>)}
        <mesh position={[0, 1.12, -0.1]} material={m.leg}><boxGeometry args={[0.9, 0.55, 0.04]} /></mesh>
        <mesh position={[0, 1.12, -0.077]} material={m.screen}><planeGeometry args={[0.84, 0.49]} /></mesh>
        <mesh position={[0, 0.85, -0.1]} material={m.leg}><boxGeometry args={[0.06, 0.18, 0.06]} /></mesh>
      </group>
      {/* lab bench with flasks */}
      <group position={[-2.4, 0, -1.6]}>
        <mesh position={[0, 0.85, 0]} material={m.desk} castShadow receiveShadow><boxGeometry args={[1.3, 0.06, 0.6]} /></mesh>
        <mesh position={[0, 0.42, 0]} material={m.leg} castShadow><boxGeometry args={[1.2, 0.82, 0.5]} /></mesh>
        {[-0.35, 0, 0.35].map((x, i) => (
          <group key={x} position={[x, 0.88, 0]}>
            <mesh position={[0, 0.12, 0]} material={m.glass}><cylinderGeometry args={[0.03, 0.1, 0.24, 20]} /></mesh>
            <mesh position={[0, 0.07, 0]} material={m.liquid}><cylinderGeometry args={[0.055, 0.095, 0.12, 20]} /></mesh>
            <mesh position={[0, 0.16 + ((bubble + i * 0.33) % 1) * 0.25, 0]} material={m.liquid}><sphereGeometry args={[0.018, 10, 8]} /></mesh>
          </group>
        ))}
      </group>
      <group position={[3.2, 0, -1.2]}>
        <mesh position={[0, 0.18, 0]} material={m.pot} castShadow><cylinderGeometry args={[0.18, 0.14, 0.36, 20]} /></mesh>
        <mesh position={[0, 0.6, 0]} material={m.plant} castShadow><sphereGeometry args={[0.32, 18, 14]} /></mesh>
      </group>
    </group>
  );
};

// ------------------------------------------------------------ studio with a pedestal

export const PEDESTAL_TOP = 0.9;

export const Studio: React.FC<{ t: number }> = () => {
  const m = useMemo(() => ({
    floor: std("#f1e6d4", 0.5), back: std("#f6c86a", 0.9), ped: std("#ffffff", 0.35), ring: std("#f07c1e", 0.5),
    disc: std("#ffffff", 0.6),
  }), []);
  return (
    <group>
      <color attach="background" args={["#f6c86a"]} />
      <fog attach="fog" args={["#f6c86a", 8, 20]} />
      <hemisphereLight args={["#fff4e0", "#c98a3a", 1.0]} />
      <Sun pos={[-3, 6, 4]} intensity={2.2} color="#fff2dc" size={4} />
      <spotLight position={[0, 4.2, 2.2]} angle={0.45} penumbra={0.6} intensity={30} distance={10} color="#fff4e0" castShadow />
      {/* a seamless backdrop that curves into the floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[20, 14]} /></mesh>
      <mesh position={[0, 3, -3.2]} material={m.back}><planeGeometry args={[20, 6]} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.003, 0]} material={m.disc} receiveShadow><circleGeometry args={[2.2, 64]} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.005, 0]} material={m.ring}><ringGeometry args={[2.2, 2.3, 64]} /></mesh>
      <mesh position={[0, PEDESTAL_TOP / 2, -0.2]} material={m.ped} castShadow receiveShadow>
        <cylinderGeometry args={[0.42, 0.48, PEDESTAL_TOP, 40]} />
      </mesh>
      <mesh position={[0, PEDESTAL_TOP - 0.02, -0.2]} material={m.ring}><cylinderGeometry args={[0.44, 0.44, 0.04, 40]} /></mesh>
    </group>
  );
};

// ------------------------------------------------------------ table close-up

export const TABLE_TOP = 0.76;

export const Tabletop: React.FC<{ t: number }> = () => {
  const m = useMemo(() => ({
    floor: new THREE.MeshStandardMaterial({ map: woodPlanks("tfloor", 26, 46, [3, 3], 10), roughness: 0.55 }),
    wall: new THREE.MeshStandardMaterial({ map: wall("twall", "#efe2c6", [2, 1]), roughness: 0.9 }),
    top: new THREE.MeshStandardMaterial({ map: woodPlanks("ttop", 30, 52, [1, 1], 5), roughness: 0.45 }),
    leg: std("#6b4528", 0.6), mat: std("#2f7f6a", 0.8),
  }), []);
  return (
    <group>
      <color attach="background" args={["#e3cda6"]} />
      <fog attach="fog" args={["#e3cda6", 2, 7]} />
      <hemisphereLight args={["#fff1d8", "#6b4a2c", 0.95]} />
      <Sun pos={[-2, 4, 2.5]} intensity={2.5} size={1.5} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[10, 10]} /></mesh>
      <mesh position={[0, 2, -2.2]} material={m.wall}><planeGeometry args={[10, 4]} /></mesh>
      <mesh position={[0, TABLE_TOP - 0.025, 0]} material={m.top} castShadow receiveShadow><boxGeometry args={[1.6, 0.05, 0.9]} /></mesh>
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sz], i) => (
        <mesh key={i} position={[sx * 0.72, (TABLE_TOP - 0.05) / 2, sz * 0.38]} material={m.leg} castShadow>
          <boxGeometry args={[0.05, TABLE_TOP - 0.05, 0.05]} />
        </mesh>
      ))}
      <mesh position={[0, TABLE_TOP + 0.002, 0.05]} rotation={[-Math.PI / 2, 0, 0.08]} material={m.mat} receiveShadow>
        <planeGeometry args={[0.7, 0.5]} />
      </mesh>
    </group>
  );
};
