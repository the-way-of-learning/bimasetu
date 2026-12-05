#!/bin/sh
# Launches headless Chrome for snapshots, with $1 (a WAV in audio/) as the microphone.
# Pass "loop" as $2 to loop the clip; by default it plays once per capture.
cd "$(dirname "$0")" || exit 1
W=$(cygpath -w "$PWD")
CLIP="$W\\audio\\$1"
[ "$2" = "loop" ] || CLIP="$CLIP%noloop"
exec "/c/Program Files/Google/Chrome/Application/chrome.exe" --headless=new --remote-debugging-port=9333 \
  --user-data-dir="$W\\chrome-profile" --use-fake-ui-for-media-stream --use-fake-device-for-media-stream \
  "--use-file-for-fake-audio-capture=$CLIP" --autoplay-policy=no-user-gesture-required \
  --hide-scrollbars --no-first-run --window-size=1600,900 about:blank
