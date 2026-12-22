#!/usr/bin/env bash
# contact_sheet.sh - label + tile frames from many clips/images so you can pick shots by eye.
#   contact_sheet.sh OUT_DIR file1.mp4 file2.jpg ...   ->  OUT_DIR/S00.png S01.png ... (8 files per sheet, 4 frames each)
# Look at each sheet with an image viewer/Read tool. Labels show filename + duration.
set -euo pipefail
OUT="$1"; shift
mkdir -p "$OUT/strips"
FONT=""
for f in /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf /usr/share/fonts/dejavu/DejaVuSans.ttf /Library/Fonts/Arial.ttf /System/Library/Fonts/Supplemental/Arial.ttf; do
  [ -f "$f" ] && FONT="$f" && break
done
strips=()
for f in "$@"; do
  base=$(basename "$f"); id="${base%.*}"
  label=$(printf '%s' "$id" | tr -c 'A-Za-z0-9._-' '_' | cut -c1-40)
  s="$OUT/strips/$id.png"
  vid=$(ffprobe -v error -select_streams v -show_entries stream=codec_name -of csv=p=0 "$f" 2>/dev/null | head -1 || true)
  dur=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f" 2>/dev/null | head -1 || true)
  case "${dur:-N/A}" in N/A|"") dur="" ;; esac
  isvideo=""; [ -n "$dur" ] && [ -n "$vid" ] && case "$f" in *.jpg|*.jpeg|*.png|*.tif*|*.webp) ;; *) isvideo=1 ;; esac
  txt="$label"; [ -n "$dur" ] && [ -n "$isvideo" ] && txt="$label $(printf '%.1f' "$dur")s"
  dt=""; [ -n "$FONT" ] && dt=",drawtext=fontfile=$FONT:text='$txt':x=4:y=4:fontsize=14:fontcolor=yellow:box=1:boxcolor=black"
  if [ -n "$isvideo" ]; then   # video: 4 evenly spaced frames
    rate=$(python3 -c "print(4/float('$dur')*0.98)")
    ffmpeg -v error -y -i "$f" -vf "fps=$rate,scale=240:180:force_original_aspect_ratio=decrease,pad=240:180:(ow-iw)/2:(oh-ih)/2$dt,tile=4x1" -frames:v 1 "$s" || continue
  else                         # still image: one frame, padded to the same strip width
    ffmpeg -v error -y -i "$f" -vf "scale=240:180:force_original_aspect_ratio=decrease,pad=960:180:0:0$dt" -frames:v 1 "$s" || continue
  fi
  strips+=("$s")
done
n=${#strips[@]}; k=0
while [ $k -lt $n ]; do
  grp=("${strips[@]:$k:8}"); args=(); fc=""
  for i in "${!grp[@]}"; do args+=(-i "${grp[$i]}"); fc+="[$i:v]"; done
  if [ ${#grp[@]} -eq 1 ]; then cp "${grp[0]}" "$OUT/S$(printf %02d $((k/8))).png"
  else ffmpeg -v error -y "${args[@]}" -filter_complex "${fc}vstack=${#grp[@]}" "$OUT/S$(printf %02d $((k/8))).png"; fi
  k=$((k+8))
done
echo "wrote $(ls "$OUT"/S*.png | wc -l) sheet(s) in $OUT for $n files"
