#!/bin/sh
# Renders tools/gift-card.html into every gift card picture the shop asks for. Needs Google Chrome and ffmpeg.
set -e
cd "$(dirname "$0")/.."
T=$(mktemp -d)
shot(){ "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --user-data-dir="$T/p" --allow-file-access-from-files --hide-scrollbars --window-size=1280,1280 --default-background-color=00000000 --virtual-time-budget=3000 --screenshot="$T/$1.png" "file://$PWD/tools/gift-card.html$2" 2>/dev/null; }
shot cut ""; shot scene "?scene"
webp(){ ffmpeg -v error -y -i "$T/$1.png" -vf "$2" -c:v libwebp -quality 86 "$3"; }
webp cut "scale=1000:-1" img/cut/gift-card.webp
webp cut "scale=560:-1" img/cut/gift-card-m.webp
for s in "-lg 1280" " 640" "-sm 480" "-xs 240"; do n=${s% *}; webp scene "scale=${s##* }:-1" "img/p/gift-card-a$n.webp"; done
