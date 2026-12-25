import {
  LayoutDashboard,
  Layers,
  Video,
  ChartColumn,
  TriangleAlert,
  Sparkles,
  Settings,
} from "lucide-react";
export const tabs = [
  "Overview",
  "Digital twin",
  "Cameras",
  "Analytics",
  "Alerts",
  "Assistant",
  "Settings",
];
const icons = [
  LayoutDashboard,
  Layers,
  Video,
  ChartColumn,
  TriangleAlert,
  Sparkles,
  Settings,
];

export function Navigation({
  tab,
  navigate,
  admin,
  open,
}: {
  tab: number;
  navigate: (i: number) => void;
  admin: boolean;
  open: number;
}) {
  return (
    <nav aria-label="Primary" className="overscroll-contain">
      {tabs.map((t, i) => {
        const Icon = icons[i];
        return i === 6 && !admin ? null : (
          <button
            aria-current={tab === i ? "page" : undefined}
            key={t}
            aria-label={t}
            onClick={() => {
              navigate(i);
            }}
            className={tab === i ? "current" : ""}
          >
            <Icon size={16} />
            {t}
            {i === 4 && open > 0 && <span className="nav-count">{open}</span>}
          </button>
        );
      })}
    </nav>
  );
}
