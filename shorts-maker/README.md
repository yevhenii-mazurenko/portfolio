# Shorts Maker: long video → vertical clip with animated captions

Turns any moment of a long video (podcast, stream, gaming video) into a ready-to-post YouTube Short / Reel / TikTok.

## What it does
1. Cuts the fragment you choose (`--start` / `--end`)
2. Transcribes it with Whisper, with timestamps for every word
3. Builds bold captions, 2–3 words at a time, with a small pop-in animation
4. Renders a 1080×1920 video:
   - `--mode blur`: the full frame fits the width and a blurred copy fills the background
   - `--mode crop`: center crop (good for facecam or centered action)
5. Also exports a plain `.srt` subtitle file

## Run
```bash
pip install faster-whisper numpy     # plus ffmpeg in PATH
python shorts.py video.mp4 --start 12:30 --end 13:05 --lang en
```
Supports English, Ukrainian, Russian and other Whisper languages (`--lang auto` detects it).
