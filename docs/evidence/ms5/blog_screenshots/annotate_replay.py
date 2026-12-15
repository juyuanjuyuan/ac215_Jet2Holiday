"""Render the claim page's "Probability over time" chart for MKC and PEGA (deployed frontend, saved live API answers),
add labels at the quarterly reports, crop the section and stack the two into one figure."""
import asyncio, json, sys
from playwright.async_api import async_playwright
from PIL import Image

BASE = "http://localhost:3077"
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
CLAIMS = [
    ("mkc", "8d3c1b4fe24794c65672%231",
     "McCormick (MKC)", "FY2026 net sales growth guided at 13% to 17%, kept all year",
     [("2026-03-26", "", None), ("2026-04-02", "Q1 report: 28% → 79%", "above"),
      ("2026-06-25", "Q2: 84%", "above"), ("2026-10-01", "Q3: 97%", "below")]),
    ("pega", "7192f645d3fc12a5df88%231",
     "Pegasystems (PEGA)", "FY2026 revenue guided at about $2.0 billion, never revised",
     [("2026-04-14", "", None), ("2026-04-21", "Q1 report: 35% → 9%", "above"),
      ("2026-07-21", "Q2: 13%", "above"), ("2026-10-20", "Q3: 3%", "above")]),
]
JS = r"""
([title, sub, events, history, showLegend]) => {
  const h = [...document.querySelectorAll('h2,h3')].find(e => e.textContent.trim() === 'Probability over time');
  const sec = h.parentElement;
  const svg = sec.querySelector('svg[role=img]');
  // the points of the replay, oldest first: the open claim-date dot, then each line segment's points
  const pts = [];
  const t0 = svg.querySelector('circle.replay-t0');
  if (t0) pts.push([+t0.getAttribute('cx'), +t0.getAttribute('cy')]);
  for (const p of svg.querySelectorAll('path.replay-line'))
    for (const m of p.getAttribute('d').matchAll(/[ML]\s*([\d.]+)\s+([\d.]+)/g)) pts.push([+m[1], +m[2]]);
  if (pts.length !== history.length) return {error: `points ${pts.length} != history ${history.length}`};
  const at = Object.fromEntries(history.map((d, i) => [d, pts[i]]));
  const NS = 'http://www.w3.org/2000/svg';
  const g = document.createElementNS(NS, 'g'); svg.appendChild(g);
  for (const [date, label, where] of events) {
    const [x, y] = at[date];
    const c = document.createElementNS(NS, 'circle');
    c.setAttribute('cx', x); c.setAttribute('cy', y); c.setAttribute('r', 4.5);
    c.setAttribute('style', 'fill:#e8e6e1;stroke:#0f0f10;stroke-width:1.5'); g.appendChild(c);
    if (!label) continue;
    const t = document.createElementNS(NS, 'text');
    t.textContent = label;
    t.setAttribute('x', x + (where === 'below' ? -8 : 8));
    t.setAttribute('y', where === 'below' ? y + 20 : y - 10);
    t.setAttribute('text-anchor', where === 'below' ? 'end' : 'start');
    t.setAttribute('style', 'fill:#f2efe8;font:600 12.5px Inter,system-ui,sans-serif;paint-order:stroke;stroke:#141416;stroke-width:4px');
    g.appendChild(t);
  }
  h.innerHTML = `${title} <span style="font-weight:400;color:#a8a49b;font-size:.9em">· ${sub}</span>`;
  // keep the card's legend and chart; hide the caption, the value tables and the notice below the chart (they stay on the page)
  const card = h.nextElementSibling;
  let el = svg; while (el.parentElement !== card) el = el.parentElement;
  for (let s = el.nextElementSibling; s; s = s.nextElementSibling) s.style.display = 'none';
  for (let s = card.nextElementSibling; s; s = s.nextElementSibling) s.style.display = 'none';
  if (!showLegend) for (const k of card.querySelectorAll('ul.history-key')) k.style.display = 'none';  // one legend for the figure
  const r1 = sec.getBoundingClientRect(), r2 = card.getBoundingClientRect();
  return {top: r1.top + window.scrollY, left: r1.left, right: r1.right, bottom: r2.bottom + window.scrollY + 2, n: pts.length};
}
"""
async def main():
    shots = []
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        for key, cid, title, sub, events in CLAIMS:
            pg = await b.new_page(viewport={"width": 1100, "height": 900}, device_scale_factor=2, color_scheme="dark")
            api = await (await pg.request.get(f"{BASE}/api/v1/claims/{cid}")).json()
            hist = sorted(h["as_of"] for h in api["item"]["dynamic"]["history"])
            await pg.goto(f"{BASE}/claims/{cid}", wait_until="networkidle")
            await pg.wait_for_timeout(500)
            box = await pg.evaluate(JS, [title, sub, events, hist, key == 'mkc'])
            if "error" in box: raise SystemExit(box["error"])
            pad = 0
            clip = {"x": box["left"] - pad, "y": box["top"] - pad, "width": box["right"] - box["left"] + 2 * pad, "height": box["bottom"] - box["top"] + pad}
            f = f"{OUT}/chart_{key}.png"
            await pg.screenshot(path=f, full_page=True, clip=clip)
            shots.append(f); print(key, box)
            await pg.close()
        await b.close()
    ims = [Image.open(f).convert("RGB") for f in shots]
    bg = ims[0].getpixel((4, ims[0].size[1] - 4))
    gap, margin = 28, 24
    W = max(i.size[0] for i in ims) + 2 * margin
    H = sum(i.size[1] for i in ims) + gap * (len(ims) - 1) + 2 * margin
    out = Image.new("RGB", (W, H), bg); y = margin
    for i in ims:
        out.paste(i, (margin, y)); y += i.size[1] + gap
    out.save(f"{OUT}/app_probability_replay.png"); print(out.size)
asyncio.run(main())
