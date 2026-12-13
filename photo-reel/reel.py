"""Photos + a song -> vertical 1080x1920 video with cuts on the beat.

python reel.py PHOTO_FOLDER song.mp3 --start 0:42 --len 20 --title "Happy birthday!" --end "Love you"
"""
import argparse
import re
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS, SR, HOP = 1080, 1920, 30, 22050, 512
FADE = 0.25  # crossfade length, s
FONTS = ["C:/Windows/Fonts/georgiab.ttf", "/System/Library/Fonts/Supplemental/Georgia Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]
# Framings: (zoom at start, zoom at end, center x, center y).
# Zoom stays mild so nobody gets cropped out. Close-ups are set by hand with --focus.
SHOTS = [(1.00, 1.08, .50, .50), (1.10, 1.01, .50, .50), (1.02, 1.10, .46, .50), (1.10, 1.02, .54, .50)]


def seconds(s):
    total = 0.0
    for part in str(s).split(":"):
        total = total * 60 + float(part)
    return total


def load_audio(path, start, length):
    res = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(length), "-i", str(path),
                          "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True)
    if res.returncode:
        raise SystemExit(f"Could not read the song: {res.stderr.decode(errors='replace').strip()[-300:]}")
    raw = res.stdout
    return np.frombuffer(raw, np.float32)


def onsets(spec):
    """Sharp rises in loudness minus the local background."""
    flux = np.r_[0, np.maximum(np.diff(spec, axis=0), 0).sum(1)]
    flux = np.maximum(flux - np.convolve(flux, np.ones(43) / 43, "same"), 0)
    return flux / (flux.max() + 1e-9)


def find_beats(y, group=4):
    """Returns (tempo, beat times in seconds, index of the beat to start cutting from)."""
    n = 1 + (len(y) - 2048) // HOP
    if n < 200:
        raise SystemExit("The song fragment is shorter than 5 seconds")
    if np.abs(y).max() < 1e-3:
        raise SystemExit("The song is silent here, pick another --start")
    frames = np.lib.stride_tricks.sliding_window_view(y, 2048)[::HOP][:n] * np.hanning(2048)
    spec = np.log1p(50 * np.abs(np.fft.rfft(frames)))
    low = onsets(spec[:, :15])              # below 150 Hz: kick and bass, the most reliable cue
    flux = low * 2 + onsets(spec)
    rate = SR / HOP
    t = np.arange(n) / rate + 1500 / SR     # a hit shows up while still near the right edge of the window: ~68 ms correction
    best = (-1, 0, 0)
    for bpm in np.arange(70, 160, .25):
        # the better the hits line up with this tempo grid, the larger the magnitude
        z = (flux * np.exp(-2j * np.pi * t * bpm / 60)).sum()
        score = abs(z) * np.exp(-.5 * (np.log2(bpm / 110) / .6) ** 2)
        if score > best[0]:
            best = (score, bpm, (-np.angle(z) / (2 * np.pi)) % 1)
    _, bpm, phase = best
    step = 60 / bpm

    def snap(x, reach):
        """Nearest strong hit around x; stay on the grid if there is none."""
        near = np.abs(t - x) <= reach
        if not near.any():
            return x
        peak = np.where(near, flux * (1 - .5 * np.abs(t - x) / reach), 0)
        k = int(peak.argmax())
        return t[k] if flux[k] > .3 else x

    # walk through the song and adjust: live music does not keep a perfect tempo
    beats, x = [], snap(phase * step, .3 * step)
    while x < len(y) / SR:
        beats.append(x)
        x = snap(x + step, .18 * step)
    beats = np.array(beats)
    # put the cuts on the beat where the kick is strongest
    power = [low[np.abs(t - b) < .05].max(initial=0) for b in beats]
    first = max(range(min(group, len(beats))), key=lambda k: np.mean(power[k::group]))
    return bpm, beats, first


def canvas(path):
    """Photo on a 9:16 canvas. A landscape photo is shown whole over a blurred background."""
    im = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    if im.width / im.height <= .8:
        return ImageOps.fit(im, (W, H), Image.LANCZOS)
    bg = ImageOps.fit(im, (W // 8, H // 8)).filter(ImageFilter.GaussianBlur(6)).resize((W, H), Image.BICUBIC)
    bg = Image.eval(bg, lambda v: int(v * .6))
    fg = ImageOps.contain(im, (W, H), Image.LANCZOS)
    bg.paste(fg, (0, (H - fg.height) // 2))
    return bg


def frame(im, shot, k, pulse):
    z0, z1, cx, cy = shot
    z = (z0 + (z1 - z0) * k) * (1 + .018 * pulse)
    w, h = W / z, H / z
    x = min(max(cx * W - w / 2, 0), W - w)
    y = min(max(cy * H - h / 2, 0), H - h)
    return im.resize((W, H), Image.BILINEAR, box=(x, y, x + w, y + h))


def text_layer(text, ypos, font_path):
    layer = Image.new("RGBA", (W, H))
    if not text:
        return layer
    d = ImageDraw.Draw(layer)
    size = 104
    while True:
        font, lines, line = ImageFont.truetype(font_path, size), [], ""
        for word in text.split():
            test = (line + " " + word).strip()
            if line and d.textlength(test, font=font) > W - 200:
                lines.append(line)
                line = word
            else:
                line = test
        body = "\n".join(lines + [line])
        box = d.multiline_textbbox((0, 0), body, font=font, spacing=18)
        if box[2] - box[0] <= W - 160 or size < 50:
            break
        size -= 6
    pos = (W / 2, H * ypos)
    shadow = Image.new("RGBA", (W, H))
    ImageDraw.Draw(shadow).multiline_text(pos, body, font=font, fill=(0, 0, 0, 230), anchor="mm", align="center",
                                          spacing=18, stroke_width=6, stroke_fill=(0, 0, 0, 230))
    layer = Image.alpha_composite(layer, shadow.filter(ImageFilter.GaussianBlur(12)))
    ImageDraw.Draw(layer).multiline_text(pos, body, font=font, fill="white", anchor="mm", align="center", spacing=18)
    return layer


def with_text(im, layer, alpha):
    if alpha <= 0:
        return im
    mask = layer.getchannel("A").point(lambda v: int(v * min(alpha, 1)))
    im = im.copy()
    im.paste(layer.convert("RGB"), (0, 0), mask)
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("photos", help="photo folder (sorted by file name) or a single file")
    ap.add_argument("song")
    ap.add_argument("--start", default="0", help="where in the song to start, e.g. 0:42")
    ap.add_argument("--len", type=float, default=20)
    ap.add_argument("--beats", type=int, default=4, help="beats per photo")
    ap.add_argument("--title", default="")
    ap.add_argument("--end", default="")
    ap.add_argument("--text-y", type=float, default=.17, help="text height: 0 top, 1 bottom. Keep faces clear")
    ap.add_argument("--focus", default="", help='close-ups for a single photo: "0.4,0.5 0.6,0.5" (x,y of faces on the canvas)')
    ap.add_argument("--font", default="", help="custom .ttf font")
    ap.add_argument("--out", default="reel.mp4")
    a = ap.parse_args()

    if Path(a.out).exists():
        raise SystemExit(f"{a.out} already exists, choose another name with --out")
    src = Path(a.photos)
    for p in (src, Path(a.song)):
        if not p.exists():
            raise SystemExit(f"Not found: {p}")
    for text in (a.title, a.end):
        odd = re.findall(r"[^\w\s.,!?;:()«»„“”\"'’%&+/@#*…–—-]", text)
        if odd:
            raise SystemExit(f"The font cannot show {' '.join(odd)}: remove it from the text")
    font = a.font or next((f for f in FONTS if Path(f).exists()), "")
    if not Path(font).is_file():
        raise SystemExit("No font found, pass one with --font")
    every = [src] if src.is_file() else [p for p in src.iterdir() if p.is_file()]
    # 2.jpg before 10.jpg
    every.sort(key=lambda p: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", p.name)])
    files = [p for p in every if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    if len(files) < len(every):
        print("Skipped (convert iPhone HEIC to JPG first):", ", ".join(p.name for p in every if p not in files))
    if not files:
        raise SystemExit("No photos found")
    start = seconds(a.start)
    y = load_audio(a.song, start, a.len)
    length = min(a.len, len(y) / SR)
    bpm, beats, first = find_beats(y, a.beats)
    cuts = [0.0] + [b for b in beats[first::a.beats] if .8 < b < length - 1.2] + [length]
    print(f"Tempo {bpm:.1f} BPM, {len(cuts) - 1} shots, {len(files)} photos, {length:.1f} s")
    if len(files) > len(cuts) - 1:
        print(f"Warning: {len(files) - len(cuts) + 1} photos will not fit. Lower --beats or raise --len")

    images = [canvas(f) for f in files[:len(cuts) - 1]]
    title, end = text_layer(a.title, a.text_y, font), text_layer(a.end, a.text_y, font)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-ss", str(start), "-t", str(length), "-i", a.song,
                            "-map", "0:v", "-map", "1:a", "-af", f"afade=t=out:st={length - 1}:d=1",
                            "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-pix_fmt", "yuv420p",
                            "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", a.out],
                           stdin=subprocess.PIPE)

    shots = list(SHOTS)
    for k, point in enumerate(a.focus.split()):   # wide, close-up, wide, close-up...
        x, yy = map(float, point.split(","))
        shots.insert(2 * k + 1, (1.5, 1.6, x, yy))

    def shot(i, t, pulse):
        n = len(images)
        # when a photo repeats, use a different framing
        k = (t - cuts[i]) / (cuts[i + 1] - cuts[i] + FADE)
        return frame(images[i % n], shots[(i + i // n if n > 1 else i) % len(shots)], k, pulse)

    i = 0
    for f in range(int(length * FPS)):
        t = f / FPS
        while i < len(cuts) - 2 and t >= cuts[i + 1]:
            i += 1
        past = beats[beats <= t]
        pulse = np.exp(-(t - past[-1]) * 7) if len(past) else 0
        im = shot(i, t, pulse)
        if i and t - cuts[i] < FADE:
            im = Image.blend(shot(i - 1, t, pulse), im, (t - cuts[i]) / FADE)
        if a.title:
            im = with_text(im, title, min(t / .5, (3.2 - t) / .4))
        if a.end:
            im = with_text(im, end, (t - (length - 3.5)) / .5)
        if length - t < .6:
            im = Image.blend(Image.new("RGB", (W, H)), im, (length - t) / .6)
        enc.stdin.write(im.tobytes())
    enc.stdin.close()
    if enc.wait():
        raise SystemExit("ffmpeg failed")
    print("Done:", a.out)


if __name__ == "__main__":
    main()
