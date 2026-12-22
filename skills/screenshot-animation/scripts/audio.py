"""Small procedural Foley library. Each cue shares a contact time with motion."""

import numpy as np
from scipy import signal
from scipy.io.wavfile import write
from motion import state

RATE = 48000


def render_audio(scene, path):
    rng = np.random.default_rng(970)
    mix = np.zeros((round(scene.duration * RATE), 2))
    cues = 0
    for event in scene.events:
        name = event.get("sound", "tap")
        if name == "none":
            continue
        cues += 1
        when = event["t"]
        index = round(when * RATE)
        xy = state(scene.layers[event["id"]], when, scene.events)[0]
        z, pan = scene.view(when)
        p = np.clip(
            event.get("pan", ((xy * z + pan)[0] / scene.size[0] - 0.5) * 1.5), -1, 1
        )
        f = event.get("hz", 490)
        d = event.get(
            "length",
            {
                "tap": 0.22,
                "bell": 0.7,
                "spring": 0.46,
                "pop": 0.17,
                "air": 0.36,
                "thud": 0.32,
                "zip": 0.28,
                "tick": 0.08,
            }.get(name, 0.3),
        )
        if not 30 <= f <= 4500 or not 0.01 <= d <= scene.duration:
            raise ValueError("Check sound hz/length")
        t = np.arange(round(RATE * d)) / RATE
        u = t / d

        def wave(freq):
            return np.sin(2 * np.pi * np.cumsum(freq + 0 * t) / RATE)

        def noise(low, high):
            x = signal.sosfilt(
                signal.butter(2, [low, high], btype="band", fs=RATE, output="sos"),
                rng.normal(size=len(u)),
            )
            return x / (x.std() + 1e-8)

        if name == "tap":
            x = (wave(f) + 0.38 * wave(f * 2.013) + 0.18 * wave(f * 4.12)) * np.exp(
                -7 * u
            ) + noise(650, 5600) * 0.20 * np.exp(-180 * t)
        elif name == "bell":
            x = sum(
                wave(f * n) * v * np.exp(-(3.5 + n) * u)
                for n, v in [(1, 0.78), (2.01, 0.31), (3.015, 0.15)]
            )
        elif name == "spring":
            pitch = f * (
                1 - 0.59 * np.exp(-6 * u) + 0.24 * np.sin(32 * u) * np.exp(-3.2 * u)
            )
            x = (wave(pitch) + 0.23 * wave(pitch * 2.01)) * np.exp(-4 * u)
        elif name == "pop":
            x = wave(f * (1 - 0.74 * np.exp(-24 * u) + 0.32 * u)) * np.exp(-5 * u)
        elif name == "air":
            x = (
                (noise(180, 760) * (1 - u) + noise(1300, 4190) * u)
                * np.sin(np.pi * u) ** 2
                * 0.30
            )
        elif name == "thud":
            x = wave(74 + 195 * np.exp(-78 * t)) * np.exp(-6 * u) + 0.16 * noise(
                200, 1900
            ) * np.exp(-20 * u)
        elif name == "zip":
            x = (
                0.47 * wave(f * 2 ** (1.7 * u - 1)) + 0.13 * noise(450, 2400)
            ) * np.sin(np.pi * u) ** 1.5
        elif name == "tick":
            x = (noise(2000, 9800) * 0.49 + 0.51 * wave(f * 1.6)) * np.exp(-9 * u)
        else:
            raise ValueError("Unknown sound " + name)
        x *= (
            np.minimum(1, t / 0.002)
            * np.minimum(1, (d - t) / 0.01)
            * event.get("gain", 1)
        )
        phase = (np.clip(p + event.get("sweep", 0) * (u - 0.5), -1, 1) + 1) * np.pi / 4
        stereo = x[:, None] * np.column_stack([np.cos(phase), np.sin(phase)])
        for delay, gain in [(0, 1), (0.043, 0.065), (0.108, 0.025)]:
            j = index + int(RATE * delay)
            n = min(len(x), len(mix) - j)
            if n > 0:
                mix[j : j + n] += gain * stereo[:n]
    fade = min(int(RATE * 0.045), len(mix) // 2)
    if fade:
        mix[-fade:] *= np.linspace(1, 0, fade)[:, None]
    mix = np.tanh(0.92 * mix)
    if not cues or not np.max(abs(mix)):
        raise ValueError("No sound. Add audio events or set mute=true.")
    mix *= 0.83 / np.max(abs(mix))
    write(path, RATE, (mix * 32767).astype("int16"))
