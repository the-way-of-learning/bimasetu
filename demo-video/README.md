# BimaSetu demo video

**[bimasetu-demo.mp4](bimasetu-demo.mp4)**: 2:28, 1920×1080, 7 scenes.

The video was built from real screenshots of a sale run through the app with
Gemini (case UW-2212). The narration is a synthetic Windows voice; swap in a
real voice-over before publishing. The story, the full script and the
recording checklist are in [SCRIPT.md](SCRIPT.md).

## What is here

| Path | What it is |
|---|---|
| `bimasetu-demo.mp4` | The rendered video |
| `SCRIPT.md` | Story, scene-by-scene script and voice-over |
| `shots/` | The UI screenshots used in the video (1920×1080; phone views 824×1784) |
| `audio/` | Voice-over per scene (`vo1`–`vo7`) and the customer's clips (`needs`, `confirm`) |
| `tts.ps1` | Generates `audio/` with the built-in Windows speech engine |
| `start-chrome.sh` | Starts headless Chrome with a WAV file as the microphone |
| `cdp.mjs`, `helpers.js` | Small Chrome DevTools Protocol driver used to click through the app and take screenshots |
| `say.py` | Posts one scripted line to a live sale (same analysis path as audio) |
| `render.html` | Draws the video (zooms, highlights, captions, title cards) and records it with the audio |
| `server.py` | Serves this folder and saves the rendered file to `out/` |
| `remux.py` | Turns Chrome's fragmented MP4 into a regular, seekable MP4 |

## Rebuild the video

Needs Chrome, Node and Python; no other downloads. From this folder:

```sh
powershell -File tts.ps1            # only if you change the narration
python server.py &                  # http://127.0.0.1:8765
sh start-chrome.sh confirm.wav &    # headless Chrome on port 9333
node cdp.mjs size 1920 1080 1
node cdp.mjs nav http://127.0.0.1:8765/render.html
node cdp.mjs eval "await window.ready; return await record()"   # real time, ~2.5 min
python remux.py out/bimasetu-demo.mp4 bimasetu-demo.mp4
```

To preview one frame without recording, open `render.html?t=72`. Scene
timings, captions and highlight boxes are the `SCENES`, `SEGS` and `AUDIO`
lists at the top of `render.html`.
