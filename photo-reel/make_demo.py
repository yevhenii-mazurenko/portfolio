"""Demo input with no third-party photos or music: drawn scenes and a synthesized tune (104 BPM)."""
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).parent / "demo"
(OUT / "photos").mkdir(parents=True, exist_ok=True)
BPM, SR = 104, 44100


def person(d, x, base, s, color, hair, dress):
    d.ellipse((x - .50 * s, base - 4.0 * s, x + .50 * s, base - 3.0 * s), fill=color)  # head
    d.pieslice((x - .62 * s, base - 4.15 * s, x + .62 * s, base - 2.9 * s), 180, 360, fill=hair)
    d.rounded_rectangle((x - .62 * s, base - 3.5 * s, x - .36 * s, base - 2.3 * s), .13 * s, fill=hair)
    d.rounded_rectangle((x + .36 * s, base - 3.5 * s, x + .62 * s, base - 2.3 * s), .13 * s, fill=hair)
    d.polygon([(x - .42 * s, base - 2.95 * s), (x + .42 * s, base - 2.95 * s), (x + .9 * s, base - .9 * s), (x - .9 * s, base - .9 * s)], fill=dress)
    for k in (-.3, .3):
        d.rounded_rectangle((x + (k - .1) * s, base - .95 * s, x + (k + .1) * s, base), .08 * s, fill=color)


def scene(name, size, top, bottom, ground, sun, seed):
    w, h = size
    g = np.linspace(0, 1, h)[:, None, None]
    im = Image.fromarray(((1 - g) * np.array(top) + g * np.array(bottom)).repeat(w, 1).astype("uint8"))
    rng = np.random.default_rng(seed)
    glow = Image.new("L", size)
    ImageDraw.Draw(glow).ellipse((w * .5 - w * .22, h * .32 - w * .22, w * .5 + w * .22, h * .32 + w * .22), fill=200)
    im.paste(Image.new("RGB", size, sun), (0, 0), glow.filter(ImageFilter.GaussianBlur(w * .03)))
    d = ImageDraw.Draw(im)
    for k in range(3):
        yy = h * (.62 + .07 * k) + np.sin(np.linspace(0, 5, 60) + rng.uniform(0, 6)) * h * .03
        c = tuple(int(v * (1.15 - .2 * k)) for v in ground)
        d.polygon([(0, h)] + list(zip(np.linspace(0, w, 60), yy)) + [(w, h)], fill=c)
    s = min(w, h) * .1
    person(d, w * .38, h * .9, s, (240, 200, 175), (90, 50, 35), (225, 90, 110))
    person(d, w * .62, h * .9, s, (235, 190, 160), (235, 190, 100), (70, 130, 190))
    d.line((w * .38 + .6 * s, h * .9 - 1.9 * s, w * .62 - .6 * s, h * .9 - 1.9 * s), fill=(238, 195, 168), width=int(.2 * s))
    im.save(OUT / "photos" / name, quality=93)


scene("1.jpg", (1200, 1800), (255, 150, 120), (255, 215, 160), (120, 90, 120), (255, 240, 200), 1)
scene("2.jpg", (1800, 1200), (110, 170, 230), (215, 235, 250), (90, 150, 90), (255, 250, 220), 2)
scene("3.jpg", (1200, 1600), (50, 45, 100), (190, 110, 160), (45, 40, 80), (255, 225, 190), 3)
scene("4.jpg", (1600, 1600), (150, 205, 215), (250, 235, 215), (215, 185, 130), (255, 245, 205), 4)

beat = 60 / BPM
y = np.zeros(int(SR * beat * 48))


def add(at, wavef):
    i = int(at * SR)
    n = min(len(wavef), len(y) - i)
    y[i:i + n] += wavef[:n]


def note(midi, dur, vol):
    t = np.arange(int(dur * SR)) / SR
    f = 440 * 2 ** ((midi - 69) / 12)
    return vol * np.exp(-3 * t) * (np.sin(2 * np.pi * f * t) + .4 * np.sin(4 * np.pi * f * t)) * np.minimum(t / .005, 1)


t = np.arange(int(.25 * SR)) / SR
kick = .6 * np.exp(-16 * t) * np.sin(2 * np.pi * (45 * t + 8 * (1 - np.exp(-25 * t))))
for b in range(48):
    chord = [(60, 64, 67, 72), (57, 60, 64, 69), (53, 57, 60, 65), (55, 59, 62, 67)][b // 4 % 4]
    add(b * beat, kick)
    add(b * beat, note(chord[b % 4] + 12, 1, .16))
    add((b + .5) * beat, note(chord[(b + 2) % 4] + 12, .8, .10))
    if b % 4 == 0:
        for m in chord:
            add(b * beat, note(m, 2.2, .10))
y /= np.abs(y).max() * 1.1
with wave.open(str(OUT / "song.wav"), "wb") as f:
    f.setnchannels(1)
    f.setsampwidth(2)
    f.setframerate(SR)
    f.writeframes((y * 32767).astype("<i2").tobytes())
