import React, { useMemo } from "react";
import * as THREE from "three";
import { asphalt, chalkboard, hexBoard, paper, siding, sunsetSky, wall, woodPlanks } from "./textures";

// The five sets of the pencil story, built from primitives. Units are metres;
// characters stand on y = 0 around x in [-1, 1], z = 0, facing the camera (+z).

type G = React.ComponentProps<"group">;

const std = (color: string, rough = 0.7, extra: Partial<THREE.MeshStandardMaterialParameters> = {}) =>
  new THREE.MeshStandardMaterial({ color, roughness: rough, metalness: 0, ...extra });

const useMats = () => useMemo(() => ({
  floor: new THREE.MeshStandardMaterial({ map: woodPlanks("floor", 26, 46, [3, 3], 10), roughness: 0.55 }),
  desk: new THREE.MeshStandardMaterial({ map: woodPlanks("desk", 30, 50, [1, 1], 5), roughness: 0.5 }),
  darkWood: new THREE.MeshStandardMaterial({ map: woodPlanks("dark", 22, 30, [1, 1], 6), roughness: 0.6 }),
  wallCream: new THREE.MeshStandardMaterial({ map: wall("cream", "#efe2c6", [2, 1]), roughness: 0.9 }),
  wainscot: new THREE.MeshStandardMaterial({ map: woodPlanks("wains", 24, 36, [4, 1], 3), roughness: 0.6 }),
  board: new THREE.MeshStandardMaterial({ map: chalkboard(), roughness: 0.85 }),
  metal: std("#6d7480", 0.45, { metalness: 0.5 }),
  yellow: std("#f6c21c", 0.45),
  pink: std("#f29bb0", 0.6),
  graphite: std("#3a3a3a", 0.4),
  woodTip: std("#e9c28f", 0.7),
  paper: new THREE.MeshStandardMaterial({ map: paper(), roughness: 0.9 }),
  glass: new THREE.MeshStandardMaterial({ color: "#fff4d6", emissive: "#ffe6a8", emissiveIntensity: 1.4, roughness: 0.3 }),
  frame: std("#f4efe4", 0.6),
}), []);

type M = ReturnType<typeof useMats>;

// ------------------------------------------------------------ props

/** A pencil lying along x: round (radial 20) or hexagonal (radial 6). */
export const Pencil: React.FC<{ m: M; sides: number; length?: number; r?: number } & G> =
  ({ m, sides, length = 0.19, r = 0.0045 * 1.6, ...rest }) => (
    <group {...rest}>
      <mesh rotation={[0, 0, Math.PI / 2]} material={m.yellow} castShadow receiveShadow>
        <cylinderGeometry args={[r, r, length, sides]} />
      </mesh>
      <mesh position={[length / 2 + 0.012, 0, 0]} rotation={[0, 0, -Math.PI / 2]} material={m.woodTip} castShadow>
        <coneGeometry args={[r * 0.98, 0.024, sides]} />
      </mesh>
      <mesh position={[length / 2 + 0.021, 0, 0]} rotation={[0, 0, -Math.PI / 2]} material={m.graphite}>
        <coneGeometry args={[r * 0.35, 0.007, 12]} />
      </mesh>
      <mesh position={[-length / 2 - 0.006, 0, 0]} rotation={[0, 0, Math.PI / 2]} material={m.metal}>
        <cylinderGeometry args={[r * 1.04, r * 1.04, 0.012, 20]} />
      </mesh>
      <mesh position={[-length / 2 - 0.018, 0, 0]} rotation={[0, 0, Math.PI / 2]} material={m.pink}>
        <cylinderGeometry args={[r, r, 0.014, 20]} />
      </mesh>
    </group>
  );

const Desk: React.FC<{ m: M; w?: number; d?: number; h?: number } & G> =
  ({ m, w = 0.9, d = 0.55, h = 0.74, ...rest }) => (
    <group {...rest}>
      <mesh position={[0, h, 0]} material={m.desk} castShadow receiveShadow><boxGeometry args={[w, 0.05, d]} /></mesh>
      {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sz], i) => (
        <mesh key={i} position={[sx * (w / 2 - 0.05), h / 2, sz * (d / 2 - 0.05)]} material={m.darkWood} castShadow>
          <boxGeometry args={[0.045, h, 0.045]} />
        </mesh>
      ))}
      <mesh position={[0, h - 0.12, 0]} material={m.darkWood} castShadow><boxGeometry args={[w - 0.1, 0.16, d - 0.1]} /></mesh>
    </group>
  );

const Chair: React.FC<{ m: M } & G> = ({ m, ...rest }) => (
  <group {...rest}>
    <mesh position={[0, 0.45, 0]} material={m.desk} castShadow receiveShadow><boxGeometry args={[0.42, 0.04, 0.4]} /></mesh>
    <mesh position={[0, 0.72, -0.18]} material={m.desk} castShadow><boxGeometry args={[0.42, 0.3, 0.035]} /></mesh>
    {[[-1, -1], [1, -1], [-1, 1], [1, 1]].map(([sx, sz], i) => (
      <mesh key={i} position={[sx * 0.18, 0.225, sz * 0.17]} material={m.darkWood} castShadow><boxGeometry args={[0.035, 0.45, 0.035]} /></mesh>
    ))}
  </group>
);

const Sun: React.FC<{ pos: [number, number, number]; color?: string; intensity?: number; size?: number; target?: [number, number, number] }> =
  ({ pos, color = "#ffd8a0", intensity = 2.6, size = 6, target = [0, 0, 0] }) => {
    const light = useMemo(() => {
      const l = new THREE.DirectionalLight(color, intensity);
      l.position.set(...pos);
      l.target.position.set(...target);
      l.castShadow = true;
      l.shadow.mapSize.set(1024, 1024);
      l.shadow.bias = -0.0004;
      l.shadow.normalBias = 0.02;
      l.shadow.radius = 4;
      const c = l.shadow.camera as THREE.OrthographicCamera;
      c.left = -size; c.right = size; c.top = size; c.bottom = -size; c.near = 0.5; c.far = 40;
      return l;
    }, [pos.join(), color, intensity, size, target.join()]);
    return (<><primitive object={light} /><primitive object={light.target} /></>);
  };

// ------------------------------------------------------------ classroom

const Window: React.FC<{ m: M } & G> = ({ m, ...rest }) => (
  <group {...rest}>
    <mesh material={m.glass}><planeGeometry args={[1.1, 1.5]} /></mesh>
    {[-0.56, 0.56].map((x) => <mesh key={x} position={[x, 0, 0.03]} material={m.frame}><boxGeometry args={[0.06, 1.6, 0.06]} /></mesh>)}
    {[-0.78, 0.78, 0].map((y) => <mesh key={y} position={[0, y, 0.03]} material={m.frame}><boxGeometry args={[1.18, 0.06, 0.06]} /></mesh>)}
    <mesh position={[0, 0, 0.03]} material={m.frame}><boxGeometry args={[0.04, 1.5, 0.04]} /></mesh>
  </group>
);

export const Classroom: React.FC = () => {
  const m = useMats();
  return (
    <group>
      <color attach="background" args={["#e8d6b5"]} />
      <fog attach="fog" args={["#e8d2ad", 7, 18]} />
      <hemisphereLight args={["#fff1d8", "#7a5434", 0.9]} />
      <ambientLight intensity={0.25} />
      <Sun pos={[-5, 6, 4]} intensity={2.4} />
      <pointLight position={[1.5, 2.6, 1.5]} intensity={6} distance={8} color="#ffcf8f" />
      {/* floor and walls */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[16, 14]} /></mesh>
      <mesh position={[0, 2, -3.2]} material={m.wallCream} receiveShadow><planeGeometry args={[16, 4]} /></mesh>
      <mesh position={[0, 0.5, -3.18]} material={m.wainscot} receiveShadow><planeGeometry args={[16, 1]} /></mesh>
      <mesh position={[-3.4, 2, 0]} rotation={[0, Math.PI / 2, 0]} material={m.wallCream} receiveShadow><planeGeometry args={[14, 4]} /></mesh>
      <Window m={m} position={[-3.38, 1.9, -1.4]} rotation={[0, Math.PI / 2, 0]} />
      <Window m={m} position={[-3.38, 1.9, 0.6]} rotation={[0, Math.PI / 2, 0]} />
      {/* chalkboard */}
      <mesh position={[0.4, 1.75, -3.15]} material={m.darkWood} castShadow><boxGeometry args={[3.0, 1.35, 0.06]} /></mesh>
      <mesh position={[0.4, 1.75, -3.11]} material={m.board}><planeGeometry args={[2.85, 1.2]} /></mesh>
      <mesh position={[0.4, 1.08, -3.07]} material={m.darkWood} castShadow><boxGeometry args={[2.9, 0.04, 0.12]} /></mesh>
      <mesh position={[0.9, 1.11, -3.05]} material={m.frame}><boxGeometry args={[0.1, 0.025, 0.025]} /></mesh>
      {/* rows of desks behind the cast */}
      {[-2.2, -0.6, 1.0, 2.6].map((x) => [-1.5, -2.5].map((z) => (
        <group key={`${x}${z}`}>
          <Desk m={m} position={[x, 0, z]} w={0.9} />
          <Chair m={m} position={[x, 0, z + 0.45]} rotation={[0, Math.PI, 0]} />
        </group>
      )))}
      <Pencil m={m} sides={20} position={[-0.6, 0.78, -1.5]} rotation={[0, 0.4, 0]} />
      <Pencil m={m} sides={20} position={[1.2, 0.012, 0.9]} rotation={[0, -0.7, 0]} />
    </group>
  );
};

// ------------------------------------------------------------ pencil rolling off a desk (scene 3)

export const FloorShot: React.FC<{ t: number }> = ({ t }) => {
  const m = useMats();
  const r = 0.0072;
  const deskH = 0.74, edgeZ = 0.275;
  // roll toward the edge, fall, bounce once, settle
  const rollEnd = 1.2;
  let z: number, y: number, spin: number;
  if (t < rollEnd) {
    const u = Math.max(0, t - 0.25) / (rollEnd - 0.25);
    z = -0.05 + (edgeZ + 0.01 + 0.05) * Math.min(1, u * u * 1.3);
    y = deskH + 0.025 + r;
    spin = (z + 0.05) / r;
  } else {
    const ft = t - rollEnd;
    const fall = Math.sqrt((2 * (deskH + 0.025)) / 9.8);
    if (ft < fall) {
      z = edgeZ + 0.02 + ft * 0.35;
      y = deskH + 0.025 + r - 4.9 * ft * ft;
      spin = (edgeZ + 0.1) / r + ft * 30;
    } else {
      const bt = ft - fall;
      const hop = Math.max(0, 0.6 * bt - 4.9 * bt * bt) * (bt < 0.25 ? 1 : 0);
      z = edgeZ + 0.02 + fall * 0.35 + Math.min(0.12, bt * 0.25);
      y = r + hop;
      spin = (edgeZ + 0.1) / r + fall * 30 + Math.min(0.12, bt * 0.25) / r;
    }
  }
  return (
    <group>
      <color attach="background" args={["#e3cda6"]} />
      <fog attach="fog" args={["#e3cda6", 3, 9]} />
      <hemisphereLight args={["#fff1d8", "#6b4a2c", 0.9]} />
      <Sun pos={[-3, 5, 3]} intensity={2.6} size={2} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[12, 12]} /></mesh>
      <mesh position={[0, 2, -2.6]} material={m.wallCream}><planeGeometry args={[12, 4]} /></mesh>
      <Desk m={m} position={[0, 0, 0]} w={1.0} d={0.55} />
      <Chair m={m} position={[0.9, 0, -0.3]} rotation={[0, 0.5, 0]} />
      <Desk m={m} position={[-1.3, 0, -1.2]} />
      <group position={[0.05, y, z]} rotation={[spin, 0, 0]}>
        <group rotation={[0, Math.PI / 2 * 0, 0]}><Pencil m={m} sides={20} r={r} length={0.19} /></group>
      </group>
    </group>
  );
};

// ------------------------------------------------------------ factory workshop

const Gear: React.FC<{ m: M; r: number; t: number; speed: number } & G> = ({ m, r, t, speed, ...rest }) => (
  <group {...rest}>
    <group rotation={[0, 0, t * speed]}>
      <mesh material={m.metal} castShadow><cylinderGeometry args={[r, r, 0.08, 28]} /></mesh>
      {Array.from({ length: 14 }).map((_, i) => {
        const a = (i / 14) * Math.PI * 2;
        return <mesh key={i} position={[Math.cos(a) * r, 0, Math.sin(a) * r]} rotation={[0, -a, 0]} material={m.metal} castShadow>
          <boxGeometry args={[0.07, 0.08, 0.07]} /></mesh>;
      })}
    </group>
  </group>
);

const Crate: React.FC<{ m: M; hex?: boolean } & G> = ({ m, hex = true, ...rest }) => (
  <group {...rest}>
    <mesh position={[0, 0.15, 0]} material={m.desk} castShadow receiveShadow><boxGeometry args={[0.6, 0.3, 0.4]} /></mesh>
    {Array.from({ length: 24 }).map((_, i) => (
      <Pencil key={i} m={m} sides={hex ? 6 : 20} length={0.5} r={0.014} position={[0, 0.31 + (i % 2) * 0.02, -0.16 + (i % 12) * 0.028]}
        rotation={[0, 0, 0]} />
    ))}
  </group>
);

export const Factory: React.FC<{ t: number }> = ({ t }) => {
  const m = useMats();
  return (
    <group>
      <color attach="background" args={["#3a2717"]} />
      <fog attach="fog" args={["#3b2818", 5, 14]} />
      <hemisphereLight args={["#ffd9a0", "#3a2414", 0.55]} />
      <ambientLight intensity={0.15} />
      <Sun pos={[-4, 7, 3]} intensity={1.6} color="#ffd29a" />
      {[-1.6, 0.4, 2.4].map((x) => (
        <group key={x} position={[x, 2.75, -0.6]}>
          <mesh material={m.metal}><coneGeometry args={[0.22, 0.18, 24, 1, true]} /></mesh>
          <mesh position={[0, -0.06, 0]} material={m.glass}><sphereGeometry args={[0.07, 16, 12]} /></mesh>
          <pointLight position={[0, -0.15, 0]} intensity={5} distance={5} color="#ffbe6e" castShadow={false} />
          <mesh position={[0, 0.5, 0]} material={m.graphite}><cylinderGeometry args={[0.008, 0.008, 1, 6]} /></mesh>
        </group>
      ))}
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.darkWood} receiveShadow><planeGeometry args={[16, 14]} /></mesh>
      <mesh position={[0, 2.2, -3]} material={m.darkWood} receiveShadow><planeGeometry args={[16, 4.4]} /></mesh>
      {[-2.4, -0.8, 0.8, 2.4].map((x) => (
        <mesh key={x} position={[x, 3.3, -1]} material={m.darkWood} castShadow><boxGeometry args={[0.18, 0.18, 6]} /></mesh>
      ))}
      {/* machine */}
      <group position={[-1.9, 0, -1.7]}>
        <mesh position={[0, 0.6, 0]} material={m.metal} castShadow receiveShadow><boxGeometry args={[1.1, 1.2, 0.8]} /></mesh>
        <Gear m={m} r={0.38} t={t} speed={1.2} position={[0.1, 1.55, 0.25]} rotation={[Math.PI / 2, 0, 0]} />
        <Gear m={m} r={0.22} t={t} speed={-2.1} position={[0.68, 1.45, 0.25]} rotation={[Math.PI / 2, 0, 0]} />
      </group>
      <group position={[2.0, 0, -1.9]}>
        <mesh position={[0, 0.45, 0]} material={m.metal} castShadow><cylinderGeometry args={[0.45, 0.5, 0.9, 24]} /></mesh>
        <Gear m={m} r={0.3} t={t} speed={1.6} position={[0, 1.05, 0]} />
      </group>
      {/* workbench with crates of pencils */}
      <Desk m={m} position={[1.4, 0, -0.9]} w={1.6} d={0.7} h={0.82} />
      <Crate m={m} position={[1.1, 0.845, -0.9]} />
      <Crate m={m} position={[1.8, 0.845, -0.85]} rotation={[0, 0.2, 0]} />
      <Crate m={m} position={[-0.9, 0, -0.6]} rotation={[0, -0.3, 0]} />
      <Crate m={m} position={[-1.3, 0, 0.3]} rotation={[0, 0.4, 0]} hex={false} />
    </group>
  );
};

// ------------------------------------------------------------ desk close-up with a hexagonal pencil

export const DeskClose: React.FC<{ t: number }> = ({ t }) => {
  const m = useMats();
  // the hexagonal pencil gets a nudge, rocks once, and stays put
  const rock = t > 0.8 ? Math.sin((t - 0.8) * 9) * Math.exp(-(t - 0.8) * 3) * 0.35 : 0;
  return (
    <group>
      <color attach="background" args={["#d9c29a"]} />
      <fog attach="fog" args={["#d9c29a", 1.5, 5]} />
      <hemisphereLight args={["#fff2db", "#6b4a2c", 0.9]} />
      <Sun pos={[-2, 4, 2]} intensity={2.6} size={1} target={[0, 0.76, 0]} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.floor} receiveShadow><planeGeometry args={[10, 10]} /></mesh>
      <mesh position={[0, 2, -2.2]} material={m.wallCream}><planeGeometry args={[10, 4]} /></mesh>
      <Desk m={m} position={[0, 0, 0]} w={1.4} d={0.8} />
      <mesh position={[-0.12, 0.768, -0.05]} rotation={[-Math.PI / 2, 0, 0.12]} material={m.paper} receiveShadow castShadow>
        <boxGeometry args={[0.3, 0.4, 0.008]} />
      </mesh>
      <group position={[0.05, 0.765 + 0.0095, 0.12]} rotation={[rock, 0.35, 0]}>
        <Pencil m={m} sides={6} r={0.0095} length={0.2} />
      </group>
      <Pencil m={m} sides={6} r={0.0095} length={0.2} position={[0.25, 0.775, -0.18]} rotation={[0, -0.6, 0]} />
    </group>
  );
};

// ------------------------------------------------------------ board with hexagon grooves

export const Boards: React.FC<{ t: number }> = ({ t }) => {
  const m = useMats();
  const hex = useMemo(() => new THREE.MeshStandardMaterial({ map: hexBoard(), roughness: 0.65 }), []);
  const side = useMemo(() => std("#b98a55", 0.7), []);
  // pencils slide into the grooves one by one
  return (
    <group>
      <color attach="background" args={["#3b2818"]} />
      <fog attach="fog" args={["#3b2818", 4, 12]} />
      <hemisphereLight args={["#ffdcab", "#3a2414", 0.7]} />
      <Sun pos={[-3, 6, 4]} intensity={2.2} color="#ffd6a0" size={3} />
      <pointLight position={[0.6, 2.2, 0.8]} intensity={5} distance={6} color="#ffc27a" />
      <mesh rotation={[-Math.PI / 2, 0, 0]} material={m.darkWood} receiveShadow><planeGeometry args={[14, 14]} /></mesh>
      <mesh position={[0, 2.2, -2.6]} material={m.darkWood}><planeGeometry args={[14, 4.4]} /></mesh>
      <Desk m={m} position={[0.0, 0, -0.1]} w={1.5} d={0.9} h={0.82} />
      <mesh position={[0.0, 0.875, -0.1]} material={[side, side, hex, side, side, side]} castShadow receiveShadow>
        <boxGeometry args={[1.1, 0.06, 0.7]} />
      </mesh>
      {Array.from({ length: 5 }).map((_, i) => {
        const appear = Math.min(1, Math.max(0, (t - 0.4 - i * 0.0) / 0.35));
        return (
          <group key={i} position={[0.0 - 0.3 + i * 0.15 - (1 - appear) * 0.0, 0.92 + (1 - appear) * 0.25, -0.1]} rotation={[0, Math.PI / 2, 0]}>
            <Pencil m={m} sides={6} r={0.028} length={0.62} />
          </group>
        );
      })}
    </group>
  );
};

// ------------------------------------------------------------ street at sunset

const House: React.FC<{ color: string; roof: string; w: number; h: number } & G> =
  ({ color, roof, w, h, ...rest }) => {
    const mats = useMemo(() => ({
      wall: new THREE.MeshStandardMaterial({ map: siding(color, color), roughness: 0.8 }),
      roof: std(roof, 0.7), win: new THREE.MeshStandardMaterial({ color: "#ffe3a3", emissive: "#ffcf73", emissiveIntensity: 0.9 }),
      trim: std("#fbf4e6", 0.6), door: std("#6b3f2a", 0.6),
    }), [color, roof]);
    return (
      <group {...rest}>
        <mesh position={[0, h / 2, 0]} material={mats.wall} castShadow receiveShadow><boxGeometry args={[w, h, 2]} /></mesh>
        <mesh position={[0, h + 0.55, 0]} rotation={[0, Math.PI / 4, 0]} scale={[w / 1.3, 1, 1.6 / 1.3]} material={mats.roof} castShadow>
          <coneGeometry args={[1.05, 1.1, 4]} />
        </mesh>
        {[-w / 4, w / 4].map((x) => (
          <group key={x} position={[x, h * 0.62, 1.01]}>
            <mesh material={mats.trim}><planeGeometry args={[0.55, 0.65]} /></mesh>
            <mesh position={[0, 0, 0.01]} material={mats.win}><planeGeometry args={[0.45, 0.55]} /></mesh>
          </group>
        ))}
        <mesh position={[0, 0.5, 1.01]} material={mats.door}><planeGeometry args={[0.5, 1.0]} /></mesh>
      </group>
    );
  };

const Tree: React.FC<G> = (props) => {
  const mats = useMemo(() => ({ trunk: std("#6b4528", 0.8), leaf: std("#4f9a48", 0.75), leaf2: std("#64ad52", 0.75) }), []);
  return (
    <group {...props}>
      <mesh position={[0, 0.6, 0]} material={mats.trunk} castShadow><cylinderGeometry args={[0.08, 0.11, 1.2, 10]} /></mesh>
      <mesh position={[0, 1.55, 0]} material={mats.leaf} castShadow><sphereGeometry args={[0.65, 20, 16]} /></mesh>
      <mesh position={[0.35, 1.3, 0.2]} material={mats.leaf2} castShadow><sphereGeometry args={[0.42, 18, 14]} /></mesh>
      <mesh position={[-0.35, 1.35, 0.1]} material={mats.leaf2} castShadow><sphereGeometry args={[0.45, 18, 14]} /></mesh>
    </group>
  );
};

export const Street: React.FC = () => {
  const sky = useMemo(() => new THREE.MeshBasicMaterial({ map: sunsetSky(), fog: false }), []);
  const mats = useMemo(() => ({
    road: new THREE.MeshStandardMaterial({ map: asphalt(), roughness: 0.9 }),
    walk: std("#cfc3b2", 0.85), grass: std("#7fb45a", 0.9), line: std("#f3f0e6", 0.6),
    sun: new THREE.MeshBasicMaterial({ color: "#fff1c8", fog: false }),
  }), []);
  return (
    <group>
      <fog attach="fog" args={["#ffcf9c", 12, 40]} />
      <hemisphereLight args={["#ffd7b0", "#5d6b4a", 0.9]} />
      <Sun pos={[6, 3.5, -6]} intensity={2.4} color="#ffb070" size={8} target={[0, 0, 0]} />
      <directionalLight position={[-3, 4, 6]} intensity={0.9} color="#cdd8ff" />
      <mesh position={[0, 8, -30]} material={sky}><planeGeometry args={[90, 30]} /></mesh>
      <mesh position={[9, 4.2, -29]} material={mats.sun}><circleGeometry args={[1.6, 40]} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.01, -8]} material={mats.grass} receiveShadow><planeGeometry args={[80, 60]} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.005, 1.4]} material={mats.road} receiveShadow><planeGeometry args={[60, 3]} /></mesh>
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0.03, -0.6]} material={mats.walk} receiveShadow><boxGeometry args={[60, 1.6, 0.06]} /></mesh>
      {Array.from({ length: 12 }).map((_, i) => (
        <mesh key={i} rotation={[-Math.PI / 2, 0, 0]} position={[-14 + i * 2.6, 0.012, 1.4]} material={mats.line}>
          <planeGeometry args={[1.2, 0.08]} />
        </mesh>
      ))}
      <House color="#e98f7a" roof="#7b3b33" w={2.4} h={2.2} position={[-3.6, 0, -4.2]} />
      <House color="#f3d27a" roof="#6e4a3a" w={2.6} h={2.6} position={[-0.6, 0, -4.8]} />
      <House color="#8fc1d9" roof="#3f4f6b" w={2.4} h={2.3} position={[2.4, 0, -4.3]} />
      <House color="#b9d68f" roof="#5a6b3a" w={2.2} h={2.0} position={[5.2, 0, -4.6]} />
      <Tree position={[-2.0, 0, -2.4]} />
      <Tree position={[1.0, 0, -2.7]} scale={0.9} />
      <Tree position={[3.9, 0, -2.3]} scale={1.1} />
    </group>
  );
};
