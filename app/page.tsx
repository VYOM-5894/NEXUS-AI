"use client";
import { useState, useEffect, FormEvent } from "react";
import dynamic from "next/dynamic";
import {
  Box,
  ChartColumn,
  Video,
  TriangleAlert,
  Layers,
  Users,
  Activity,
  LogOut,
  Sparkles,
  Settings,
  LayoutDashboard,
} from "lucide-react";
import { Zone, Data, demo, color, socket } from "@/types/live";
import Monitor from "@/components/Monitor";
const Twin = dynamic(() => import("@/components/Twin"), {
  ssr: false,
  loading: () => <div className="twin">Loading scene…</div>,
});
type User = { name: string; role: string };
const tabs = [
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
const empty: Data = { zones: [], events: [], sources: ["Browser"] };
async function api(
  path: string,
  body?: unknown,
  method = body ? "POST" : "GET",
) {
  const res = await fetch("/api/" + path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    const err = await res.json();
    throw Error(
      typeof err.detail === "string"
        ? err.detail
        : "Check fields. Username must be 3–40 letters, digits or _ . - and password at least 10 characters.",
    );
  }
  return res.json();
}
function Chart({ z }: { z: Zone }) {
  const a = z.hist.map((h) => h.people),
    max = Math.max(1, ...a);
  const pts = a
    .map(
      (v, i) =>
        (i * 500) / Math.max(1, a.length - 1) + "," + (106 - (v * 94) / max),
    )
    .join(" ");
  return (
    <section>
      <div className="row">
        <h2>Occupancy trend</h2>
        <small>
          Peak {Math.max(0, ...a)} · Next minute {z.forecast ?? "—"}
        </small>
      </div>
      {a.length > 0 ? (
        <>
          <svg
            viewBox="0 0 500 110"
            width="100%"
            role="img"
            aria-label="Recent occupancy"
          >
            <defs>
              <linearGradient id="fade" x2="0" y2="1">
                <stop stopColor="#47dfbf" stopOpacity=".3" />
                <stop offset="1" stopColor="#47dfbf" stopOpacity=".01" />
              </linearGradient>
            </defs>
            {[12, 43, 74, 105].map((y) => (
              <path
                key={y}
                d={"M0 " + y + "H500"}
                stroke="#26354a"
                strokeDasharray="4 4"
              />
            ))}
            <polygon points={"0,110 " + pts + " 500,110"} fill="url(#fade)" />
            <polyline
              points={pts}
              fill="none"
              stroke="#4ce4bc"
              strokeWidth="2"
            />
          </svg>
          <div className="row">
            <small>
              {new Date(z.hist[0].stamp * 1000).toLocaleTimeString()}
            </small>
            <small>
              {new Date(z.hist.at(-1)!.stamp * 1000).toLocaleTimeString()}
            </small>
          </div>
        </>
      ) : (
        <p>Waiting for samples</p>
      )}
    </section>
  );
}
function report(data: Data) {
  const rows = data.zones.flatMap((z) =>
    z.hist.map((h) =>
      [
        z.id,
        '"' + z.name.replace(/"/g, '""').replace(/^\s*[=+@-]/, "'") + '"',
        new Date(h.stamp * 1000).toISOString(),
        h.people,
        h.vehicles,
      ].join(","),
    ),
  );
  const a = document.createElement("a");
  a.href = URL.createObjectURL(
    new Blob([["camera,zone,utc,people,vehicles", ...rows].join("\n")], {
      type: "text/csv",
    }),
  );
  a.download = "nexus-" + data.zones[0]?.source + "-recent.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
}
export default function Home() {
  const [user, setUser] = useState<User | null>(null),
    [preview, show] = useState(false),
    [register, signup] = useState(false),
    [tab, go] = useState(0),
    [id, pick] = useState(""),
    [data, update] = useState<Data>(empty),
    [error, warn] = useState(""),
    [online, link] = useState(false),
    [users, list] = useState<User[]>([]),
    [answer, reply] = useState(""),
    [editing, edit] = useState<Zone | null>(null);
  useEffect(() => {
    api("me")
      .then(setUser)
      .catch(() =>
        warn("Start FastAPI and open port 8000 for live monitoring."),
      );
  }, []);
  useEffect(() => {
    if (preview) {
      const t = setInterval(() => update(demo(Date.now() / 1000)), 2000);
      return () => clearInterval(t);
    }
    if (!user) return;
    let quit = false,
      t = 0,
      ws: WebSocket;
    function connect() {
      ws = socket("state");
      ws.onmessage = (e) => {
        if (quit) return;
        link(true);
        update(JSON.parse(e.data));
      };
      ws.onclose = () => {
        if (!quit) {
          link(false);
          t = window.setTimeout(async () => {
            try {
              if (!(await api("me")) && !quit) {
                reply("");
                edit(null);
                list([]);
                pick("");
                link(false);
                setUser(null);
                update(empty);
                return;
              }
            } catch {}
            if (!quit) connect();
          }, 2500);
        }
      };
    }
    connect();
    return () => {
      quit = true;
      clearTimeout(t);
      ws.close();
    };
  }, [preview, user]);
  const admin = user?.role === "admin";
  useEffect(() => {
    if (admin && tab === 6)
      api("users")
        .then(list)
        .catch((e) => warn(e.message));
  }, [admin, tab]);
  async function act(fn: () => Promise<void>) {
    warn("");
    try {
      await fn();
    } catch (e) {
      warn(String(e));
    }
  }
  const logo = (
    <strong className="logo">
      <Box size={29} /> NEXUS <b>3D</b>
    </strong>
  );
  if (!user && !preview)
    return (
      <main className="login">
        <section>
          {logo}
          <h1>{register ? "Create account" : "Operations console"}</h1>
          <p>
            {register
              ? "The first account becomes administrator. Further accounts require approval."
              : "Sign in to monitor your facility."}
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              const body = Object.fromEntries(new FormData(e.currentTarget));
              act(async () => {
                setUser(await api("auth?register=" + register, body));
                go(0);
              });
            }}
          >
            <label>
              Username
              <input
                required
                name="name"
                minLength={3}
                autoComplete="username"
              />
            </label>
            <label>
              Password
              <input
                type="password"
                required
                minLength={10}
                name="password"
                autoComplete={register ? "new-password" : "current-password"}
              />
            </label>
            <button className="primary">
              {register ? "Register" : "Sign in"}
            </button>
          </form>
          {error && <p role="alert">{error}</p>}
          <button
            onClick={() => {
              signup(!register);
              warn("");
            }}
          >
            {register ? "Back to sign in" : "Create account"}
          </button>
          <button
            onClick={() => {
              show(true);
              update(demo(Date.now() / 1000));
              go(0);
              warn("");
            }}
          >
            Explore simulation →
          </button>
        </section>
      </main>
    );
  const { zones, events } = data,
    z = zones.find((x) => x.id === id) ?? zones[0],
    active = zones.filter((x) => x.state !== "Offline"),
    total = active.reduce((a, x) => a + x.people, 0),
    top = active.slice().sort((a, b) => b.people - a.people)[0],
    alerts = events.filter((x) => !x.acknowledged);
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget,
      v = Object.fromEntries(new FormData(form));
    act(async () => {
      pick(
        await api("zone?id=" + (editing?.id ?? ""), {
          ...v,
          warn: Number(v.warn),
          danger: Number(v.danger),
        }),
      );
      edit(null);
      form.reset();
      go(2);
    });
  }
  const zoneList = (
    <section>
      <div className="row">
        <h2>Monitoring zones</h2>
        <small>{zones.length} cameras</small>
      </div>
      {zones.map((x) => (
        <button
          className={"zone " + (x === z ? "selected" : "")}
          key={x.id}
          onClick={() => pick(x.id)}
        >
          <Video size={18} />
          <span>
            {x.name}
            <small style={{ color: color[x.state] }}>{x.state}</small>
          </span>
          <b>{x.state === "Offline" ? "—" : x.people}</b>
          <i
            style={{
              background: color[x.state],
              width: Math.min(100, (100 * x.people) / x.danger) + "%",
            }}
          />
        </button>
      ))}
      {admin && (
        <button
          onClick={() => {
            edit(null);
            go(6);
          }}
        >
          ＋ Add camera
        </button>
      )}
    </section>
  );
  const incidents = (
    <section>
      <div className="row">
        <h2>Incident log</h2>
        <small>{alerts.length} open</small>
      </div>
      {!events.length && <p>No incidents recorded</p>}
      {events.slice(0, tab === 0 ? 3 : 200).map((a) => (
        <article key={a.id}>
          <TriangleAlert
            size={17}
            color={a.reason.includes("Critical") ? "#ff737c" : "#ffbd66"}
          />
          <span>
            {a.name} · {a.reason}
            <small>
              {new Date(a.stamp * 1000).toLocaleString()} · {a.id}
            </small>
          </span>
          {a.acknowledged ? (
            <small>Reviewed</small>
          ) : (
            !preview && (
              <button onClick={() => act(() => api("ack?id=" + a.id, {}))}>
                Review
              </button>
            )
          )}
        </article>
      ))}
    </section>
  );
  return (
    <>
      <header>
        {logo}
        <nav>
          {tabs.map((t, i) => {
            const Icon = icons[i];
            return i === 6 && !admin ? null : (
              <button
                key={t}
                onClick={() => {
                  go(i);
                  warn("");
                }}
                className={tab === i ? "current" : ""}
              >
                <Icon size={16} />
                {t}
              </button>
            );
          })}
        </nav>
        <button
          onClick={() =>
            act(async () => {
              if (user) await api("logout", {});
              setUser(null);
              show(false);
              update(empty);
              link(false);
              reply("");
              edit(null);
              pick("");
              list([]);
              signup(false);
            })
          }
        >
          {preview ? "Exit" : user?.name} <LogOut size={16} />
        </button>
      </header>
      <main>
        <div className="row title">
          <div>
            <small className="eyebrow">FACILITY INTELLIGENCE</small>
            <h1>{tab === 0 ? "Operations overview" : tabs[tab]}</h1>
          </div>
          <span className="badge">
            {preview
              ? "◉ Simulation"
              : online
                ? "● Connected"
                : "○ Disconnected · stale data"}
          </span>
        </div>
        {error && <p role="alert">{error}</p>}
        {tab === 0 && (
          <div className="stats">
            {(
              [
                ["People detected", active.length ? total : "—", Users],
                ["Busiest zone", top?.name ?? "—", Activity],
                ["Online cameras", active.length + " / " + zones.length, Video],
                ["Open alerts", alerts.length, TriangleAlert],
              ] as const
            ).map(([label, value, Icon]) => (
              <section key={String(label)}>
                <Icon size={19} />
                <small>{String(label)}</small>
                <strong>{String(value)}</strong>
              </section>
            ))}
          </div>
        )}
        {!zones.length && tab !== 6 && (
          <section>
            <h2>No cameras connected</h2>
            {admin ? (
              <button className="primary" onClick={() => go(6)}>
                Add first camera
              </button>
            ) : (
              <p>Ask an administrator to add a camera.</p>
            )}
          </section>
        )}
        {z && tab <= 2 && (
          <div className={"grid " + (tab === 1 ? "large" : "")}>
            {tab === 2 && !preview ? (
              <Monitor key={z.id + z.source} zone={z} />
            ) : (
              <section>
                <div className="row">
                  <h2>Digital twin</h2>
                  <small style={{ color: color[z.state] }}>
                    {z.name} · {z.state}
                  </small>
                </div>
                <Twin zones={zones} selected={z.id} pick={pick} />
                <small>
                  Schematic layout · Image coordinates · Up to 500 markers per
                  class
                </small>
                {tab === 2 && <p>Sign in to connect a real video source.</p>}
              </section>
            )}
            {zoneList}
          </div>
        )}
        {z && tab === 0 && (
          <div className="grid">
            <Chart z={z} />
            {incidents}
          </div>
        )}
        {z && tab === 3 && (
          <>
            <div className="row">
              <h2>{z.name} · Latest 180 samples</h2>
              {!preview && (
                <button onClick={() => location.assign("/api/report?days=7")}>
                  Last 7 days ↓ CSV
                </button>
              )}
              <button onClick={() => report(data)}>Recent samples ↓ CSV</button>
            </div>
            <div className="grid">
              <Chart z={z} />
              {zoneList}
              <section>
                <h2>Footfall heatmap</h2>
                <div className="heat">
                  {z.heat.map((v, i) => (
                    <div
                      key={i}
                      title={v + " observations"}
                      style={{
                        background:
                          "hsl(" +
                          (175 - (160 * v) / Math.max(1, ...z.heat)) +
                          " 80% 58% / " +
                          (0.08 + (0.92 * v) / Math.max(1, ...z.heat)) +
                          ")",
                      }}
                    />
                  ))}
                </div>
                <small>
                  Image plane · Teal to orange indicates more observations
                </small>
              </section>
              <section>
                <h2>Zone profile</h2>
                <p>
                  High above {z.warn} · Critical above {z.danger}
                </p>
                <p>
                  {z.entries} downward · {z.exits} upward crossings
                </p>
                <p>
                  Forecast uses a linear trend over the last two minutes after
                  six samples.
                </p>
              </section>
            </div>
          </>
        )}
        {tab === 4 && incidents}
        {tab === 5 && (
          <section>
            <h2>Ask NEXUS</h2>
            <p>Query counts, camera health, alerts, forecasts or procedures.</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                const q = String(new FormData(e.currentTarget).get("q"));
                act(async () =>
                  reply(
                    preview
                      ? "Simulation · " +
                          total +
                          " people across " +
                          active.length +
                          " cameras. Busiest zone: " +
                          top?.name +
                          ". " +
                          alerts.length +
                          " open alerts."
                      : (await api("ask", { q })).answer,
                  ),
                );
              }}
            >
              <input name="q" placeholder="Which zone is busiest?" required />
              <button className="primary">Ask</button>
            </form>
            <p className="answer">{answer}</p>
          </section>
        )}
        {tab === 6 && admin && (
          <div className="grid">
            <section>
              <h2>{editing ? "Edit camera" : "Add camera"}</h2>
              <form key={editing?.id ?? "new"} onSubmit={save}>
                <label>
                  Location
                  <input
                    name="name"
                    required
                    defaultValue={editing?.name}
                    placeholder="Main Gate"
                  />
                </label>
                <label>
                  Source
                  <select name="source" defaultValue={editing?.source}>
                    {data.sources.map((x) => (
                      <option key={x} value={x}>
                        {x === "Browser" ? "Webcam or local video" : x}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  High above
                  <input
                    name="warn"
                    type="number"
                    min={0}
                    required
                    defaultValue={editing?.warn ?? 100}
                  />
                </label>
                <label>
                  Critical above
                  <input
                    name="danger"
                    type="number"
                    required
                    defaultValue={editing?.danger ?? 200}
                  />
                </label>
                <button className="primary">Save camera</button>
              </form>
              {editing && <button onClick={() => edit(null)}>Cancel</button>}
              {zones.map((x) => (
                <article key={x.id}>
                  <span>
                    {x.name}
                    <small>{x.id}</small>
                  </span>
                  <button onClick={() => edit(x)}>Edit</button>
                  <button
                    onClick={() => {
                      if (confirm("Remove " + x.name + "?"))
                        act(() => api("zone?id=" + x.id, undefined, "DELETE"));
                    }}
                  >
                    Remove
                  </button>
                </article>
              ))}
            </section>
            <section>
              <h2>Access management</h2>
              {users.map((u) => (
                <article key={u.name}>
                  <span>{u.name}</span>
                  <select
                    disabled={u.name === user?.name}
                    value={u.role}
                    onChange={(e) =>
                      act(async () => {
                        await api(
                          "role?name=" + u.name + "&role=" + e.target.value,
                          {},
                        );
                        list(await api("users"));
                      })
                    }
                  >
                    {["pending", "operator", "admin"].map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                </article>
              ))}
              <h2>Facility knowledge</h2>
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  act(async () => {
                    await api("docs", Object.fromEntries(new FormData(form)));
                    form.reset();
                    warn("Document indexed");
                  });
                }}
              >
                <input name="title" required placeholder="Document title" />
                <textarea
                  name="body"
                  required
                  placeholder="Paste procedure text"
                />
                <button>Index document</button>
              </form>
            </section>
          </div>
        )}
        <footer>
          Counts sum camera views and may include duplicates. Thresholds are
          configurable demo values.
        </footer>
      </main>
    </>
  );
}
