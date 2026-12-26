"use client";
import { Canvas, useThree, useFrame } from "@react-three/fiber";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { InstancedMesh, Object3D } from "three";
import { Zone, color } from "@/types/live";

function Navigation() {
  const { camera, gl } = useThree();
  useEffect(() => {
    const controls = new OrbitControls(camera, gl.domElement);
    controls.maxPolarAngle = 1.49;
    controls.minDistance = 4;
    controls.maxDistance = 45;
    return () => controls.dispose();
  }, [camera, gl]);
  return null;
}
function Markers({ z, car = false }: { z: Zone; car?: boolean }) {
  const mesh = useRef<InstancedMesh>(null);
  const count = Math.min(
    500,
    z.source === "Simulation"
      ? car
        ? z.vehicles
        : z.people
      : z.items.filter(
          (d) => (d.kind === "person") !== car && d.floorPoint !== null,
        ).length,
  );
  useLayoutEffect(() => {
    const node = mesh.current!;
    const dummy = new Object3D();
    const list = z.items.filter(
      (d) => (d.kind === "person") !== car && d.floorPoint !== null,
    );
    for (let i = 0; i < count; i++) {
      const box = list[i]?.box;
      const x = box ? (box[0] + box[2]) / 2 : ((i + 1) * 0.618) % 1;
      const y = box ? box[3] : ((i + 1) * (car ? 0.373 : 0.2173)) % 1;
      const [px, py] = list[i]?.floorPoint ?? [x, y];
      dummy.position.set((px - 0.5) * 5, 0.25, (py - 0.5) * 3.5);
      dummy.updateMatrix();
      node.setMatrixAt(i, dummy.matrix);
    }
    node.instanceMatrix.needsUpdate = true;
  }, [z, count, car]);
  return (
    <instancedMesh
      ref={mesh}
      args={[undefined, undefined, count]}
      frustumCulled={false}
    >
      {car ? (
        <boxGeometry args={[0.42, 0.19, 0.23]} />
      ) : (
        <capsuleGeometry args={[0.049, 0.14, 3, 6]} />
      )}
      <meshStandardMaterial
        color={car ? "#e5eeff" : color[z.state]}
        emissive={car ? "#424866" : color[z.state]}
        emissiveIntensity={0.44}
      />
    </instancedMesh>
  );
}
function Pin({ active }: { active: boolean }) {
  const pin = useRef<Object3D>(null);
  useFrame(({ clock }) => {
    if (pin.current)
      pin.current.position.y = active
        ? 1.7 + Math.sin(clock.elapsedTime * 3) * 0.1
        : 1.4;
  });
  return (
    <group ref={pin} position={[-2.5, 1.4, -1.8]}>
      <mesh rotation={[0, 0, Math.PI]}>
        <coneGeometry args={[0.15, 0.36, 4]} />
        <meshBasicMaterial color={active ? "white" : "#7791af"} />
      </mesh>
    </group>
  );
}
export default function Twin({
  zones,
  selected,
  pick,
}: {
  zones: Zone[];
  selected: string;
  pick: (x: string) => void;
}) {
  const [reset, set] = useState(0);
  const buildings = Array.from(new Set(zones.map((z) => z.building)));
  const layout = buildings.map((name) => {
    const rooms = zones.filter((z) => z.building === name);
    const floors = Array.from(new Set(rooms.map((x) => x.floor))).sort(
      (a, b) => a - b,
    );
    return {
      rooms,
      floors,
      width: Math.max(
        ...floors.map((f) => rooms.filter((z) => z.floor === f).length),
      ),
    };
  });
  const cols = Math.max(
    1,
    buildings.length,
    ...layout.map((b) => Math.max(b.width, b.floors.length * 0.65)),
  );
  const rows = buildings.length;
  return (
    <div className="twin">
      <Canvas
        key={reset + "-" + cols}
        camera={{ position: [cols * 3.4, cols * 6, cols * 6.3], fov: 42 }}
        fallback={<p>WebGL unavailable. Use the zone list.</p>}
      >
        <ambientLight intensity={1.35} />
        <directionalLight position={[-5, 9, 3]} intensity={2} />
        <gridHelper args={[64, 64, "#214058", "#14293c"]} />
        <Navigation />
        {zones.map((z) => {
          const b = buildings.indexOf(z.building),
            group = layout[b];
          const i = group.rooms.filter((x) => x.floor === z.floor).indexOf(z);
          const y = group.floors.indexOf(z.floor) * 2.4;
          const active = z.id === selected,
            c = color[z.state];
          return (
            <group
              key={z.id}
              position={[
                (i - (group.width - 1) / 2) * 6.15,
                y,
                (b - (rows - 1) / 2) * 5.4,
              ]}
              onClick={(e) => {
                e.stopPropagation();
                pick(z.id);
              }}
            >
              {[-1, 1].map((s) => (
                <mesh key={"pillar" + s} position={[s * 2.88, 1.16, -2.1]}>
                  <boxGeometry args={[0.105, 2.32, 0.105]} />
                  <meshStandardMaterial color="#50667e" />
                </mesh>
              ))}
              <mesh position={[0, 0.04, 0]}>
                <boxGeometry args={[6, 0.15, 4.45]} />
                <meshStandardMaterial color={active ? "#25415c" : "#182b41"} />
              </mesh>
              {[-1, 1].map((n) => (
                <group key={n}>
                  <mesh position={[0, 0.42, n * 2.2]}>
                    <boxGeometry args={[6, 0.72, 0.06]} />
                    <meshStandardMaterial
                      transparent
                      opacity={active ? 0.3 : 0.15}
                      color={c}
                    />
                  </mesh>
                  <mesh position={[n * 2.97, 0.42, 0]}>
                    <boxGeometry args={[0.06, 0.72, 4.45]} />
                    <meshStandardMaterial
                      transparent
                      opacity={active ? 0.3 : 0.15}
                      color={c}
                    />
                  </mesh>
                  <mesh position={[0, 0.8, n * 2.2]}>
                    <boxGeometry args={[6, 0.025, 0.025]} />
                    <meshBasicMaterial color={c} />
                  </mesh>
                  <mesh position={[n * 2.97, 0.8, 0]}>
                    <boxGeometry args={[0.025, 0.025, 4.45]} />
                    <meshBasicMaterial color={c} />
                  </mesh>
                </group>
              ))}
              <Pin active={active} />
              <Markers z={z} />
              <Markers z={z} car />
            </group>
          );
        })}
      </Canvas>
      <button className="reset" onClick={() => set(reset + 1)}>
        Reset view
      </button>
      <small className="hint">
        Drag to orbit · Scroll to zoom · Select a room
      </small>
    </div>
  );
}
