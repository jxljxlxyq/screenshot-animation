"""CLI for inspecting a screenshot, checking a scene and producing an MP4."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess as sp
import tempfile
import cv2 as cv
import numpy as np
from motion import Scene
from layers import inspect, save
from audio import render_audio

cv.setNumThreads(3)


def review(scene, folder):
    folder.mkdir(exist_ok=True, parents=True)
    save(folder / "clean.png", scene.back)
    times = {0, scene.duration - 1 / scene.fps}
    times.update(scene.plan.get("review", []))
    for k in scene.hero.spec.get("track", []):
        times.add(k["t"])
    for e in scene.events:
        times.add(e["t"] + 0.06)
    times.update(np.arange(0.5, scene.duration, 1.0))
    times = sorted({round(t, 3) for t in times if 0 <= t <= scene.duration})
    for start in range(0, len(times), 12):
        patches = []
        for t in times[start : start + 12]:
            patch = scene.frame(t)
            cv.rectangle(patch, (0, 0), (67, 22), (25, 22, 18), -1)
            cv.putText(
                patch, f"{t:.2f}", (4, 16), 0, 0.49, (255, 255, 255), 1, cv.LINE_AA
            )
            patches.append(patch)
        while len(patches) % 4:
            patches.append(patches[-1] * 0)
        save(
            folder / f"sheet-{start // 12:02d}.jpg",
            np.vstack(
                [np.hstack(patches[i : i + 4]) for i in range(0, len(patches), 4)]
            ),
        )
    print(
        "Inspect clean.png and sheet-*.jpg. Check seams, occlusions and contact points."
    )


def verify(scene, movie):
    info = json.loads(
        sp.check_output(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(movie)]
        )
    )
    vid = next(i for i in info["streams"] if i["codec_type"] == "video")
    fps1, fps2 = map(int, vid["avg_frame_rate"].split("/"))
    expected = round(scene.duration * scene.fps)
    if (
        (vid["width"], vid["height"]) != scene.size
        or abs(fps1 / fps2 - scene.fps) > 0.001
        or vid["codec_name"] != "h264"
    ):
        raise ValueError("Video encoding mismatch")
    if abs(float(vid["duration"]) - scene.duration) > 0.51 / scene.fps:
        raise ValueError("Duration mismatch")
    if not scene.plan.get("mute"):
        audio = next(i for i in info["streams"] if i["codec_type"] == "audio")
        if (
            audio["channels"] != 2
            or int(audio["sample_rate"]) != 48000
            or abs(float(audio["duration"]) - scene.duration) > 0.03
        ):
            raise ValueError("Audio metadata mismatch")
        wav = np.frombuffer(
            sp.check_output(
                ["ffmpeg", "-v", "error", "-i", str(movie), "-vn", "-f", "f32le", "-"]
            ),
            dtype=np.float32,
        )
        peak = float(np.max(abs(wav)))
        if not 0.001 < peak < 1.0:
            raise ValueError(f"Check audio peak {peak}")
        print(
            f"Audio stereo 48 kHz, peak {peak:.3f}, endpoint {np.max(abs(wav[-96:])):.4f}"
        )
    cap = cv.VideoCapture(str(movie))
    count = 0
    while True:
        ok, img = cap.read()
        if not ok:
            break
        if not count:
            first = img
        last = img
        count += 1
    cap.release()
    if count != expected:
        raise ValueError(f"Decoded {count} of {expected} frames")
    error = float(cv.absdiff(first, last).mean())
    print(
        f"{count} frames, {vid['width']}x{vid['height']}, {vid['duration']}s, {fps1 / fps2:g} fps, endpoint mean error {error:.3f}/255"
    )
    if error > 4:
        raise ValueError("Loop jump. Review the first and last frames.")


def render(scene, dest):
    if dest.exists():
        raise FileExistsError("Use a new MP4 filename: " + str(dest))
    if dest.suffix.lower() != ".mp4":
        raise ValueError("Use an .mp4 output")
    for s in ("ffmpeg", "ffprobe"):
        if not shutil.which(s):
            raise RuntimeError(s + " missing from PATH")
    dest.parent.mkdir(parents=True, exist_ok=True)
    w, h = scene.size
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        movie = Path(tmp) / "movie.mp4"
        cmd = [
            "ffmpeg",
            "-v",
            "error",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "bgr24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(scene.fps),
            "-i",
            "pipe:0",
        ]
        if not scene.plan.get("mute"):
            wav = Path(tmp) / "track.wav"
            render_audio(scene, wav)
            cmd += ["-i", str(wav), "-c:a", "aac", "-b:a", "224k"]
        cmd += [
            "-vf",
            "scale=out_color_matrix=bt709",
            "-colorspace",
            "bt709",
            "-color_primaries",
            "bt709",
            "-color_trc",
            "bt709",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "15",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(movie),
        ]
        proc = sp.Popen(cmd, stdin=sp.PIPE)
        try:
            total = round(scene.duration * scene.fps)
            for i in range(total):
                proc.stdin.write(scene.frame(i / scene.fps).data)
                if i % 120 == 0:
                    print("Frame", i, "/", total, flush=True)
        finally:
            proc.stdin.close()
            proc.wait()
        if proc.returncode:
            raise RuntimeError("FFmpeg encoding error")
        verify(scene, movie)
        shutil.move(str(movie), str(dest))
        print(dest)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["inspect", "preview", "render", "verify"])
    parser.add_argument(
        "input", type=Path, help="Screenshot for inspect, otherwise a UTF-8 scene JSON"
    )
    parser.add_argument(
        "output", type=Path, help="Folder for inspect/preview, MP4 for render/verify"
    )
    args = parser.parse_args()
    if args.action == "inspect":
        inspect(args.input, args.output)
    else:
        plan = json.loads(args.input.read_text(encoding="utf-8-sig"))
        preview = args.action == "preview"
        scene = Scene(
            plan,
            args.input.resolve().parent,
            360 / max(plan.get("size", [1080, 1440])) if preview else 1,
        )
        scene.check()
        if preview:
            review(scene, args.output)
        elif args.action == "render":
            render(scene, args.output)
        else:
            verify(scene, args.output)
