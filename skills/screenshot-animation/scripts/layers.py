"""Source pixel geometry, segmentation suggestions and independent UI sprites."""

from pathlib import Path
import json
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps


def read(path):
    with Image.open(path) as im:
        im = ImageOps.exif_transpose(im)
        if "A" in im.getbands() or "transparency" in im.info:
            bg = Image.new("RGBA", im.size, "white")
            bg.alpha_composite(im.convert("RGBA"))
            im = bg
        return cv.cvtColor(np.array(im.convert("RGB")), cv.COLOR_RGB2BGR)


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cv.imencode(path.suffix, data)[1].tofile(str(path))


def inspect(src, folder):
    image = read(src)
    h, w = image.shape[:2]
    guide = image.copy()
    scale = max(0.42, max(w, h) / 2200)
    step = max(50, round(max(w, h) / 1500) * 100)
    for x in range(0, w, step):
        cv.line(guide, (x, 0), (x, h), (230, 153, 16), 1)
    for y in range(0, h, step):
        cv.line(guide, (0, y), (w, y), (230, 153, 16), 1)
    guide = cv.addWeighted(guide, 0.45, image, 0.55, 0)

    def label(s, pt):
        for color, wt in [((0, 0, 0), 3), ((245, 255, 255), 1)]:
            cv.putText(
                guide,
                str(s),
                pt,
                cv.FONT_HERSHEY_SIMPLEX,
                scale * 0.76,
                color,
                wt,
                cv.LINE_AA,
            )

    for x in range(step, w, step):
        label(x, (x + 1, 19))
    for y in range(step, h, step):
        label(y, (3, y - 2))
    edges = np.maximum.reduce([cv.Canny(ch, 48, 133) for ch in cv.split(image)])
    boxes = []
    for kernel in [(3, 3), (max(6, w // 56), 3)]:
        linked = cv.morphologyEx(edges, cv.MORPH_CLOSE, np.ones(kernel[::-1], np.uint8))
        for cnt in cv.findContours(linked, cv.RETR_LIST, cv.CHAIN_APPROX_SIMPLE)[0]:
            x, y, a, b = cv.boundingRect(cnt)
            if (
                min(a, b) < max(7, min(w, h) * 0.014)
                or a * b > w * h * 0.35
                or a / b > 25
            ):
                continue
            boxes.append([x, y, a, b])
    kept = []
    for x, y, a, b in sorted(boxes, key=lambda r: -r[2] * r[3]):
        if any(
            max(abs(x - X), abs(y - Y), abs(x + a - X - A), abs(y + b - Y - B))
            < max(4, min(a, b) * 0.12)
            for X, Y, A, B in kept
        ):
            continue
        kept.append([x, y, a, b])
        if len(kept) == 180:
            break
    folder = Path(folder)
    save(folder / "grid.png", guide)
    marked = image.copy()
    for i, (x, y, a, b) in enumerate(kept):
        cv.rectangle(marked, (x, y), (x + a - 1, y + b - 1), (5, 175, 250), 1)
        cv.putText(marked, str(i), (x, y + 11), 0, 0.41, (20, 30, 255), 1, cv.LINE_AA)
    save(folder / "regions.png", marked)
    info = {"width": w, "height": h, "boxes_xywh": kept}
    (folder / "regions.json").write_text(json.dumps(info, indent=2), encoding="utf8")
    print(
        f"{w}x{h}, {len(kept)} approximate rectangles. Source pixels, left/top/width/height."
    )


def color(hexcode):
    return tuple(bytes.fromhex(hexcode.lstrip("#"))[::-1])


def rect(box, w, h):
    x, y, a, b = map(int, box)
    if min(x, y) < 0 or min(a, b) < 2 or x + a > w or y + b > h:
        raise ValueError(f"Invalid xywh {box} for {w}x{h}")
    return x, y, a, b


class Sprite:
    def __init__(self, src, spec, root):
        self.spec = spec
        self.id = spec["id"]
        x, y, w, h = rect(spec["box"], src.shape[1], src.shape[0])
        self.box = x, y, w, h
        self.home = np.array([x + w * 0.5, y + h * 0.5])
        self.size = np.array([w, h])
        self.pivot = self.size * np.array(spec.get("pivot", [0.5, 0.5]))
        pixels = src[y : y + h, x : x + w].copy()
        edge = np.concatenate((pixels[0], pixels[-1], pixels[:, 0], pixels[:, -1]))
        self.bg = tuple(map(int, np.median(edge, axis=0)))
        kind = spec.get("mask", "rect")
        alpha = np.zeros((h, w), np.uint8)
        if kind == "rect":
            alpha.fill(255)
        elif kind == "ellipse":
            cv.ellipse(
                alpha,
                ((w - 1) // 2, (h - 1) // 2),
                ((w - 1) // 2, (h - 1) // 2),
                0,
                0,
                360,
                255,
                -1,
                cv.LINE_AA,
            )
        elif kind == "key":
            bg = color(spec["key"]) if "key" in spec else self.bg
            dist = np.abs(pixels.astype(float) - bg).max(axis=2)
            alpha = np.clip((dist - spec.get("threshold", 7)) * 14, 0, 255).astype(
                "uint8"
            )
        elif isinstance(kind, list):
            cv.fillPoly(alpha, [np.int32(kind) - np.int32([x, y])], 255, cv.LINE_AA)
        elif kind == "file":
            with Image.open(root / spec["file"]) as mask:
                if mask.size != (w, h):
                    raise ValueError("mask size must match box")
                alpha = np.array(mask.convert("L"))
        else:
            raise ValueError("Unknown mask " + str(kind))
        if spec.get("solid", False):
            outlines = cv.findContours(alpha, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)[
                0
            ]
            alpha = cv.drawContours(alpha.copy(), outlines, -1, 255, cv.FILLED)
        if not alpha.any():
            raise ValueError(f"Empty mask for {self.id}")
        self.alpha = alpha
        self.sprite = np.dstack(
            (
                (pixels.astype(np.uint16) * alpha[:, :, None] // 255).astype("uint8"),
                alpha,
            )
        )
        self.radius = max(w, h) / 2

    def erase(self, dst):
        x, y, w, h = self.box
        fill = self.spec.get("fill", "auto")
        if fill == "inpaint":
            x0, y0 = max(x - 12, 0), max(y - 12, 0)
            patch = dst[y0 : y + h + 12, x0 : x + w + 12]
            mask = np.zeros(patch.shape[:2], np.uint8)
            mask[y - y0 : y - y0 + h, x - x0 : x - x0 + w] = self.alpha
            patch[:] = cv.inpaint(patch, mask, 3, cv.INPAINT_TELEA)
        else:
            patch = dst[y : y + h, x : x + w]
            patch[self.alpha > 0] = self.bg if fill == "auto" else color(fill)

    def paint(self, frame, xy, zoom, angle, sx, sy, opacity=1, shadow=0):
        mat = cv.getRotationMatrix2D(tuple(self.pivot), -angle, 1)
        mat[:, :2] *= [sx * zoom, sy * zoom]
        mat[:, 2] = xy + (self.pivot - self.size * 0.5) * zoom - mat[:, :2] @ self.pivot
        w, h = self.size
        corners = np.array([[0, 0], [w, 0], [w, h], [0, h]]) @ mat[:, :2].T + mat[:, 2]
        pad = 3 + int(shadow * 3)
        x, y = np.maximum(0, np.floor(corners.min(0)).astype(int) - pad)
        r, b = np.minimum(frame.shape[1::-1], np.ceil(corners.max(0)).astype(int) + pad)
        if r <= x or b <= y or opacity <= 0:
            return
        mat[:, 2] -= [x, y]
        tile = cv.warpAffine(
            self.sprite, mat, (int(r - x), int(b - y)), flags=cv.INTER_LINEAR
        )
        patch = frame[y:b, x:r]
        alpha = tile[:, :, 3].astype("float32") / 255
        if shadow > 0.6:
            shade = cv.GaussianBlur(
                np.roll(alpha, int(shadow), axis=0), (0, 0), shadow * 0.65
            )
            patch[:] = patch * (1 - 0.28 * shade[:, :, None] * opacity)
        patch[:] = np.minimum(
            255,
            patch * (1 - alpha[:, :, None] * opacity) + tile[:, :, :3] * opacity + 0.5,
        )
