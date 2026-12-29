#!/bin/sh
# Draws every picture of the README again: the real app, hidden, on invented data, then its frames.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
native=$here/../../native
build=$here/build
kit=${HIDDEN_KIT:-$HOME/Code/personal/apps/gambeterm-blood/scripts}
PATH=$HOME/.blood/bin:$PATH
for source in hidden.m hidden_proof.swift; do
  [ -f "$kit/$source" ] || { echo "render: $kit/$source is missing; set HIDDEN_KIT to the scripts folder of gambeterm-blood" >&2; exit 69; }
done

# Blood wants every package of a workspace as a real folder below it, so this one is a copy.
mkdir -p "$build/work/pictures" "$build/bin" "$build/pictures"
rsync -a --delete --exclude build --exclude check --exclude parity "$native/app" "$native/pkg" "$build/work/"
cp "$here"/capture/* "$native/app/check/keys.m" "$native/app/check/system.m" "$build/work/pictures/"
sed 's#"app/check", #"pictures", #; s#"pkg/rank/tools", ##' "$native/workspace.blood" > "$build/work/workspace.blood"
cp "$native/package.lock" "$build/work/"
(cd "$build/work" && blood --db "$build/store" build --release smallcast.pictures.main -o "$build/smallcast-pictures")

# The other apps of this Mac must not be in a picture, so the app may not list /Applications.
clang -O2 -fobjc-arc -dynamiclib -framework AppKit -o "$build/hidden.dylib" "$kit/hidden.m" \
  '-DALSO_REFUSED="(literal \"/x\"))(deny file-read-data (literal \"/Applications\"))(deny process-exec "'
[ "$build/hidden-proof" -nt "$kit/hidden_proof.swift" ] || swiftc -suppress-warnings -O -o "$build/hidden-proof" "$kit/hidden_proof.swift"
for picture in "$here"/pictures/*.svg; do sips -s format png "$picture" --out "$build/pictures/$(basename "$picture" .svg).png" > /dev/null; done
sh "$native/app/check/stand_ins.sh" "$build/bin"

for look in dark light; do
  for zoom in 1.0 1.2 1.6; do
    home=$(mktemp -d)
    shots=$build/shots/$look-$zoom
    rm -rf "$shots"; mkdir -p "$shots"
    sh "$here/home.sh" "$home" "$build/bin" "$build/pictures" "$zoom"
    # Without /usr/bin in PATH the real osascript, open and gh cannot be reached.
    "$build/hidden-proof" /usr/bin/env HOME="$home" PATH="$build/bin:/bin" DYLD_INSERT_LIBRARIES="$build/hidden.dylib" "$build/smallcast-pictures" "$look" "$shots"
    rm -rf "$home"
  done
done

film=$(find "$build/shots/dark-1.0" -name 'film-*.png' | wc -l | tr -d ' ')
frames=$build/frames
rm -rf "$frames"; mkdir -p "$frames"
sed "s#= FRAMES#= { page: 'file://$here/frames.html', out: '$frames', film: $film }#" "$here/frames.js" > "$build/frames.js"
port=${ARDIA_RENDER_PORT:-9377}
"$HOME/bin/hidden-ardia" start "$build/browser" "$port"
trap '"$HOME/bin/hidden-ardia" stop "$build/browser"' EXIT
ardia browse --port "$port" script --close "$build/frames.js"

assets=$here/../assets
for look in dark light; do
  for name in banner files snippets clipboard agents pulls screenshots; do
    cwebp -quiet -lossless -z 9 "$frames/$look-$name.png" -o "$assets/$name-$look.webp"
  done
  # The finished word comes first, as a paused animation shows only its first picture.
  awk -v film="$film" -v look="$look" 'BEGIN {
    for (n = 0; n <= film; n++) {
      i = (n + 5) % film
      s = i == 0 ? 1 : i < 5 ? 0.18 : i == 5 ? 1.6 : i < film - 2 ? 0.25 : i == film - 2 ? 0.9 : 2
      printf "file %s-film-%d.png\n", look, i
      if (n < film) printf "duration %s\n", s
    }
  }' > "$frames/$look.txt"
  ffmpeg -v error -y -f concat -i "$frames/$look.txt" -fps_mode passthrough \
    -vf 'split[a][b];[a]palettegen=stats_mode=full[p];[b][p]paletteuse=dither=none:diff_mode=rectangle' "$assets/demo-$look.gif"
done
magick "$frames/dark-social.png" -strip -define png:compression-level=9 "$assets/social-preview.png"
ls -l "$assets"
