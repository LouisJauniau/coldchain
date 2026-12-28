"""Screenshots of the web interfaces for the document, with the installed Edge (Playwright), while the project runs.

    python docs/tools/shots.py              Spark and Kafka pages -> figures/spark_ui.png, kafka_messages.png, kafka_dlq.png
    python docs/tools/shots.py <folder>     crops of the frames filmed by video/sources/tournage/filmer.py -> etat_*.png, vue_alerte.png
"""
import json
import sys
from pathlib import Path

FIG = Path(__file__).resolve().parent.parent / "figures"


def pages():
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge", headless=True, args=["--disable-gpu"])
        pg = b.new_context(viewport=dict(width=1250, height=760), device_scale_factor=2, locale="fr-FR",
                           timezone_id="Europe/Paris", color_scheme="light").new_page()
        pg.goto("http://localhost:4040/StreamingQuery/"); pg.wait_for_timeout(2500)
        pg.add_style_tag(content="table:first-of-type :is(td, th):is(:nth-child(3), :nth-child(4)) {display: none} table {width: 900px !important}")
        pg.locator("table").first.screenshot(path=str(FIG / "spark_ui.png"))
        base = "http://localhost:8080/ui/clusters/coldchain/all-topics/"
        pg.goto(base + "sensor.readings/messages?limit=100&mode=LATEST"); pg.wait_for_timeout(6000)
        pg.screenshot(path=str(FIG / "kafka_messages.png"), clip=dict(x=241, y=302, width=1009, height=314))
        pg.goto(base + "sensor.readings.dlq/messages?limit=100&mode=LATEST"); pg.wait_for_timeout(6000)
        pg.locator("tbody tr").first.locator("svg, button").first.click(); pg.wait_for_timeout(1200)
        pg.get_by_role("button", name="Headers").first.click(); pg.wait_for_timeout(800)
        pg.mouse.move(0, 0)
        pg.screenshot(path=str(FIG / "kafka_dlq.png"), clip=dict(x=241, y=302, width=1009, height=304))
        b.close()


def frames(folder):
    """The rooms table of the first frame with each status of the Dairy row (colour of the status cell)."""
    from PIL import Image
    ev = json.loads((folder / "events.json").read_text())
    t0 = ev["porte"]["reel"]
    L = sorted(int(f.stem) for f in (folder / "clair").glob("*.jpg") if int(f.stem) / 1000 > ev["debut"]["reel"])
    def colour(im):
        r, g, b = im.getpixel((385, 368))
        return "red" if r > 200 and g < 90 else "orange" if r > 200 and g > 100 and b < 90 else "green" if g > r else "?"
    seen = {}
    for t in L:
        im = Image.open(folder / "clair" / f"{t}.jpg").convert("RGB")
        c = colour(im) if t / 1000 > t0 else "before"
        if c in ("before", "orange", "red") and c not in seen or c == "before":
            seen[c] = (t, im)
        if len(seen) == 3:
            break
    table = (26, 104, 1712, 512)
    for c, n in (("before", "etat_normal"), ("orange", "etat_warning"), ("red", "etat_alert")):
        t, im = seen[c]
        im.crop(table).save(FIG / f"{n}.png"); print(n, round(t / 1000 - t0), "s after the door")
    seen["red"][1].crop((0, 0, 2720, 1880)).save(FIG / "vue_alerte.png")


if __name__ == "__main__":
    frames(Path(sys.argv[1])) if len(sys.argv) > 1 else pages()
