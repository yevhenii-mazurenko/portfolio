"""
audio-clean: removes noise and mains hum from a speech recording and transcribes it.

Usage:
  python clean.py recording.wav                 # clean + transcript
  python clean.py recording.wav --no-text       # clean only
  python clean.py recording.wav --strength strong --lang en

Output next to the input file (or in --out):
  <name>_clean.wav, <name>_clean.mp3   cleaned audio
  <name>.txt   transcript with [mm:ss] timestamps, uncertain parts marked [?]
               (by default the ORIGINAL audio is transcribed, see --text-from-clean)
  <name>.srt   subtitles
  <name>.docx  the same transcript as a Word document

Requires: ffmpeg on PATH, numpy, faster-whisper (only for the transcript).
"""
import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import numpy as np

SR = 16000  # analysis sample rate (not the output rate)

STRENGTH = {          # nr: how many dB of noise reduction
    "light": 10,
    "normal": 16,
    "strong": 24,
}


def die(msg):
    raise SystemExit("Error: " + msg)


def ffmpeg_ok():
    try:
        subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        die("ffmpeg not found. Install it and add it to PATH.")


def load_mono(path, sr=SR):
    """Decodes any audio/video file to mono float32 via ffmpeg."""
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1",
         "-ar", str(sr), "-f", "f32le", "-"],
        capture_output=True)
    if p.returncode != 0:
        die(f"ffmpeg could not read {path}:\n{p.stderr.decode(errors='ignore')[-600:]}")
    y = np.frombuffer(p.stdout, dtype=np.float32)
    if y.size < sr:
        die("the recording is shorter than 1 second or empty.")
    return y


def frame_db(y, sr=SR, win=0.02):
    n = int(sr * win)
    k = y.size // n
    fr = y[:k * n].reshape(k, n)
    rms = np.sqrt(np.mean(fr ** 2, axis=1) + 1e-12)
    return 20 * np.log10(rms + 1e-12)


def analyze(y, sr=SR):
    """Noise level, speech level, 50/60 Hz hum, the quietest stretch."""
    db = frame_db(y, sr)
    noise = float(np.percentile(db, 10))
    speech = float(np.percentile(db, 95))

    # Hum: peaks at 50/100/150 or 60/120/180 Hz relative to neighbouring bins.
    n = min(y.size, sr * 60)
    spec = np.abs(np.fft.rfft(y[:n] * np.hanning(n))) ** 2
    freqs = np.fft.rfftfreq(n, 1 / sr)

    def peak(f):
        band = (freqs > f - 2) & (freqs < f + 2)
        side = ((freqs > f - 15) & (freqs < f - 5)) | ((freqs > f + 5) & (freqs < f + 15))
        return 10 * np.log10(spec[band].max() / (np.median(spec[side]) + 1e-20) + 1e-20)

    hum = None
    for base in (50, 60):
        score = np.mean([peak(base * h) for h in (1, 2, 3)])
        if score > 12 and (hum is None or score > hum[1]):
            hum = (base, float(score))
    if hum:
        # notch only the harmonics that actually stick out, so the voice is not hurt
        harmonics = [h for h in range(1, 9) if peak(hum[0] * h) > 10]
        hum = (hum[0], hum[1], harmonics)

    # The quietest 0.6 s window: the noise "fingerprint" is taken from it.
    w = int(0.6 / 0.02)
    if db.size > w:
        csum = np.convolve(db, np.ones(w) / w, mode="valid")
        start = int(np.argmin(csum)) * 0.02
    else:
        start = 0.0
    return {"noise_db": noise, "speech_db": speech, "snr_db": speech - noise,
            "hum": hum, "quiet_start": start, "quiet_len": 0.6}


def build_filter(info, strength):
    nr = STRENGTH[strength]
    nf = max(-80, min(-20, round(info["noise_db"])))
    pre = ["highpass=f=70"]
    if info["hum"]:
        base, _, harmonics = info["hum"]
        for h in harmonics:
            pre.append(f"equalizer=f={base * h}:t=q:w=12:g=-30")
    pre = ",".join(pre)
    qs, ql = info["quiet_start"], info["quiet_len"]
    # Trick: put a copy of the quiet stretch in front, let afftdn learn the noise
    # profile from it (sn start/stop), then cut the copy off again.
    graph = (
        f"[0:a]{pre},asplit=2[a][b];"
        f"[b]atrim=start={qs}:duration={ql},asetpts=PTS-STARTPTS[q];"
        f"[q][a]concat=n=2:v=0:a=1,"
        f"asendcmd=c='0.0 afftdn sn start; {ql - 0.05:.2f} afftdn sn stop',"
        f"afftdn=nr={nr}:nf={nf}:tn=1,"
        f"atrim=start={ql},asetpts=PTS-STARTPTS,"
        f"lowpass=f=9000,"
        f"loudnorm=I=-16:TP=-1.5:LRA=11[out]"
    )
    return graph


def clean(src, dst_wav, info, strength):
    graph = build_filter(info, strength)
    p = subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter_complex", graph,
         "-map", "[out]", "-ac", "1", "-ar", "48000", str(dst_wav)],
        capture_output=True)
    if p.returncode != 0:
        die("ffmpeg failed while cleaning:\n" + p.stderr.decode(errors="ignore")[-800:])
    mp3 = dst_wav.with_suffix(".mp3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(dst_wav),
                    "-b:a", "160k", str(mp3)], check=True)
    return mp3


def ts(sec, srt=False):
    sec = max(0.0, sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if srt:
        return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
    return f"{int(h)}:{int(m):02d}:{int(s):02d}" if h else f"{int(m):02d}:{int(s):02d}"


# On silence and noise Whisper sometimes "adds" credits from the subtitles it was
# trained on. The patterns are in English and Russian (the most common cases).
HALLUCINATION = re.compile(
    r"(Subtitles by|Thanks for watching|Thank you for watching|Please subscribe|"
    r"Amara\.org|"
    r"Редактор субтитров|Корректор|Субтитры (сделал|создавал|подготовил)|"
    r"Продолжение следует|Спасибо за просмотр|Подписывайтесь на канал|DimaTorzok|Субтитры:)",
    re.IGNORECASE)


def transcribe(wav, lang, model_name):
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        die("the transcript needs faster-whisper (pip install faster-whisper), or use --no-text.")
    model = WhisperModel(model_name, device="cpu", compute_type="int8")
    # Decode with ffmpeg ourselves: works for any format and any PyAV version.
    segs, meta = model.transcribe(load_mono(wav), language=lang, vad_filter=True,
                                  beam_size=5, condition_on_previous_text=False)
    out = []
    for s in segs:
        text = HALLUCINATION.split(s.text)[0].strip()   # drop from the "credits" to segment end
        if not re.search(r"\w", text):
            continue  # the whole segment was a hallucinated credit line
        unsure = s.avg_logprob < -1.0 or s.compression_ratio > 2.4 or s.no_speech_prob > 0.6
        out.append({"start": s.start, "end": s.end, "text": text, "unsure": unsure})
    return out, meta.language


def write_txt(segs, path, plain=False):
    lines = []
    for s in segs:
        mark = " [?]" if s["unsure"] else ""
        lines.append(s["text"] + mark if plain else f"[{ts(s['start'])}] {s['text']}{mark}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_srt(segs, path):
    blocks = [f"{i}\n{ts(s['start'], True)} --> {ts(s['end'], True)}\n{s['text']}\n"
              for i, s in enumerate(segs, 1)]
    path.write_text("\n".join(blocks), encoding="utf-8")


def write_docx(segs, path, title):
    """Minimal .docx without third-party libraries (opens in Word and LibreOffice)."""
    body = [f'<w:p><w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">{escape(title)}'
            f'</w:t></w:r></w:p>']
    for s in segs:
        mark = "  [?]" if s["unsure"] else ""
        body.append(f'<w:p><w:r><w:rPr><w:color w:val="888888"/></w:rPr>'
                    f'<w:t xml:space="preserve">[{ts(s["start"])}] </w:t></w:r>'
                    f'<w:r><w:t xml:space="preserve">{escape(s["text"] + mark)}</w:t></w:r></w:p>')
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           f'<w:body>{"".join(body)}</w:body></w:document>')
    ct = ('<?xml version="1.0" encoding="UTF-8"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)


def main():
    ap = argparse.ArgumentParser(description="Speech denoising + transcript")
    ap.add_argument("input", help="audio or video (wav, mp3, m4a, ogg, mp4...)")
    ap.add_argument("--out", help="output folder (default: next to the input)")
    ap.add_argument("--strength", choices=STRENGTH, default="normal",
                    help="noise reduction strength: light / normal / strong")
    ap.add_argument("--no-text", action="store_true", help="skip the transcript")
    ap.add_argument("--lang", default=None, help="speech language (en, de, uk, ru...); auto-detected by default")
    ap.add_argument("--model", default="small", help="Whisper model: base / small / medium")
    ap.add_argument("--plain", action="store_true", help="txt without timestamps")
    ap.add_argument("--text-from-clean", action="store_true",
                    help="transcribe the cleaned audio (default: the original; Whisper is "
                         "usually more accurate on it, denoising leaves artefacts)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    src = Path(a.input)
    if not src.is_file():
        die(f"file not found: {src}")
    ffmpeg_ok()
    out = Path(a.out) if a.out else src.parent
    out.mkdir(parents=True, exist_ok=True)
    stem = src.stem

    info = analyze(load_mono(src))
    if info["speech_db"] < -60:
        die("the recording is almost silent (nothing above -60 dB). Is it the right file?")
    hum = f"{info['hum'][0]} Hz" if info["hum"] else "none"
    print(f"Before: noise {info['noise_db']:.1f} dB, speech {info['speech_db']:.1f} dB, "
          f"margin {info['snr_db']:.1f} dB, hum: {hum}")
    if info["snr_db"] < 6:
        print("Warning: speech is almost buried in noise, cleaning may leave artefacts. "
              "Try --strength light if the voice sounds 'underwater'.")

    wav = out / f"{stem}_clean.wav"
    mp3 = clean(src, wav, info, a.strength)
    after = analyze(load_mono(wav))
    print(f"After:  noise {after['noise_db']:.1f} dB, speech {after['speech_db']:.1f} dB, "
          f"margin {after['snr_db']:.1f} dB")
    print(f"Done: {wav.name}, {mp3.name}")

    report = {"before": info, "after": after, "strength": a.strength}
    if not a.no_text:
        print(f"Transcribing (Whisper {a.model})...")
        segs, lang = transcribe(wav if a.text_from_clean else src, a.lang, a.model)
        if not segs:
            print("No speech found.")
        else:
            write_txt(segs, out / f"{stem}.txt", a.plain)
            write_srt(segs, out / f"{stem}.srt")
            write_docx(segs, out / f"{stem}.docx", f"Transcript: {src.name}")
            n_unsure = sum(s["unsure"] for s in segs)
            print(f"Language: {lang}. Segments: {len(segs)}, uncertain [?]: {n_unsure}. "
                  f"Files: {stem}.txt, {stem}.srt, {stem}.docx")
            print("Tip: proofread the Whisper text against the audio, especially the [?] parts.")
        report["language"] = lang
    (out / f"{stem}_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=1, default=float), encoding="utf-8")


if __name__ == "__main__":
    main()
