"""Make the 90-degree CCW pre-rotated asset copy used on the physical screen.

Our panel shows un-rotated frames turned 90° clockwise in this installation
(the same orientation that L-Connect's saved ScreenRotation=3 compensated for
in the application).  We therefore pre-rotate frames 90° counter-clockwise so
that the displayed content is upright.
"""
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "assets" / "states"
DST = ROOT / "assets" / "states_ccw90"
for state_dir in sorted(SRC.iterdir()):
    if not state_dir.is_dir():
        continue
    out = DST / state_dir.name
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted(state_dir.glob("*.jpg")):
        im = Image.open(f).convert("RGB").transpose(Image.Transpose.ROTATE_90)
        im.save(out / f.name, "JPEG", quality=90, subsampling=0, optimize=True)
    print(state_dir.name, len(list(out.glob("*.jpg"))))
print("done", DST)
