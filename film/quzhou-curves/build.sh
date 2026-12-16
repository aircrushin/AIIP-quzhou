#!/bin/sh
# Render the offline screening master and its poster.
set -eu
HERE=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd -P)
PYTHON=${PYTHON:-python3}
mkdir -p "$HERE/out"
work=$(mktemp -d "$HERE/out/build.XXXXXX")
trap 'rm -rf "$work"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
"$PYTHON" "$HERE/score.py" "$work/score.wav"
ffmpeg -nostdin -hide_banner -loglevel error -i "$work/score.wav" \
  -af 'loudnorm=I=-14:TP=-2:LRA=11' -ar 48000 -c:a pcm_s24le "$work/master.wav"
"$PYTHON" "$HERE/render.py" "$work/film.mp4" "$work/master.wav" "$work/poster.jpg"
mv "$work/film.mp4" "$HERE/quzhou-curves.mp4"
mv "$work/poster.jpg" "$HERE/poster.jpg"
printf '%s\n' "$HERE/quzhou-curves.mp4" "$HERE/poster.jpg"
