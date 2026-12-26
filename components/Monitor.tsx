import { useEffect, useRef, useState } from "react";
import { Zone, Detection, socket } from "@/types/live";

function overlay(
  canvas: HTMLCanvasElement,
  source: CanvasImageSource,
  items: Detection[],
) {
  const ctx = canvas.getContext("2d")!,
    w = canvas.width,
    h = canvas.height;
  ctx.drawImage(source, 0, 0, w, h);
  ctx.strokeStyle = "#ffffff80";
  ctx.strokeRect(0, h / 2, w, 1);
  ctx.font = "bold 14px Arial";
  items.forEach(({ box: [x, y, r, b], id, kind, confidence, held }) => {
    ctx.strokeStyle = ctx.fillStyle = kind === "person" ? "#4ce4bc" : "#ffbd66";
    ctx.setLineDash(held ? [5, 4] : []);
    ctx.lineWidth = 2;
    ctx.strokeRect(x * w, y * h, (r - x) * w, (b - y) * h);
    ctx.setLineDash([]);
    if (items.length > 20 && kind === "person") return;
    const label = held
      ? "Tracking #" + id
      : kind + " #" + id + " " + Math.round(confidence * 100) + "%";
    ctx.fillRect(
      x * w,
      Math.max(0, y * h - 20),
      ctx.measureText(label).width + 8,
      20,
    );
    ctx.fillStyle = "#061522";
    ctx.fillText(label, x * w + 4, Math.max(15, y * h - 5));
  });
}

export default function Monitor({ zone: z }: { zone: Zone }) {
  const canvas = useRef<HTMLCanvasElement>(null),
    cleanup = useRef<() => void>(() => {});
  const [status, set] = useState(""),
    [fps, rate] = useState(5);
  useEffect(() => () => cleanup.current(), []);
  useEffect(() => {
    if (status === "Streaming" || !z.stamp) return;
    const img = new Image();
    img.onload = () => {
      const el = canvas.current;
      if (el) {
        el.height = (el.width * img.height) / img.width;
        overlay(el, img, z.items);
      }
    };
    img.src = "/api/frame/" + z.id + "?t=" + z.stamp;
    return () => {
      img.onload = null;
    };
  }, [z, status]);
  async function start(file?: File) {
    cleanup.current();
    const video = document.createElement("video"),
      raw = document.createElement("canvas");
    video.playsInline = true;
    video.muted = true;
    let cancelled = false,
      timer = 0,
      ws: WebSocket | undefined,
      stream: MediaStream | undefined;
    const stop = () => {
      cancelled = true;
      clearTimeout(timer);
      ws?.close();
      stream?.getTracks().forEach((t) => t.stop());
      video.pause();
      if (file) URL.revokeObjectURL(video.src);
    };
    cleanup.current = stop;
    set("Connecting");
    try {
      if (file) video.src = URL.createObjectURL(file);
      else {
        stream = await navigator.mediaDevices.getUserMedia({ video: true });
        if (cancelled) {
          stop();
          return;
        }
        video.srcObject = stream;
      }
      await video.play();
      if (cancelled) return;
      const el = canvas.current!;
      el.width = raw.width = Math.round(
        video.videoWidth *
          Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight)),
      );
      el.height = raw.height = Math.round(
        (raw.width * video.videoHeight) / video.videoWidth,
      );

      ws = socket(z.id);
      function send() {
        if (cancelled) return;
        raw.getContext("2d")!.drawImage(video, 0, 0, raw.width, raw.height);
        raw.toBlob(
          (blob) => {
            if (blob && ws?.readyState === 1) ws.send(blob);
          },
          "image/jpeg",
          0.84,
        );
      }
      ws.onopen = () => {
        set("Streaming");
        send();
      };
      ws.onmessage = (e) => {
        overlay(el, raw, JSON.parse(e.data));
        timer = window.setTimeout(send, 1000 / fps);
      };
      ws.onclose = () => {
        if (!cancelled) {
          stop();
          set("Feed closed. Check camera availability and sign-in.");
        }
      };
      video.onended = () => {
        stop();
        set("Video complete");
      };
    } catch (e) {
      if (!cancelled) {
        stop();
        set(String(e));
      }
    }
  }
  return (
    <section>
      <h2>{z.name} · Video</h2>
      {z.source === "Browser" && (
        <div className="row">
          {z.recording ? (
            <button
              onClick={async () => {
                try {
                  const r = await fetch("/api/recording/" + z.id, {
                    method: "DELETE",
                  });
                  if (!r.ok) throw Error("Stop failed");
                  set("Recording stopped");
                } catch (e) {
                  set(String(e));
                }
              }}
            >
              Stop recording playback
            </button>
          ) : ["Streaming", "Connecting"].includes(status) ? (
            <button
              onClick={() => {
                cleanup.current();
                set("Stopped");
              }}
            >
              Stop feed
            </button>
          ) : (
            <>
              <button className="primary" onClick={() => start()}>
                Webcam
              </button>
              <label className="button">
                Open video
                <input
                  hidden
                  type="file"
                  accept="video/*"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) start(f);
                    e.target.value = "";
                  }}
                />
              </label>
              <label className="button">
                Upload to server
                <input
                  hidden
                  type="file"
                  accept="video/webm,video/mp4"
                  onChange={async (e) => {
                    const file = e.target.files?.[0];
                    e.target.value = "";
                    if (!file) return;
                    try {
                      set("Uploading…");
                      const r = await fetch("/api/recording/" + z.id, {
                        method: "POST",
                        body: file,
                      });
                      if (!r.ok) throw Error((await r.json()).detail);
                      set("");
                    } catch (e) {
                      set(String(e));
                    }
                  }}
                />
              </label>
              <select value={fps} onChange={(e) => rate(+e.target.value)}>
                {[1, 3, 5, 10, 15].map((n) => (
                  <option key={n} value={n}>
                    {n} fps target
                  </option>
                ))}
              </select>
            </>
          )}
          <small>{status}</small>
        </div>
      )}
      {z.items.some((d) => d.held) && (
        <small>Dashed boxes show briefly occluded tracks.</small>
      )}
      <canvas className="feed" width="800" height="450" ref={canvas} />
      <small>
        {z.entries} downward crossings · {z.exits} upward crossings ·{" "}
        {z.vehicles} vehicles
      </small>
      <p>
        Keep this view open during browser capture. Frames are processed locally
        by the server. Signal expires after 10 seconds. Server uploads (WebM/MP4
        up to 100 MiB) continue across tabs and are removed after playback.
      </p>
    </section>
  );
}
