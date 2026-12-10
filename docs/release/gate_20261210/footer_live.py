"""Gate D on the deployed app: the footer's disclaimer and versions, and the console errors of the demo pages (read-only)."""
import sys
from playwright.sync_api import sync_playwright

base = sys.argv[1].rstrip("/")
errors = []
with sync_playwright() as p:
    b = p.chromium.launch()
    page = b.new_page()
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    for path in ("/", "/ladder", "/calibration", "/live"):
        page.goto(base + path, wait_until="networkidle")
        print(path, "h1:", (page.locator("h1").first.text_content(timeout=5000) or "").strip()[:80])
    footer = page.locator("footer").inner_text()
    print("--- footer")
    print(footer)
    b.close()
print("--- console errors:", len(errors))
for e in errors[:5]:
    print(e[:200])
