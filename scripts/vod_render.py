"""Make the x-ray version of a VOD: the recording with what the VOD reader sees drawn on top (cbl/overlay.py).

Run scripts/vod_read.py on the video first; this uses what it wrote into the vod_results folder beside the video.

    python scripts/vod_render.py "C:\\Videos\\map3.mp4"                    the full x-ray version of the map
    python scripts/vod_render.py "C:\\Videos\\map3.mp4" --how              a 15-second How It Works clip (the busiest stretch)
    python scripts/vod_render.py "C:\\Videos\\map3.mp4" --how --start 120 --length 20
    python scripts/vod_render.py "C:\\Videos\\map3.mp4" --names "Nomo=Arath,Goat=Fonz,Letheos Onira=Miguel"
    python scripts/vod_render.py "C:\\Videos\\map3.mp4" --frame 95        one picture at 1:35, to check the look quickly

Writes into the same vod_results folder:
    <name>_overlay.mp4        the full overlay version (upload to YouTube as Unlisted, paste the link in the Scorekeeper)
    <name>_how_it_works.mp4   the How It Works clip (--how), full quality with sound
    static/how_it_works.mp4   (--how) the app's copy, small and silent: commit it and the Film Room and Glossary show it
    <name>_overlay_<sec>.png  the single picture (--frame)

--names puts each player's league name beside their gamertag (gamertag=Name, comma separated). Without it the
gamertags are shown on their own.

Needs: the packages in requirements.txt. With FFmpeg installed (https://ffmpeg.org, or `winget install ffmpeg` on
Windows) the video is H.264 with the game's sound; without it, OpenCV writes it with no sound. A 10-minute map takes
roughly 5 to 15 minutes, depending on the computer. --fps 30 (the default) halves the work of a 60 fps recording.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2  # noqa: E402

from cbl import overlay  # noqa: E402


def load(src: Path, out: Path):
    stem = src.stem
    raw_p, ev_p = out / f"{stem}_raw.json", out / f"{stem}_events.json"
    if not raw_p.exists() or not ev_p.exists():
        sys.exit(f"Can't find {raw_p.name} and {ev_p.name} in {out}.\nRun the reader first:  python scripts/vod_read.py \"{src}\"")
    return json.loads(raw_p.read_text(encoding="utf-8")), json.loads(ev_p.read_text(encoding="utf-8"))


def parse_names(s: str | None) -> dict:
    out = {}
    for part in (s or "").split(","):
        if "=" in part:
            a, b = part.split("=", 1)
            out[a.strip()] = b.strip()
    return out


class Writer:
    """FFmpeg when it's installed (H.264, with the recording's sound); otherwise OpenCV (no sound)."""

    def __init__(self, path: Path, fps: float, src: Path, start: float, length: float | None):
        self.path = path
        ff = shutil.which("ffmpeg")
        self.proc = self.cv = None
        if ff:
            cmd = [ff, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{overlay.W}x{overlay.H}", "-r", f"{fps:.4f}", "-i", "-",
                   "-ss", f"{start:.3f}"] + (["-t", f"{length:.3f}"] if length else []) + ["-i", str(src),
                   "-map", "0:v", "-map", "1:a?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p",
                   "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", str(path)]
            self.proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        else:
            print("  FFmpeg not found: writing the video without sound (install FFmpeg for sound and a smaller file)")
            self.cv = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (overlay.W, overlay.H))

    def write(self, frame) -> None:
        if self.proc:
            self.proc.stdin.write(frame.tobytes())
        else:
            self.cv.write(frame)

    def close(self) -> None:
        if self.proc:
            self.proc.stdin.close(); self.proc.wait()
        else:
            self.cv.release()


def main() -> None:
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Make the x-ray version of a VOD (run scripts/vod_read.py on it first).")
    ap.add_argument("video")
    ap.add_argument("--out", help="the reader's output folder (default: vod_results beside the video)")
    ap.add_argument("--how", action="store_true", help="make the How It Works clip instead of the full version")
    ap.add_argument("--start", type=float, help="where the clip starts, in seconds (default: the busiest stretch)")
    ap.add_argument("--length", type=float, default=15.0, help="clip length in seconds (default 15)")
    ap.add_argument("--fps", type=float, default=30.0, help="frames a second in the output (default 30)")
    ap.add_argument("--names", help='league names, e.g. "Nomo=Arath,Goat=Fonz"')
    ap.add_argument("--frame", type=float, help="just one picture at this second (a quick look before a full render)")
    a = ap.parse_args()

    src = Path(a.video)
    if not src.exists():
        sys.exit(f"Can't find {src}")
    out = Path(a.out) if a.out else src.parent / "vod_results"
    raw, ev = load(src, out)
    rd = overlay.Reading(raw, ev, parse_names(a.names))
    mini = (ev.get("minimap") or {}).get("png") or (ev.get("minimap") or {}).get("jpg")

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        sys.exit(f"Couldn't open the video: {src}")
    vfps = cap.get(cv2.CAP_PROP_FPS) or 60
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)

    if a.frame is not None:
        painter = overlay.Painter(rd, mini)
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(a.frame * vfps))
        ok, fr = cap.read()
        if not ok:
            sys.exit("That second is past the end of the video.")
        fr = cv2.resize(fr, (overlay.W, overlay.H)) if fr.shape[1] != overlay.W else fr
        painter.paint(fr, a.frame)
        p = out / f"{src.stem}_overlay_{int(a.frame)}.png"
        cv2.imwrite(str(p), fr)
        print(f"Saved {p}")
        return

    if a.how:
        start = a.start if a.start is not None else overlay.busiest(rd, a.length)
        length = min(a.length, max(1.0, (total / vfps) - start))
        path = out / f"{src.stem}_how_it_works.mp4"
    else:
        start, length = 0.0, None
        path = out / f"{src.stem}_overlay.mp4"
    step = max(1, round(vfps / a.fps))
    ofps = vfps / step
    painter = overlay.Painter(rd, mini)
    i0 = int(start * vfps)
    i1 = int((start + length) * vfps) if length else total
    if i0:
        cap.set(cv2.CAP_PROP_POS_FRAMES, i0)
    print(f"Rendering {'the How It Works clip' if a.how else 'the x-ray version'} of {src.name}"
          f"{f' from {overlay.mmss(start)} for {int(length)}s' if a.how else ''} at {ofps:.0f} fps")
    wr = Writer(path, ofps, src, start, length)
    t0, idx, n = time.time(), i0, 0
    try:
        while idx < i1 or not total:
            if (idx - i0) % step:
                if not cap.grab():
                    break
                idx += 1
                continue
            ok, fr = cap.read()
            if not ok:
                break
            if fr.shape[1] != overlay.W or fr.shape[0] != overlay.H:
                fr = cv2.resize(fr, (overlay.W, overlay.H), interpolation=cv2.INTER_AREA)
            painter.paint(fr, idx / vfps)
            wr.write(fr)
            n += 1
            idx += 1
            if n % int(ofps * 5) == 0:
                done = (idx - i0) / max(1, i1 - i0)
                el = time.time() - t0
                print(f"\r  {100 * done:4.0f}%  ({el / max(done, 1e-6) - el:4.0f}s left)", end="", flush=True)
    finally:
        wr.close()
        cap.release()
    print(f"\r  done in {time.time() - t0:.0f}s: {path}")
    if a.how:
        app_copy(path)
    else:
        print("  Upload it to YouTube as Unlisted, then paste the link in the Scorekeeper (League Admin → VOD Results).")


def app_copy(path: Path) -> None:
    """The How It Works clip as the app shows it: static/how_it_works.mp4, 720p and silent (it plays muted, on a loop),
    a few MB, so it can live in the repo. Browsers only play H.264 MP4s, which needs FFmpeg."""
    ff = shutil.which("ffmpeg")
    dest = Path(__file__).resolve().parent.parent / "static" / "how_it_works.mp4"
    if not ff:
        print("  To put it in the app, install FFmpeg (winget install ffmpeg) and run this again: the app's copy has to be H.264.")
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(path), "-an", "-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "slow",
                    "-crf", "26", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(dest)], check=True)
    print(f"  The app's copy: {dest} ({dest.stat().st_size / 1e6:.1f} MB).")
    print("  Commit static/how_it_works.mp4 and the Film Room and Glossary show it.")


if __name__ == "__main__":
    main()