# Third-party notices

`dsh-pet-lcd` is MIT-licensed (see `LICENSE`). It includes or derives from the
following third-party works:

## dsh-pet

- Project: https://github.com/PC2005-cloud/dsh-pet (installed version 0.4.14)
- License: MIT — full text in `licenses/dsh-pet-LICENSE.txt`
- Copyright (c) 2026 PC2005-cloud
- What is used: the 480×480 animation assets in `assets/states/` and
  `assets/states_ccw90/` are derived from the dsh-pet WebM animation pool
  ("待机呼吸休闲" and the six "工作状态-*" actions), recomposed onto the
  deep-sea ring background. The assets remain subject to dsh-pet's license.
- dsh-pet itself is not bundled; it is expected to be installed in the same
  DSH profile for the complete desktop-pet experience.

## lian-li-linux (HydroShift LCD HID protocol)

- Project: https://github.com/emircal/lian-li-linux (upstream: https://github.com/sgtaziz/lian-li-linux)
- License: MIT — full text in `licenses/lian-li-linux-LICENSE.txt`
- Copyright (c) 2026 sgtaziz
- What is used: the packet layout, command IDs, handshake/firmware parsing and
  LCD control sequence implemented in `helper/hid_protocol.py` were ported to
  Python for Windows. The project is an independent reverse-engineering
  effort and is not affiliated with Lian Li.

## hidapi (cython-hidapi)

- Project: https://github.com/trezor/cython-hidapi, version 0.16.0
- The prebuilt Windows CPython 3.12 x64 wheel (`deps/hid.cp312-win_amd64.pyd`)
  is redistributed unchanged. It is triple-licensed; license texts are in
  `licenses/LICENSE.txt`, `LICENSE-bsd.txt`, `LICENSE-orig.txt` and
  `LICENSE-gpl3.txt`. This project uses it under the BSD-style license.

## Build-time libraries (not bundled)

`tools/build_assets.py`, `tools/make_rotated_assets.py` and
`tools/make_ico.py` use Pillow and NumPy from the DSH Python runtime at build
time. They are not required by the installed plugin's runtime streamer
(which uses only the Python standard library plus the bundled hidapi).
