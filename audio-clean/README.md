# audio-clean: speech denoising + transcript

Cleans a speech recording (background noise, 50/60 Hz mains hum, uneven loudness) and
turns it into text with timestamps: `.txt`, `.srt` and `.docx`.

![Spectrogram: top = noisy input, bottom = cleaned](demo/spectrogram.png)

*Top: noisy input. Bottom: after cleaning. The pauses go dark and the hum line disappears.*
Listen: [before](demo/noisy.mp3) / [after](demo/noisy_clean.mp3) ·
transcript: [noisy.txt](demo/noisy.txt)

## Usage

Needs Python 3.10+, `numpy`, `faster-whisper` (for the transcript) and ffmpeg on PATH.

```bash
pip install numpy faster-whisper
python clean.py recording.wav
```

| Option | What it does |
|---|---|
| `--strength light\|normal\|strong` | noise reduction strength; use `light` if the voice sounds "underwater" |
| `--lang en` | speech language if known (otherwise auto-detected) |
| `--model small\|base\|medium` | Whisper model, `small` by default |
| `--no-text` / `--plain` | clean only / transcript without timestamps |
| `--text-from-clean` | transcribe the cleaned audio instead of the original (see results below) |
| `--out folder` | where to write the results |

Output: `name_clean.wav` + `name_clean.mp3`, `name.txt` (`[mm:ss]` timestamps, uncertain
parts marked `[?]`), `name.srt`, `name.docx`, `name_report.json` (levels before and after, detected hum).

Any input ffmpeg can read works: wav, mp3, m4a, ogg, or a video file.

## How it works

1. **Analysis:** noise floor (10th percentile of 20 ms frame levels), speech level, mains hum
   found as spectral peaks at 50/100/150 or 60/120/180 Hz, and the quietest 0.6 s stretch.
2. **Hum:** narrow notches only on the harmonics that actually stick out. Notching all of them
   blindly cut into the voice (it showed up as a dark band on the spectrogram).
3. **Noise:** ffmpeg `afftdn`. A copy of the quietest stretch is put in front of the audio so the
   filter can learn the noise profile from it, then the copy is trimmed off again.
4. **Loudness:** `loudnorm` to -16 LUFS, a common target for spoken audio.
5. **Transcript:** faster-whisper with VAD. Known hallucinations are filtered out: on silence and
   noise Whisper sometimes "adds" subtitle credits it saw in training data
   ("Subtitles by ...", and their Russian equivalents).

## Results (`make_demo.py`)

The demo speaks a text with a Windows voice, mixes in 50 Hz hum with harmonics, fan-like
noise and low rumble, cleans it and compares everything with the clean original.
You can also feed it your own clean recording: `--speech file.wav --text "what is said"`.

**Noise in the pauses** (how much louder speech is than what is heard between words):

| Input noise | Before | After |
|---|---|---|
| SNR 5 dB | 6.4 dB | 23.4 dB |
| SNR 0 dB (noise as loud as speech) | 3.1 dB | 13.2 dB |

A waveform SNR is not used on purpose: the filters shift phase, which the ear does not hear
but a sample-by-sample comparison counts as error.

**Transcript accuracy** (word error rate):

| Test | From the noisy original | From the cleaned audio |
|---|---|---|
| English, SNR 5 dB | 0% | 0% |
| English, SNR 0 dB | 2% | 0% |
| Russian, SNR 5 dB | 5% | 7% |
| Russian, SNR 0 dB | 7% | 10% |

Whisper is trained on noisy audio and copes with noise well, while denoising leaves small
artefacts that can confuse it. The effect goes both ways, so by default the transcript is made
from the **original** and the cleaned audio is for listening. On very noisy recordings it is
worth comparing both on a short piece (`--text-from-clean`).

Also tested: mp3 with spaces and non-Latin characters in the file name, an mp4 video as input,
a silent file, a broken file and a missing path (each gives a clear message), and the
`.docx` opens in Word. A 31 s recording takes about 18 s end to end on a laptop CPU,
including loading the `small` model.

## Limits

- Not studio restoration: room echo, clipping and overlapping voices are not removed;
  background music is reduced poorly.
- The demo uses synthetic speech; real phone recordings vary more.
- Whisper output must be proofread against the audio: it can mix up word endings and names,
  and writes numbers as digits.
