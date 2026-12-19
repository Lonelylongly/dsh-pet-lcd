# Packaging & publishing notes

> Release repository: https://github.com/Lonelylongly/dsh-pet-lcd
> Release asset: https://github.com/Lonelylongly/dsh-pet-lcd/releases/download/v0.1.0/dsh-pet-lcd-0.1.0.tgz
> The remaining submission step (after the repository has existed for one day)
> is to add `submission/Lonelylongly__dsh-pet-lcd.yml` to awesome-dsh-plugin as
> `data/plugins/Lonelylongly__dsh-pet-lcd.yml` via a PR.

## Skill or plugin?

`dsh-pet-lcd` is a **DSH bundle/plugin**, not a skill. A skill is a markdown
instruction pack loaded into an agent's context; it cannot by itself run a
WinForms window, an elevated HID helper or `dsh-pet`'s work-state bridge. This
project already ships the correct artifact:

- `package.json` declares `dsh.bundle.patch` → `cordis.patch.yml`
- `index.js` is a host plugin (`export function apply(ctx, config)`)
- localized display metadata exists (`locale/zh.json`, `locale/en.json`)
- icon, README, detail document, LICENSE and third-party notices are present

So the right distribution path is a **plugin listing** (and optionally npm).

## Current shelf-readiness

Checked against the awesomedsh-plugin contributing guide (2026-12-19) and the
DSH plugin docs installed with DSH 0.3.0-rc.3:

- [x] `dsh.bundle.patch` manifest + real `cordis.patch.yml` at repo root
- [x] unique entry ID `dsh-pet-lcd`
- [x] Display metadata: `locale/zh.json`, `locale/en.json`, `icon.png`, `docs/DETAIL.md`
- [x] Chinese + English READMEs
- [x] MIT `LICENSE`, `THIRD_PARTY_NOTICES.md`, `licenses/`
- [x] runtime assets bundled (no network access needed to stream)
- [x] single-instance protection in GUI + streamer
- [x] targeted hardware smoke test: HydroShift LCD first gen (0x0416:0x7398, fw 1.3)
- [ ] public GitHub repository + owner/repo URL in `repository`/`homepage`/`bugs`
- [ ] npm publish (optional, recommended; name `dsh-pet-lcd` was unclaimed on 2026-12-19)
- [ ] GitHub topic `dsh-plugin` on the public repository
- [ ] `awesome-dsh-plugin` registry PR (one YAML file under `data/plugins/`)

## How to get listed

The in-app **dshmarket** gets its catalog from
[awesome-dsh-plugin](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin),
not from a PR to dshmarket. The current guide asks for one YAML file at
`data/plugins/<owner>__<repo>.yml` (only one file per PR in practice):

```yaml
url: https://github.com/OWNER/REPO
name: OWNER/REPO
category: fun
description:
  en: Mirrors dsh-pet work-state animations onto a Lian Li HydroShift 480x480 LCD over HID on Windows.
  zh: 把 dsh-pet 的工作状态动画通过 HID 实时投到联力隐流一代 480×480 水冷屏（Windows）。
```

A filled template sits in `submission/awesome-dsh-plugin.entry.example.yml`.
Replace `OWNER/REPO` before filing. `category: fun` is a judgement call; a
maintainer may refile it without rejecting the entry.

Other practical steps (all need the owner's GitHub/npm account):

1. Create a public GitHub repo containing this directory (this `dsh-pet-lcd`
   folder is the repo root).
2. Add `repository`, `homepage` and `bugs` fields to `package.json` with the
   real URL; fill the `tarball`/`icon` URLs in the catalog entry if wanted.
3. After the repo is at least 1 day old, add the GitHub topic `dsh-plugin`.
4. Optional but recommended: `npm publish --access public` for the package
   `dsh-pet-lcd`. Then verify `dist-tags.latest` is `0.1.0` and the tarball
   actually downloads. The repository field is required to link npm ↔ repo.
5. Open the `awesome-dsh-plugin` PR with the single new YAML file. The catalog
   picks stable releases automatically. dshmarket (and 1024 Store, via the
   same topic/catalog) then shows the plugin.
6. Most users should install with `dsh plugin add dsh-pet-lcd` (or via the
   market button). State that the package is Windows x64-only and needs
   DSH Desktop's bundled Python at `%USERPROFILE%\.dsh\dsh-runtimes\...`.

## What to verify before the PR

- Run the plugin once from a clean DSH profile on a Windows x64 machine with
  DSH Desktop 0.3.0-rc.3, L-Connect 3 and a HydroShift LCD first gen.
- Ensure no personal path or credential is in the repository. Test scratch
  folders, `*.log`, `state.json`, `lcd_mode_status.json` and the
  `minimize_to_tray.txt` preference must not be committed.
- The repo should be older than one day before the catalog PR; no need to
  resubmit immediately.
- The generated READMEs in awesome-dsh-plugin must not be hand-edited.
- Do not claim other HydroShift models are tested. Only PID 0x7398, firmware
  1.3 and L-Connect 3 v2.1.17 have been tested on real hardware.

## What is already automated / manual

- `tools/build_assets.py`, `tools/make_rotated_assets.py`, `tools/make_ico.py`
  and `tools/build_gui.ps1` regenerate the assets/icon/exe with system tools.
- npm pack output is produced from the `files` whitelist. Large binary assets
  (~105 MB unpacked) are included so the installed plugin needs no network.
- Publishing (GitHub/npm/PR) is intentionally **not** done automatically: it
  changes public accounts and is not reversible without affecting others.
