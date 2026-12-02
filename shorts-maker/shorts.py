"""Long video -> vertical Short (9:16) with burned-in word-by-word captions.

Pipeline: cut the fragment -> transcribe with faster-whisper (word timestamps)
-> build styled ASS captions (2-3 words at a time) -> render 1080x1920 with ffmpeg.
Also writes a plain .srt for the clip.

Usage:
    python shorts.py input.mp4 --start 01:23 --end 02:05
    python shorts.py input.mp4 --start 83 --end 125 --mode crop --lang ru --out clip.mp4

--mode blur  (default) whole frame fits the width, blurred copy fills the background
--mode crop  center crop to 9:16 (good for facecam / centered action)
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def parse_time(s: str) -> float:
    parts = [float(p) for p in str(s).split(":")]
    t = 0.0
    for p in parts:
        t = t * 60 + p
    return t


def ts_srt(t):
    ms = int(round(t * 1000)); h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); s, ms = divmod(ms, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def ts_ass(t):
    cs = int(round(t * 100)); h, cs = divmod(cs, 360000); m, cs = divmod(cs, 6000); s, cs = divmod(cs, 100)
    return f"{h}:{m:02}:{s:02}.{cs:02}"


def transcribe(ffmpeg, src, start, end, model_name, lang):
    import numpy as np
    from faster_whisper import WhisperModel
    pcm = subprocess.run([ffmpeg, "-nostdin", "-v", "error", "-ss", str(start), "-to", str(end), "-i", str(src),
                          "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    audio = np.frombuffer(pcm, np.int16).astype(np.float32) / 32768.0
    try:
        model = WhisperModel(model_name, device="cuda", compute_type="float16")
    except Exception:
        model = WhisperModel(model_name, device="cpu", compute_type="int8")
    segs, info = model.transcribe(audio, language=None if lang == "auto" else lang,
                                  word_timestamps=True, vad_filter=True, beam_size=5)
    words = [w for s in segs for w in (s.words or []) if w.word.strip()]
    print(f"language={info.language}, {len(words)} words", file=sys.stderr)
    return words


def chunk_words(words, max_words=3, max_dur=1.4):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words or w.end - cur[0].start > max_dur
                    or cur[-1].word.strip()[-1:] in ".?!,"):
            chunks.append(cur); cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return [(c[0].start, c[-1].end, " ".join(w.word.strip() for w in c)) for c in chunks]


ASS_HEADER = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,Arial Black,92,&H00FFFFFF,&H0000FFFF,&H00000000,&H64000000,1,0,0,0,100,100,0,0,1,7,3,2,60,60,560,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""


def write_captions(chunks, ass_path, srt_path):
    ev, srt = [], []
    for i, (a, b, text) in enumerate(chunks, 1):
        b = max(b, a + 0.25)
        # small pop-in animation, text upper-cased for Shorts look
        ev.append(f"Dialogue: 0,{ts_ass(a)},{ts_ass(b)},Cap,,0,0,0,,"
                  r"{\fscx85\fscy85\t(0,90,\fscx100\fscy100)}" + text.upper())
        srt += [str(i), f"{ts_srt(a)} --> {ts_srt(b)}", text, ""]
    ass_path.write_text(ASS_HEADER + "\n".join(ev) + "\n", encoding="utf-8")
    srt_path.write_text("\n".join(srt), encoding="utf-8")


def render(ffmpeg, src, start, end, ass_name, workdir, out, mode):
    if mode == "crop":
        vf = "crop=ih*9/16:ih,scale=1080:1920,setsar=1"
    else:
        vf = ("split[a][b];[a]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,boxblur=25:2[bg];"
              "[b]scale=1080:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")
    vf += f",subtitles={ass_name}"
    cmd = [ffmpeg, "-y", "-v", "error", "-stats", "-ss", str(start), "-to", str(end), "-i", str(src),
           "-filter_complex", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
           "-c:a", "aac", "-b:a", "160k", "-r", "30", "-movflags", "+faststart", str(out)]
    subprocess.run(cmd, check=True, cwd=workdir)  # cwd so the subtitles filter gets a plain relative path


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("input")
    p.add_argument("--start", required=True, help="seconds or mm:ss / hh:mm:ss")
    p.add_argument("--end", required=True)
    p.add_argument("--mode", choices=["blur", "crop"], default="blur")
    p.add_argument("--lang", default="auto")
    p.add_argument("--model", default="small")
    p.add_argument("--out", default=None)
    a = p.parse_args()

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        sys.exit("ffmpeg not found in PATH")
    src = Path(a.input).resolve()
    start, end = parse_time(a.start), parse_time(a.end)
    if end <= start:
        sys.exit("--end must be after --start")
    out = Path(a.out).resolve() if a.out else src.with_name(f"{src.stem}_short_{int(start)}-{int(end)}.mp4")

    words = transcribe(ffmpeg, src, start, end, a.model, a.lang)
    chunks = chunk_words(words)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        write_captions(chunks, tmp / "caps.ass", out.with_suffix(".srt"))
        render(ffmpeg, src, start, end, "caps.ass", tmp, out, a.mode)
    print(f"Done: {out}\n      {out.with_suffix('.srt')}")


if __name__ == "__main__":
    main()
