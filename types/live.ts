export type Detection = {
  kind: string;
  held?: boolean;
  floorPoint?: number[] | null;
  confidence: number;
  box: number[];
  id: number;
};
export type Zone = {
  id: string;
  name: string;
  source: string;
  building: string;
  floor: number;
  area: number;
  density: number | null;
  projected: string | null;
  warn: number;
  danger: number;
  state: string;
  people: number;
  vehicles: number;
  items: Detection[];
  heat: number[];
  hist: { people: number; vehicles: number; stamp: number }[];
  entries: number;
  exits: number;
  forecast: number | null;
  stamp?: number;
  recording?: boolean;
  observed?: number;
  confidence?: number | null;
  corners?: number[][];
  session?: {
    peak: number;
    average: number;
    episodes: number;
    samples: number;
  };
  densityModel?: { estimate: number; heat: number[] };
};
export type Data = {
  zones: Zone[];
  events: {
    name: string;
    reason: string;
    id: string;
    stamp: number;
    acknowledged: number;
    zone: string;
    severity: string;
  }[];
  sources: string[];
};
export const color: Record<string, string> = {
  Normal: "#4ce4bc",
  High: "#ffbd66",
  Critical: "#ff737c",
  Offline: "#7b8da6",
};
export const socket = (key: string) =>
  new WebSocket(
    (location.protocol === "https:" ? "wss" : "ws") +
      "://" +
      location.host +
      "/ws/" +
      key,
  );
export function demo(now: number): Data {
  const zones = ["Main Gate", "Parking", "Food Court", "Parking Exit"].map(
    (name, i) => {
      const base = [147, 83, 211, 119][i],
        hist = Array.from({ length: 60 }, (_, j) => {
          const t = Math.floor(now / 5) - 59 + j;
          return {
            stamp: t * 5,
            vehicles: [1, 15, 0, 6][i],
            people: Math.round(
              base + 7 * Math.cos(t * 0.44 + i) + 3 * Math.sin(t * 1.8),
            ),
          };
        });
      const { people, vehicles } = hist[59];
      return {
        id: "CAM-0" + (i + 1),
        name,
        people,
        vehicles,
        source: "Simulation",
        building: i % 2 ? "West" : "East",
        floor: i > 1 ? 1 : 0,
        area: 200,
        density: people / 200,
        projected: null,
        warn: 100,
        danger: 200,
        state: people > 200 ? "Critical" : people > 100 ? "High" : "Normal",
        items: [],
        hist,
        entries: base + 14,
        exits: 14,
        forecast: people + 4,
        heat: Array.from({ length: 96 }, (_, j) =>
          Math.round(
            30 *
              Math.exp(
                -(((j % 12) - 4 - i) ** 2 + (Math.floor(j / 12) - 4) ** 2) / 8,
              ),
          ),
        ),
      };
    },
  );
  return {
    zones,
    sources: [],
    events: [2, 0, 3].map((i) => ({
      id: String(i),
      name: zones[i].name,
      reason: zones[i].state + " density",
      acknowledged: 0,
      zone: zones[i].id,
      severity: zones[i].state,
      stamp: Math.floor(now / 600) * 600 - 40 * i,
    })),
  };
}
