"""Put the Platane/snk output on the same dark rounded card as the rest of the profile."""
import re
import sys

path = sys.argv[1]
svg = open(path, encoding="utf-8").read()
m = re.search(r"<svg\b[^>]*>", svg)
vb = re.search(r'viewBox="([-\d.]+) ([-\d.]+) ([\d.]+) ([\d.]+)"', m.group(0)) if m else None
if not vb:
    sys.exit(f"no viewBox in {path}, left as is")
x, y, w, h = map(float, vb.groups())
card = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{min(w, h) * 0.06:.1f}" fill="#07070c" '
        f'stroke="#a78bfa" stroke-opacity=".35"/>')
if 'data-framed="1"' not in svg:
    svg = svg[:m.end()] + card.replace("<rect", '<rect data-framed="1"') + svg[m.end():]
open(path, "w", encoding="utf-8").write(svg)
print(f"framed {path}")
