"""Screenshot the claim page's "Why this probability" section (McCormick FY2026; deployed frontend, saved live API answers)."""
import asyncio, sys
from playwright.async_api import async_playwright
OUT = sys.argv[1] if len(sys.argv) > 1 else "."
JS = r"""() => {
  const h = [...document.querySelectorAll('h2,h3')].find(e => e.textContent.trim() === 'Why this probability');
  const sec = h.closest('section') || h.parentElement;
  const r = sec.getBoundingClientRect();
  return {top: r.top + scrollY, left: r.left, width: r.width, height: r.height, tag: sec.tagName, cls: sec.className};
}"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"])
        pg = await b.new_page(viewport={"width": 1100, "height": 900}, device_scale_factor=2, color_scheme="dark")
        await pg.goto("http://localhost:3077/claims/8d3c1b4fe24794c65672%231", wait_until="networkidle"); await pg.wait_for_timeout(800)
        box = await pg.evaluate(JS); print(box)
        await pg.screenshot(path=f"{OUT}/app_explanation_mkc.png", full_page=True,
                            clip={"x": box["left"] - 4, "y": box["top"] - 8, "width": box["width"] + 8, "height": box["height"] + 16})
        await b.close()
asyncio.run(main())
