import { Zone } from "@/types/live";
export default function SessionMetrics({ zone: z }: { zone: Zone }) {
  const s = z.session;
  return (
    <div className="session">
      {z.state !== "Offline" && (
        <>
          <div className="row">
            <b>
              {z.people} estimated · {z.observed ?? z.people} tracked
            </b>
            <small>
              Mean confidence {z.confidence == null ? "—" : z.confidence + "%"}
            </small>
          </div>
          <progress max={z.danger} value={z.people} />
          <small>
            {Math.round((z.people * 100) / z.danger)}% of critical threshold ·
            Confidence excludes held boxes
          </small>
        </>
      )}
      {s && (
        <>
          <h3>{z.state === "Offline" ? "Last session" : "Session so far"}</h3>
          <div className="numbers">
            {[
              ["Peak", s.peak],
              ["Average", s.average],
              ["High episodes", s.episodes],
              ["Frames", s.samples],
            ].map(([name, value]) => (
              <div key={name}>
                <small>{name}</small>
                <b>{value}</b>
              </div>
            ))}
          </div>
        </>
      )}
      {z.densityModel && (
        <details>
          <summary>
            CSRNet density map · {z.densityModel.estimate} estimated
          </summary>
          <div className="heat">
            {z.densityModel.heat.map((n, i) => (
              <div
                key={i}
                style={{
                  background:
                    "hsl(" +
                    (190 - 1.8 * n) +
                    " 85% 52% / " +
                    (0.1 + 0.009 * n) +
                    ")",
                }}
              />
            ))}
          </div>
          <small>
            Independent estimate for dense scenes. Large screens and stage
            lights can distort it. Excluded from alerts.
          </small>
        </details>
      )}
    </div>
  );
}
