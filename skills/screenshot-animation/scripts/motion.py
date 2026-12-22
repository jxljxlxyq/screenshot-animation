"""Evaluate motion in source coordinates. Times are seconds, rotations clockwise."""

from math import sin, cos, pi, exp
import numpy as np
from scipy.interpolate import PchipInterpolator
import cv2 as cv
from layers import Sprite, color, read


def clip(v):
    return min(1.0, max(0.0, v))


def smooth(v):
    v = clip(v)
    return v * v * (3 - 2 * v)


def pose(layer, t):
    start = 0.0
    pos = layer.home.copy()
    scale = 1.0
    angle = 0.0
    for k in layer.spec.get("track", []):
        target = (
            layer.home if k.get("to", "home") == "home" else np.array(k["to"], float)
        )
        dest = k.get("scale", 1)
        turn = k.get("angle", 0)
        if t < k["t"]:
            v = clip((t - start) / (k["t"] - start))
            mode = k.get("ease", "smooth")
            f = {
                "smooth": smooth(v),
                "in": v * v,
                "out": v * (2 - v),
                "linear": v,
                "snap": 1 - (1 - v) ** 3,
            }[mode]
            if "via" in k:
                pos = (
                    pos * (1 - f) ** 2
                    + 2 * (1 - f) * f * np.array(k["via"])
                    + target * f * f
                )
            else:
                pos = pos * (1 - f) + target * f
            pos[1] -= 4 * k.get("arc", 0) * f * (1 - f)
            scale += (dest - scale) * f
            angle += (turn - angle) * f
            break
        pos, scale, angle, start = target, dest, turn, k["t"]
    return pos, scale, angle


def state(layer, t, events):
    xy, scale, angle = pose(layer, t)
    sx = sy = scale
    for event in events:
        elapsed = t - event["t"]
        if not 0 <= elapsed < 0.95:
            continue
        v = (
            sin(elapsed * 29)
            * exp(-elapsed * 7.7)
            * (1 - smooth((elapsed - 0.70) / 0.25))
        )
        if layer.id == event["id"]:
            q = event.get("squash", 0.35) * v
            sx *= 1 + q
            sy /= max(0.15, 1 + q)
        if layer.id == event.get("target"):
            amp = event.get("power", 1)
            dist = min(layer.size) * 0.5
            kind = event.get("react", "press")
            if kind == "press":
                xy[1] += dist * 0.31 * v * amp
                sy *= max(0.15, 1 - 0.34 * v * amp)
                sx *= 1 + 0.14 * v * amp
            if kind == "pulse":
                sx *= 1 + 0.55 * v * amp
                sy *= 1 + 0.55 * v * amp
            if kind == "swing":
                angle += 38 * v * amp
            if kind == "spin":
                angle += 360 * smooth(elapsed / 0.81)
            if kind == "pluck":
                xy[0] += dist * 0.6 * v * amp
                angle += v * 14 * amp
    return xy, sx, sy, angle


class Scene:
    def __init__(self, plan, root, preview=1):
        self.plan = plan
        self.duration = plan.get("duration", 15)
        self.fps = plan.get("fps", 60)
        if self.duration <= 0 or self.fps <= 0:
            raise ValueError("duration and fps must be positive")
        if any(d <= 0 or int(d) != d or d % 2 for d in plan.get("size", [1080, 1440])):
            raise ValueError("size needs positive even width and height")
        if abs(round(self.duration * self.fps) - self.duration * self.fps) > 1e-6:
            raise ValueError("duration * fps must equal a whole number of frames")
        self.size = tuple(
            round(d * preview / 2) * 2 for d in plan.get("size", [1080, 1440])
        )
        self.center = np.array(self.size) / 2
        self.image = read(root / plan["source"])
        self.H, self.W = self.image.shape[:2]
        self.home = np.array([self.W / 2, self.H / 2])
        self.base = min(self.size[0] / self.W, self.size[1] / self.H)
        self.layers = {}
        for spec in plan["layers"]:
            spr = Sprite(self.image, spec, root)
            if spr.id in self.layers:
                raise ValueError("Duplicate layer " + spr.id)
            last = 0
            for k in spec.get("track", []):
                if not last < k["t"] <= self.duration or k.get("scale", 1) <= 0:
                    raise ValueError("Check times or scale for " + spr.id)
                last = k["t"]
            xy, s, a = pose(spr, self.duration)
            if (
                np.linalg.norm(xy - spr.home) > 0.1
                or abs(s - 1) > 0.0001
                or abs(a % 360) > 0.001
            ):
                raise ValueError(
                    "Track must return home, scale 1, whole turns: " + spr.id
                )
            self.layers[spr.id] = spr
        if not self.layers:
            raise ValueError("Specify at least one moving layer")
        self.events = plan.get("events", [])
        for ev in self.events:
            if not 0 <= ev["t"] < self.duration:
                raise ValueError("Event outside timeline")
            for key in ("id", "target"):
                if key in ev and ev[key] not in self.layers:
                    raise ValueError("Unknown layer " + ev[key])
            if ev.get("react", "press") not in (
                "press",
                "pulse",
                "swing",
                "spin",
                "pluck",
            ):
                raise ValueError("Check event reaction " + str(ev))
        self.hero = self.layers[plan["hero"]]
        self.matte = color(plan.get("matte", "#191b20"))
        self.back = self.image.copy()
        for layer in self.layers.values():
            layer.erase(self.back)
        self.clean_plates = {}
        camera = (
            [[0, *self.home, 1]]
            + plan.get("camera", [])
            + [[self.duration, *self.home, 1]]
        )
        if min(c[3] for c in camera) <= 0:
            raise ValueError("Camera zoom must be positive")
        self.camera = PchipInterpolator(
            [c[0] for c in camera], [c[1:] for c in camera], axis=0
        )
        self.bounds = np.array(self.image.shape[1::-1])
        self.preview = preview

    def view(self, t):
        x, y, z = self.camera(t)
        z = z * self.base
        pan = self.center - np.array([x, y]) * z
        if self.plan.get("clamp", True):
            gap = self.center * 2 - self.bounds * z
            pan = np.where(gap > 0, gap / 2, np.clip(pan, gap, 0))
        for ev in self.events:
            a = t - ev["t"]
            if 0 < a < 0.45:
                pan[1] += (
                    self.size[1]
                    * 0.009
                    * ev.get("shake", 0)
                    * sin(47 * a)
                    * exp(-11 * a)
                )
        return z, pan

    def location(self, k, t):
        if isinstance(k, str):
            return state(self.layers[k], t, self.events)[0]
        return np.array(k, float)

    def frame(self, t):
        z, pan = self.view(t)
        poses = {
            key: state(layer, t, self.events) for key, layer in self.layers.items()
        }
        active = tuple(
            k
            for k, (xy, sx, sy, a) in poses.items()
            if np.linalg.norm(xy - self.layers[k].home) > 0.001
            or abs(sx - 1) + abs(sy - 1) + abs(sin(a * pi / 360)) > 0.0001
        )
        if not active:
            plate = self.image
        else:
            if active not in self.clean_plates:
                if len(self.clean_plates) >= 3:
                    self.clean_plates.pop(next(iter(self.clean_plates)))
                plate = self.image.copy()
                for k in active:
                    self.layers[k].erase(plate)
                self.clean_plates[active] = plate
            plate = self.clean_plates[active]
        frame = cv.warpAffine(
            plate,
            np.array([[z, 0, pan[0]], [0, z, pan[1]]]),
            self.size,
            flags=cv.INTER_LINEAR,
            borderValue=self.matte,
        )

        def point(xy):
            return tuple(np.rint(np.array(xy) * z + pan).astype(int))

        for cord in self.plan.get("cords", []):
            if not cord["start"] < t < cord["end"]:
                continue
            strength = smooth(min(t - cord["start"], cord["end"] - t) / 0.12)
            pts = np.array(
                [point(self.location(k, t)) for k in cord["points"]], np.int32
            )
            width = max(1, round(z * strength * cord.get("width", 4)))
            co = color(cord.get("color", "#ffb020"))
            cv.polylines(frame, [pts], False, co, width, cv.LINE_AA)
            if width > 3:
                cv.polylines(
                    frame, [pts], False, (245, 250, 255), max(1, width // 4), cv.LINE_AA
                )
            for edge in [pts[0], pts[-1]]:
                cv.circle(frame, edge, width + 2, co, -1, cv.LINE_AA)
        for k in active:
            layer = self.layers[k]
            xy, sx, sy, a = poses[k]
            pos = xy * z + pan
            amount = clip(
                (np.linalg.norm(xy - layer.home) / layer.radius + abs(sx - 1)) * 2
            )
            if layer.spec.get("comet") and amount > 0.06:
                tint = color(layer.spec["comet"])
                tail = np.array(
                    [pose(layer, max(0, t - i * 0.007))[0] * z + pan for i in range(32)]
                )
                length = np.linalg.norm(np.diff(tail, axis=0), axis=1).sum()
                strength = clip((length / (layer.radius * z) - 0.66) / 2.3) * amount
                if strength > 0.05:
                    for side in (-1, 1, 0):
                        for i in range(30, 0, -1):
                            v = 1 - i / 32
                            offset = np.array(
                                [0, side * z * layer.radius * 0.52 * strength]
                            )
                            width = round(
                                strength
                                * v
                                * z
                                * layer.radius
                                * (0.11 if side else 0.43)
                            )
                            if width < 1:
                                continue
                            co = tint if side <= 0 else (113, 211, 255)
                            cv.line(
                                frame,
                                tuple(np.rint(tail[i] + offset).astype(int)),
                                tuple(np.rint(tail[i - 1] + offset).astype(int)),
                                co,
                                width,
                                cv.LINE_AA,
                            )
            if layer.spec.get("trail", False):
                for i in [4, 3, 2, 1]:
                    prev, ss, angle = pose(layer, max(0, t - i * 0.022))
                    if np.linalg.norm(prev - xy) > 0.22 * layer.radius:
                        layer.paint(
                            frame,
                            prev * z + pan,
                            z,
                            angle,
                            ss * 0.88,
                            ss * 0.88,
                            (5 - i) * 0.043 * amount,
                        )
            layer.paint(
                frame,
                pos,
                z,
                a,
                sx,
                sy,
                shadow=amount * z * layer.spec.get("shadow", 0),
            )
        for ev in self.events:
            d = t - ev["t"]
            if not 0 < d < 0.51 or not ev.get("burst"):
                continue
            spot = ev.get("at", ev["id"])
            xy = self.location(spot, ev["t"])
            radius = ev.get("radius", self.layers[ev["id"]].radius * 2.1) * z
            co = color(ev["burst"])
            for i in range(10):
                v = clip((d - i % 3 * 0.018) / 0.47)
                size = sin(pi * v**0.72)
                if size < 0.04:
                    continue
                theta = 0.27 + 2 * pi * i / 10
                unit = np.array([cos(theta), sin(theta)])
                pos = (
                    xy * z
                    + pan
                    + radius
                    * (0.21 + 0.8 * (1 - (1 - v) ** 3))
                    * (1 + 0.18 * sin(12 * i))
                    * unit
                    + [0, 0.24 * v * v * radius]
                )
                r = max(1, round(size * radius * 0.055))
                start = tuple(np.rint(pos).astype(int))
                if i % 2:
                    cv.line(
                        frame,
                        start,
                        tuple(np.rint(pos + unit * r * 3).astype(int)),
                        co,
                        r,
                        cv.LINE_AA,
                    )
                elif i % 4:
                    cv.circle(frame, start, r, co, -1, cv.LINE_AA)
                else:
                    cv.drawMarker(
                        frame, start, co, cv.MARKER_STAR, r * 4, r, cv.LINE_AA
                    )
        return frame

    def check(self):
        for t in np.arange(0, self.duration, 1 / self.fps):
            z, pan = self.view(t)
            xy, sx, sy, angle = state(self.hero, t, self.events)
            pt = xy * z + pan
            if np.any(pt < 0) or np.any(pt >= self.size):
                raise ValueError(f"Hero center off screen at {t:.3f}s: {pt}")
        if not np.array_equal(self.frame(0), self.frame(self.duration)):
            raise ValueError("End frame differs from start. Allow reactions to settle.")
