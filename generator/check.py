from collections import Counter
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET
import base64
import io
import json
import os
import subprocess
import sys
import tempfile

import bs4
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

from build import GEN, REPO, compute_language_parts
from data import LOGIN, get_token
from render import launch_browser


def gh_api(path: str, payload: dict | None = None) -> bytes:
    token = get_token()
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {token}",
        "User-Agent": f"{LOGIN}-profile-checker",
    }
    data = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = Request(f"https://api.github.com/{path}", data=data, headers=headers)
    with urlopen(req, timeout=30) as resp:
        return resp.read()


def verify(mode: str = "local") -> None:
    if mode in ("staging", "main"):
        for name in ("README.md", "kelvin.svg", "x.svg", "linkedin.svg", "kelvin-still.png"):
            meta = json.loads(gh_api(f"repos/{LOGIN}/{LOGIN}/contents/{name}?ref={mode}"))
            upstream = base64.b64decode(meta["content"])
            local = (REPO / name).read_bytes()
            assert upstream.replace(b"\r\n", b"\n") == local.replace(b"\r\n", b"\n"), f"Mismatch on origin/{mode}:{name}"
        print(f"Matched origin/{mode} contents via GitHub")

    # 1. SVG safety across every generated SVG in repo root
    for svg in REPO.glob("*.svg"):
        root = ET.parse(svg).getroot()
        assert root.find("{*}title") is not None, f"Missing <title> in {svg.name}"
        assert not root.findall(".//{*}script"), f"<script> found in {svg.name}"
        assert not any("href" in k for e in root.iter() for k in e.attrib), f"href attribute in {svg.name}"

    # 2. Dynamic structural checks against snapshot.json
    snap = json.loads((GEN / "snapshot.json").read_text(encoding="utf-8"))
    end = date.fromisoformat(snap["end"])
    cal_start = date.fromisoformat(snap["cal_start"])
    expected_cal_days = (end - cal_start).days + 1
    _, expected_counts, _ = compute_language_parts(snap["languages"])

    root = ET.parse(REPO / "kelvin.svg").getroot()
    svg_text = (REPO / "kelvin.svg").read_text(encoding="utf-8")
    assert "Offline workout coach" in svg_text and "training log" not in svg_text.lower()

    grid = [r for r in root.findall(".//{*}rect") if r.get("width") == "8.2"]
    assert len(grid) == 400, f"Expected 400 language grid rects, got {len(grid)}"
    assert sorted(Counter(r.get("fill") for r in grid).values()) == sorted(c for c in expected_counts if c > 0)

    cal_rects = [r for r in root.findall(".//{*}rect") if r.get("width") == "17"]
    assert len(cal_rects) == expected_cal_days, f"Expected {expected_cal_days} calendar rects, got {len(cal_rects)}"
    assert len([r for r in root.findall(".//{*}text") if r.get("class") == "tool"]) == 24

    draft_paths = [e.get("d") for e in ET.parse(GEN / "draft.svg").findall(".//{*}path") if e.get("fill", "").startswith("rgb")]
    live_paths = [e.get("d") for e in root.findall(".//{*}path") if e.get("fill", "").startswith("rgb")]
    assert live_paths == draft_paths, "Daylight portrait geometry drifted from draft.svg"

    assert snap["total"] == sum(snap["days"].values())

    # 3. GitHub Markdown rendering + links + reduced-motion <picture> check
    md = (REPO / "README.md").read_text(encoding="utf-8")
    assert "offline workout coach" in md.lower() and "training log" not in md.lower()
    html = gh_api("markdown", {"text": md, "mode": "gfm", "context": f"{LOGIN}/{LOGIN}"}).decode("utf-8")
    soup = bs4.BeautifulSoup(html, "html.parser")
    assert [i.parent["href"] for i in soup.select("a img")] == [
        "https://www.linkedin.com/in/kelvin-bonner-595675367",
        "https://x.com/kbtech887",
    ]
    assert [i["alt"] for i in soup.select("a img")] == ["LinkedIn", "@kbtech887"]
    x_svg = ET.parse(REPO / "x.svg").getroot()
    assert x_svg.get("aria-label") == "@kbtech887"
    assert [e.text for e in x_svg.iter() if e.tag.endswith(("title", "text"))] == ["@kbtech887", "@kbtech887"]
    assert "kbkbkb233" not in md and "kbkbkb233" not in (REPO / "x.svg").read_text(encoding="utf-8")
    assert soup.select_one("details summary") is not None
    src = soup.select_one("picture source")
    assert src is not None and src["media"] == "(prefers-reduced-motion: reduce)" and src["srcset"] == "kelvin-still.png"
    src["srcset"] = "data:image/png;base64," + base64.b64encode((REPO / "kelvin-still.png").read_bytes()).decode("ascii")
    for img in soup.select("img"):
        img["src"] = "data:image/svg+xml;base64," + base64.b64encode((REPO / img["src"]).read_bytes()).decode("ascii")

    page_html = (
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
        "<title>Kelvin Bonner · GitHub</title>"
        "<style>body{margin:0 auto;max-width:960px;font:16px/1.5 sans-serif;overflow-wrap:anywhere}"
        "p:first-child{margin-top:0}img{max-width:100%;height:auto;vertical-align:middle}summary{cursor:pointer}</style><body>"
        + str(soup)
        + "</body></html>"
    )

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_html = Path(tmpdir) / f"{mode}.html"
        tmp_html.write_text(page_html, encoding="utf-8")

        with sync_playwright() as pw:
            browser = launch_browser(pw)
            try:
                page = browser.new_page(viewport={"width": 960, "height": 1450}, reduced_motion="reduce")
                page.goto((REPO / "kelvin.svg").as_uri())
                assert page.evaluate("document.getAnimations().length") == 0
                assert page.evaluate(
                    """() => [...document.querySelectorAll('text')].every(e => {
                        const b = e.getBBox();
                        return b.x >= 0 && b.x + b.width <= 925 && b.y + b.height < 1380;
                    })"""
                ), "Text bounding box overflow in kelvin.svg"

                page.goto(tmp_html.resolve().as_uri())
                assert page.evaluate("Array.from(document.images).every(i => i.naturalWidth > 0)")

                def shot() -> Image.Image:
                    return Image.open(io.BytesIO(page.locator("img").first.screenshot(omit_background=True))).convert("RGB")

                assert page.evaluate("document.images[0].currentSrc.startsWith('data:image/png')")
                still = shot()
                r, g, bl = still.getpixel((48, 934))
                assert g > r and g > bl, f"Expected green section marker, got {(r, g, bl)}"

                for width in (360, 390, 830, 960):
                    page.set_viewport_size({"width": width, "height": 1200})
                    if width == 360:
                        page.locator("summary").click()
                    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), f"Horizontal overflow at {width}px"
                    assert abs(page.locator("img").first.bounding_box()["width"] - width) <= 1

                page.set_viewport_size({"width": 960, "height": 1450})
                page.emulate_media(reduced_motion="no-preference")
                page.reload()
                page.wait_for_timeout(410)
                assert page.evaluate("document.images[0].currentSrc.startsWith('data:image/svg')")
                early = shot()
                page.wait_for_timeout(2450)
                final = shot()
                assert ImageChops.difference(early, final).getbbox() is not None, "Animation frame did not change"
                diff_px = sum(map(bool, ImageChops.difference(still, final).convert("L").getdata()))
                assert diff_px < 250, f"Still PNG differs too much from animated final frame ({diff_px} px)"
                print(
                    f"PASS ({mode}): SVG safety, Daylight geometry, 24 icons, metrics, 400-cell language grid, "
                    f"{expected_cal_days}-day calendar, GitHub markdown, social links, 360/390/830/960px, "
                    f"animation, green palette, reduced-motion still matches final frame ({diff_px} of {still.width*still.height} px differ)"
                )
            finally:
                browser.close()


if __name__ == "__main__":
    verify(sys.argv[1] if len(sys.argv) > 1 else "local")
