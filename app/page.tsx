"use client";
import { useState, useEffect, FormEvent } from "react";
import dynamic from "next/dynamic";
import {
  Box,
  Video,
  TriangleAlert,
  Users,
  Activity,
  LogOut,
} from "lucide-react";
import { Zone, Data, demo, color, socket } from "@/types/live";
import { Navigation, tabs } from "@/components/Navigation";
import SessionMetrics from "@/components/SessionMetrics";
import Monitor from "@/components/Monitor";
const Twin = dynamic(() => import("@/components/Twin"), {
  ssr: false,
  loading: () => <div className="twin">Loading scene…</div>,
});
type User = { name: string; role: string };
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
    const err = await res
      .json()
      .catch(() => ({ detail: "Service unavailable. Please retry." }));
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
    [messages, reply] = useState<
      { question: string; answer: string; tool: string }[]
    >([]),
    [busy, setBusy] = useState(false),
    [building, setBuilding] = useState(""),
    [floor, setFloor] = useState(""),
    [hours, period] = useState(0),
    [archive, loadArchive] = useState<{
      key: string;
      peakHour: number | null;
      utilization: number | null;
      heat: number[];
      hist: Zone["hist"];
    } | null>(null),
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
                reply([]);
                edit(null);
                list([]);
                pick("");
                link(false);
                setUser(null);
                period(0);
                loadArchive(null);
                setBuilding("");
                setFloor("");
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
  const buildings = Array.from(new Set(data.zones.map((x) => x.building)));
  const site = buildings.includes(building) ? building : "";
  const rooms = data.zones.filter((x) => !site || x.building === site);
  const floors = Array.from(new Set(rooms.map((x) => String(x.floor)))).sort(
    (a, b) => Number(a) - Number(b),
  );
  const level = floors.includes(floor) ? floor : "";
  const zones = rooms.filter((x) => !level || String(x.floor) === level);
  const key = (zones.find((x) => x.id === id) ?? zones[0])?.id;
  useEffect(() => {
    if (!key || !hours || preview || tab !== 3) return;
    let cancelled = false;
    api("history/" + key + "?hours=" + hours)
      .then((x) => {
        if (!cancelled) loadArchive({ ...x, key: key + "-" + hours });
      })
      .catch((e) => {
        if (!cancelled) warn(String(e));
      });
    return () => {
      cancelled = true;
    };
  }, [key, hours, preview, tab]);
  if (!user && !preview)
    return (
      <main className="login">
        <div className="hero">
          <small>01 / SPATIAL INTELLIGENCE</small>
          <h1>
            NEXUS<span>3D</span>
          </h1>
          <svg viewBox="0 0 540 340" aria-hidden="true">
            {Array.from({ length: 13 }, (_, i) => (
              <g key={i} transform={"translate(0 " + i * 11 + ")"}>
                <path
                  d="M35 98 270 5 505 98 270 191Z"
                  stroke="#86c9ed"
                  fill="#0b2133"
                  fillOpacity=".53"
                />
                {Array.from({ length: 12 }, (_, j) => (
                  <path
                    key={j}
                    d={
                      "M" + (35 + j * 19.6) + " " + (98 - j * 7.75) + "l235 93"
                    }
                    stroke="#a2eaff"
                    opacity=".18"
                  />
                ))}
              </g>
            ))}
          </svg>
          <p>Real-time crowd monitoring and digital twins</p>
        </div>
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
  const events =
      site || level
        ? data.events.filter((a) => zones.some((x) => x.id === a.zone))
        : data.events,
    z = zones.find((x) => x.id === id) ?? zones[0],
    active = zones.filter((x) => x.state !== "Offline"),
    total = active.reduce((a, x) => a + x.people, 0),
    top = active.slice().sort((a, b) => b.people - a.people)[0],
    alerts = events.filter((x) => !x.acknowledged);
  const chart = !hours
    ? z
    : archive?.key === key + "-" + hours
      ? { ...z, ...archive }
      : { ...z, hist: [], heat: Array(96).fill(0) };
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
      setBuilding("");
      setFloor("");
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
            {x.name}{" "}
            <small>
              {x.building} · Floor {x.floor}
            </small>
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
            color={a.severity === "Critical" ? "#ff737c" : "#ffbd66"}
          />
          <span>
            {a.name} · {a.reason}
            <small>
              {new Date(a.stamp * 1000).toLocaleString()} · {a.id} · {a.zone} ·{" "}
              {a.severity}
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
        <Navigation
          tab={tab}
          navigate={(i) => {
            go(i);
            warn("");
          }}
          open={alerts.length}
          admin={admin}
        />
        <button
          onClick={() =>
            act(async () => {
              if (user) await api("logout", {});
              setUser(null);
              show(false);
              setBuilding("");
              setFloor("");
              period(0);
              loadArchive(null);
              update(empty);
              link(false);
              reply([]);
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
        {tab === 3 && hours > 0 && archive?.key !== key + "-" + hours && (
          <p role="status">Loading history…</p>
        )}
        {data.zones.length > 0 && tab < 5 && (
          <div className="filters">
            <label>
              Building{" "}
              <select
                value={site}
                onChange={(e) => {
                  setBuilding(e.target.value);
                  setFloor("");
                }}
              >
                <option value="">All buildings</option>
                {buildings.map((b) => (
                  <option key={b}>{b}</option>
                ))}
              </select>
            </label>
            <label>
              Level{" "}
              <select value={level} onChange={(e) => setFloor(e.target.value)}>
                <option value="">All floors</option>
                {floors.map((f) => (
                  <option key={f} value={f}>
                    Floor {f}
                  </option>
                ))}
              </select>
            </label>
            {z && (
              <small>
                {z.name} · {z.area} m² · {z.density ?? "—"} people/m²
              </small>
            )}
          </div>
        )}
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
              <Monitor admin={admin} key={z.id + z.source} zone={z} />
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
                  {z.corners?.length
                    ? "Mapped floor · points outside hidden"
                    : "Schematic layout · Image coordinates"}{" "}
                  · Up to 500 markers per class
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
              <h2>
                {z.name} · {hours ? "Peak per interval" : "Latest 180 samples"}
              </h2>
              {!preview && (
                <select
                  aria-label="History range"
                  value={hours}
                  onChange={(e) => period(+e.target.value)}
                >
                  <option value="0">Recent</option>
                  <option value="1">Last hour</option>
                  <option value="24">Last day</option>
                  <option value="168">Last week</option>
                </select>
              )}
              {!preview && (
                <a className="button" href="/api/report?days=7" download>
                  Last 7 days ↓ CSV
                </a>
              )}
              {!preview && (
                <>
                  <a className="button" href="/api/report.pdf?days=7" download>
                    Weekly PDF
                  </a>
                  <a
                    className="button"
                    href="/api/report.pdf?days=7&ai=true"
                    download
                  >
                    AI briefing PDF
                  </a>
                </>
              )}
              <button onClick={() => report(data)}>Recent samples ↓ CSV</button>
            </div>
            <div className="grid">
              <Chart z={chart} />
              {zoneList}
              <section>
                <h2>Footfall heatmap</h2>
                <div className="heat">
                  {chart.heat.map((v, i) => (
                    <div
                      key={i}
                      title={v + " observations"}
                      style={{
                        background:
                          "hsl(" +
                          (175 - (160 * v) / Math.max(1, ...chart.heat)) +
                          " 80% 58% / " +
                          (0.08 + (0.92 * v) / Math.max(1, ...chart.heat)) +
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
                <SessionMetrics zone={z} />
                {hours > 0 &&
                  archive?.key === key + "-" + hours &&
                  archive.peakHour != null && (
                    <>
                      <p>
                        Highest hourly average ·{" "}
                        {new Date(archive.peakHour * 1000).toLocaleString()}
                      </p>
                      <p>
                        Mean occupancy · {archive.utilization}% of critical
                        threshold
                      </p>
                    </>
                  )}
                <p>
                  {z.building} · Floor {z.floor} · {z.area} m²
                </p>
                {z.projected && (
                  <p style={{ color: color[z.projected] }}>
                    Projected in 60 seconds · {z.projected} ({z.forecast}{" "}
                    people)
                  </p>
                )}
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
          <section className="chat">
            <div className="row">
              <h2>NEXUS AI</h2>
              <button disabled={busy} onClick={() => reply([])}>
                Clear chat
              </button>
            </div>
            {!messages.length && (
              <div className="intro">
                <span>✳</span>
                <h2>What would you like to know?</h2>
                <p>
                  {preview
                    ? "Simulation shows a sample facility summary. Sign in for general questions."
                    : "Ask about the facility, learn a concept, or work through a problem."}
                </p>
              </div>
            )}
            {messages.map((m, i) => (
              <div className="exchange" key={i}>
                <div>{m.question}</div>
                <small>NEXUS / {m.tool.replaceAll("_", " ")}</small>
                <p className="answer">{m.answer}</p>
              </div>
            ))}
            {busy && <p role="status">Thinking…</p>}
            <form
              id="ask"
              onSubmit={(e) => {
                e.preventDefault();
                if (busy) return;
                const form = e.currentTarget;
                const question = String(new FormData(form).get("q")).trim();
                if (!question) return;
                setBusy(true);
                act(async () => {
                  try {
                    const result = preview
                      ? {
                          answer:
                            "Simulation · " +
                            total +
                            " people across " +
                            active.length +
                            " cameras. Busiest zone: " +
                            top?.name +
                            ". " +
                            alerts.length +
                            " open alerts.",
                          tool: "demo",
                        }
                      : await api("ask", {
                          q: question,
                          history: messages.slice(-4).map((m) => ({
                            question: m.question,
                            answer: m.answer.slice(0, 1600),
                          })),
                        });
                    reply((prev) => [...prev, { question, ...result }]);
                    form.reset();
                  } finally {
                    setBusy(false);
                  }
                });
              }}
            >
              <input
                name="q"
                maxLength={600}
                placeholder="Ask NEXUS anything…"
                required
                autoComplete="off"
              />
              <button disabled={busy} className="primary">
                Ask
              </button>
            </form>
            <div className="prompts">
              {[
                "Daily brief",
                "Which zone is busiest?",
                "Explain computer vision",
              ].map((t) => (
                <button
                  key={t}
                  disabled={busy}
                  onClick={() => {
                    const form =
                      document.querySelector<HTMLFormElement>("#ask")!;
                    form.querySelector("input")!.value = t;
                    form.requestSubmit();
                  }}
                >
                  {t}
                </button>
              ))}
            </div>
          </section>
        )}
        {tab === 6 && admin && (
          <div className="grid">
            <section>
              <h2>{editing ? "Edit camera" : "Add camera"}</h2>
              <form key={editing?.id ?? "new"} onSubmit={save}>
                <label>
                  Building
                  <input
                    required
                    name="building"
                    maxLength={60}
                    defaultValue={editing?.building ?? "Main"}
                  />
                </label>
                <label>
                  Floor
                  <input
                    name="floor"
                    type="number"
                    min="-20"
                    max="300"
                    defaultValue={editing?.floor ?? 0}
                    required
                  />
                </label>
                <label>
                  Area (m²)
                  <input
                    name="area"
                    type="number"
                    min=".01"
                    step=".01"
                    defaultValue={editing?.area ?? 100}
                    required
                  />
                </label>
                <label>
                  {" "}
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
                <label>
                  Load a text or Markdown file
                  <input
                    type="file"
                    accept=".txt,.md"
                    onChange={(e) => {
                      const f = e.target.files?.[0],
                        form = e.currentTarget.form;
                      if (f && form)
                        act(async () => {
                          if (f.size > 120000)
                            throw Error("Maximum 30,000 characters");
                          const text = await f.text();
                          if (text.length > 30000)
                            throw Error("Maximum 30,000 characters");
                          form.querySelector("textarea")!.value = text;
                          const title =
                            form.querySelector<HTMLInputElement>(
                              "input[name=title]",
                            )!;
                          if (!title.value) title.value = f.name;
                        });
                    }}
                  />
                </label>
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
