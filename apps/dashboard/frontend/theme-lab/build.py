"""Build the test pages: python3 build.py OUTPUT_FOLDER. serve.py serves them."""
import base64, re, sys
from pathlib import Path
here, out = Path(__file__).parent, Path(sys.argv[1])
read = lambda *names: "\n".join((here / n).read_text() for n in names)
art = lambda m: "data:image/webp;base64," + base64.b64encode((here / f"art/{m[1]}.webp").read_bytes()).decode()
icon = "data:image/png;base64," + base64.b64encode((here / "../public/brand/nova-icon-180.png").read_bytes()).decode()
out.mkdir(parents=True, exist_ok=True)
for name, page, css, js in (("front.html", "front.html", ["front.css"], ["icons.js", "fronts.js", "signal.js", "hardware.js", "front.js"]),
                            ("first.html", "index.html", ["ui.css", "lab.css"], ["looks.js", "icons.js", "screens.js", "lab.js"])):
    code = re.sub(r"%%ART:(\w+)%%", art, read(*js).replace("%%ICON%%", icon))
    (out / name).write_text(read(page).replace("%%CSS%%", read(*css)).replace("%%JS%%", code))
