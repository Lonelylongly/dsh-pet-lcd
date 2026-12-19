"""Create tools/app.ico from the plugin icon (128px) for the WinForms exe."""
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parent.parent
src = root / "icon.png"
out = root / "tools" / "app.ico"
im = Image.open(src).convert("RGBA")
im.save(out, format="ICO", sizes=[(128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)])
print("wrote", out, out.stat().st_size)
