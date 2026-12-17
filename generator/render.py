from pathlib import Path
from playwright.sync_api import sync_playwright

GEN = Path(__file__).resolve().parent
REPO = GEN.parent


def launch_browser(pw):
    try:
        return pw.chromium.launch(headless=True)
    except Exception:
        return pw.chromium.launch(channel="msedge", headless=True)


def render_still() -> None:
    with sync_playwright() as pw:
        browser = launch_browser(pw)
        try:
            page = browser.new_page(viewport={"width": 960, "height": 1450}, reduced_motion="reduce")
            page.goto((REPO / "kelvin.svg").as_uri())
            overflow = page.evaluate(
                """() => [...document.querySelectorAll('text')]
                .map(e => { const b = e.getBBox(); return [e.textContent, b.x, b.width, b.y, b.height]; })
                .filter(([t, x, w, y, h]) => x < 0 || x + w > 925 || y + h >= 1380)"""
            )
            if overflow:
                raise RuntimeError(f"SVG text overflow detected: {overflow}")
            anims = page.evaluate("document.getAnimations().length")
            if anims != 0:
                raise RuntimeError(f"Expected 0 reduced-motion animations, found {anims}")
            page.locator("svg").screenshot(path=REPO / "kelvin-still.png", omit_background=True)
            print(f"Rendered kelvin-still.png (overflow=0, reduced_motion_animations={anims})")
        finally:
            browser.close()


if __name__ == "__main__":
    render_still()
