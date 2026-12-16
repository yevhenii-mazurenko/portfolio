"""
Demo for audio-clean: builds a "bad" recording and measures how much cleaning helps.

1. Speaks a text with a Windows voice (Microsoft Zira, en-US) -> demo/reference.wav
   (or use your own clean recording: --speech file.wav --text "what is said")
2. Mixes in 50 Hz hum with harmonics, fan-like noise and low rumble -> demo/noisy.wav
3. Runs clean.py and reports, against the clean original:
   - how much louder speech is than what is heard in the pauses, before and after;
   - word error rate (WER) of the transcript from the original vs the cleaned audio;
   - demo/spectrogram.png (top: noisy, bottom: cleaned).

Run: python make_demo.py [--snr 5]
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
DEMO = HERE / "demo"
SR = 48000

TEXT = ("Good afternoon. This is a test recording to check the noise reduction. "
        "The meeting is moved to Thursday at ten in the morning. "
        "Please prepare the November report and a list of questions about the budget. "
        "If anything changes, I will write in advance. "
        "The address is the same, second floor, meeting room number three. Thank you, see you there.")


def tts(text, path):
    ps = ("Add-Type -AssemblyName System.Speech;"
          "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$s.SelectVoice('Microsoft Zira Desktop');$s.Rate=0;"
          f"$s.SetOutputToWaveFile('{path}');"
          f"$s.Speak('{text}');$s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)


def load(path, sr=SR):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(sr),
                        "-f", "f32le", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, dtype=np.float32).copy()


def save(y, path, sr=SR):
    pcm = (np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1",
                    "-i", "-", str(path)], input=pcm, check=True)


def make_noise(n, sr=SR, seed=1):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / sr
    hum = sum(a * np.sin(2 * np.pi * 50 * h * t) for h, a in [(1, 1), (2, .6), (3, .45), (4, .2), (5, .12)])
    f = np.fft.rfftfreq(n, 1 / sr)
    spec = np.fft.rfft(rng.standard_normal(n))
    spec[1:] /= np.sqrt(f[1:])                      # pink noise
    spec *= 1 / (1 + (f / 4000) ** 2)               # duller highs, like a fan
    fan = np.fft.irfft(spec, n)
    fan /= np.std(fan)
    rumble = np.sin(2 * np.pi * 23 * t + 0.3 * np.sin(2 * np.pi * .4 * t))
    noise = .35 * hum / np.std(hum) + 1.0 * fan + .3 * rumble
    return noise / np.std(noise)


def align(ref, test):
    """Shifts test onto ref (the filters add a small delay)."""
    n = min(ref.size, test.size)
    ref, test = ref[:n], test[:n]
    corr = np.fft.irfft(np.fft.rfft(ref, 2 * n) * np.conj(np.fft.rfft(test, 2 * n)))
    lag = int(np.argmax(np.concatenate([corr[-2000:], corr[:2000]]))) - 2000
    return ref, np.roll(test, lag)


def speech_vs_pauses(ref, test, sr=SR):
    """How many dB speech is louder than what is heard in the pauses (pauses taken from ref).
    A waveform SNR would be unfair here: filters shift phase, which the ear does not hear."""
    ref, test = align(ref, test)
    n = int(sr * 0.02)
    k = ref.size // n
    r = np.sqrt(np.mean(ref[:k * n].reshape(k, n) ** 2, axis=1))
    t = np.mean(test[:k * n].reshape(k, n) ** 2, axis=1)
    speech = r > r.max() * 10 ** (-30 / 20)
    pause = r < 1e-5
    return 10 * np.log10(t[speech].mean() / (t[pause].mean() + 1e-20))


NUM = {"0": "zero", "1": "one", "2": "two", "3": "three", "4": "four", "5": "five",
       "6": "six", "7": "seven", "8": "eight", "9": "nine", "10": "ten"}


def words(s):
    return [NUM.get(w, w) for w in re.findall(r"[a-z0-9']+", s.lower())]


def wer(ref, hyp):
    r, h = words(ref), words(hyp)
    d = np.arange(len(h) + 1)
    for i in range(1, len(r) + 1):
        prev, d[0] = d.copy(), i
        for j in range(1, len(h) + 1):
            d[j] = min(prev[j] + 1, d[j - 1] + 1, prev[j - 1] + (r[i - 1] != h[j - 1]))
    return d[len(h)] / max(1, len(r))


def whisper_text(path, lang):
    sys.path.insert(0, str(HERE))
    from clean import transcribe          # same hallucination filter as clean.py
    segs, _ = transcribe(path, lang, "small")
    return " ".join(x["text"] for x in segs)


def spectrogram(wav, png):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-lavfi",
                    "showspectrumpic=s=1000x260:legend=0:scale=log:color=viridis:stop=5000:drange=90",
                    str(png)], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--snr", type=float, default=5.0, help="SNR of the noisy recording, dB")
    ap.add_argument("--speech", help="your own clean speech recording instead of Windows TTS")
    ap.add_argument("--text", help="what is said in --speech (for WER)")
    ap.add_argument("--lang", default="en")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    DEMO.mkdir(exist_ok=True)

    text = a.text or TEXT
    if a.speech:
        ref = load(a.speech)
    else:
        raw = DEMO / "_tts.wav"
        tts(TEXT, raw)
        ref = load(raw)
        raw.unlink()
    ref = np.concatenate([np.zeros(SR), ref, np.zeros(SR)])   # pauses at start and end
    ref = 0.3 * ref / np.max(np.abs(ref))
    save(ref, DEMO / "reference.wav")

    noise = make_noise(ref.size)
    speech_rms = np.sqrt(np.mean(ref[np.abs(ref) > 1e-4] ** 2))
    noisy = ref + noise * speech_rms / 10 ** (a.snr / 20)
    noisy *= 0.9 / np.max(np.abs(noisy))
    save(noisy, DEMO / "noisy.wav")

    subprocess.run([sys.executable, str(HERE / "clean.py"), str(DEMO / "noisy.wav"),
                    "--out", str(DEMO), "--lang", a.lang], check=True)

    cleaned = load(DEMO / "noisy_clean.wav")
    print("\n=== Check against the clean original ===")
    print(f"Speech above pauses: noisy {speech_vs_pauses(ref, noisy):5.1f} dB, "
          f"cleaned {speech_vs_pauses(ref, cleaned):5.1f} dB")
    spectrogram(DEMO / "noisy.wav", DEMO / "_a.png")
    spectrogram(DEMO / "noisy_clean.wav", DEMO / "_b.png")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(DEMO / "_a.png"), "-i", str(DEMO / "_b.png"),
                    "-lavfi", "[0][1]vstack=inputs=2", "-frames:v", "1", str(DEMO / "spectrogram.png")],
                   check=True)
    (DEMO / "_a.png").unlink()
    (DEMO / "_b.png").unlink()
    t_orig = (DEMO / "noisy.txt").read_text(encoding="utf-8")      # clean.py: from the original
    t_orig = re.sub(r"\[\d\d:\d\d\]|\[\?\]", "", t_orig)
    t_clean = whisper_text(DEMO / "noisy_clean.wav", a.lang)
    print(f"WER, transcript of the noisy original: {wer(text, t_orig):.0%}")
    print(f"WER, transcript of the cleaned audio:  {wer(text, t_clean):.0%}")
    print("\nFrom original:", " ".join(t_orig.split()))
    print("From cleaned: ", " ".join(t_clean.split()))


if __name__ == "__main__":
    main()
