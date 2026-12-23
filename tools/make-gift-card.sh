#!/bin/sh
# Renders tools/gift-card.html into every gift card picture the shop asks for: one per amount (product page, cart)
# and the three together (shop card, poster). Needs Google Chrome and ffmpeg.
set -e
cd "$(dirname "$0")/.."
T=$(mktemp -d)
shot(){ "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --user-data-dir="$T/p" --allow-file-access-from-files --hide-scrollbars --window-size=1280,1280 --default-background-color=00000000 --virtual-time-budget=3000 --screenshot="$T/$1.png" "file://$PWD/tools/gift-card.html#$1" 2>/dev/null; }
webp(){ ffmpeg -v error -y -i "$T/$1.png" -vf "scale=$2:-1" -c:v libwebp -quality 86 "$3"; }
for k in set 20 50 100; do
  n=gift-card; [ $k = set ] || n=gift-card-$k
  shot $k; webp $k 1000 "img/cut/$n.webp"; webp $k 560 "img/cut/$n-m.webp"
done
shot set-scene
for s in "-lg 1280" " 640" "-sm 480" "-xs 240"; do webp set-scene "${s##* }" "img/p/gift-card-a${s% *}.webp"; done
