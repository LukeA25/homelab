"""Build the theme test page into one file: python3 build.py OUTPUT_FOLDER. ../visual-lab/serve.py serves it."""
import base64, sys
from pathlib import Path
here, out = Path(__file__).parent, Path(sys.argv[1])
read = lambda *names: "\n".join((here / n).read_text() for n in names)
icon = "data:image/png;base64," + base64.b64encode((here / "../public/brand/nova-icon-180.png").read_bytes()).decode()
page = read("index.html").replace("%%CSS%%", read("ui.css", "lab.css")).replace("%%JS%%", read("looks.js", "screens.js", "lab.js").replace("%%ICON%%", icon))
out.mkdir(parents=True, exist_ok=True)
(out / "index.html").write_text(page)
