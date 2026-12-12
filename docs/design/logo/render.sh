#!/usr/bin/env bash
# Render the logo PNGs from the SVG sources in this folder with headless Chrome (no other dependency).
# Each SVG is drawn into a canvas of the exact output size; the canvas is read back as PNG. Run from anywhere:
#   bash docs/design/logo/render.sh
# CHROME may point at another Chrome or Chromium binary.
set -euo pipefail
cd "$(dirname "$0")"
CHROME="${CHROME:-/Applications/Google Chrome.app/Contents/MacOS/Google Chrome}"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

# output png | source svg | width | height
TARGETS="
claimledger-mark-1024.png|claimledger-mark.svg|1024|1024
claimledger-mark-512.png|claimledger-mark.svg|512|512
claimledger-favicon-32.png|claimledger-favicon.svg|32|32
apple-touch-icon-180.png|claimledger-mark-square.svg|180|180
claimledger-lockup-light.png|claimledger-lockup-light.svg|1120|300
claimledger-lockup-dark.png|claimledger-lockup-dark.svg|1120|300
"

echo "$TARGETS" | while IFS='|' read -r out src w h; do
  [ -z "$out" ] && continue
  cp "$src" "$TMP/src.svg"
  cat > "$TMP/page.html" <<EOF
<!DOCTYPE html><html><body><pre id="out"></pre><script>
const img = new Image();
img.onload = () => {
  const c = document.createElement("canvas"); c.width = $w; c.height = $h;
  c.getContext("2d").drawImage(img, 0, 0, $w, $h);
  document.getElementById("out").textContent = "PNG:" + c.toDataURL("image/png").split(",")[1] + ":END";
};
img.src = "src.svg";
</script></body></html>
EOF
  "$CHROME" --headless=new --disable-gpu --allow-file-access-from-files --virtual-time-budget=3000 --dump-dom "file://$TMP/page.html" 2>/dev/null \
    | sed -n 's/.*PNG:\([A-Za-z0-9+\/=]*\):END.*/\1/p' | base64 -d > "$out"
  echo "$out  ${w}x${h}  $(wc -c < "$out" | tr -d ' ') bytes"
done
