# NC CrAds (Night City Creator Ads)

A standalone Windows tool to create animated ads for the billboards and screens of
Cyberpunk 2077, and export them as a ready-to-pack WolvenKit project.

**[⬇ Download the latest version](https://github.com/Modnartihs/NC-CrAds/releases/latest)**:
open the page, then click the `NC_CrAds_<version>.zip` file under *Assets*. Unzip it and run
`NC CrAds/CrAds.exe`. Nothing to install.

- Build an ad from your own images, in layers, for the game's ad formats (16:9, 21:9, 4:3,
  3.3:1, 1:1 and their portrait counterparts).
- Animate each layer (fade, slide, zoom, rotation, color, shear, wipe, glitch, sweep, focus) on a
  timeline, or pick one of the 1,000+ built-in presets. Your own presets are kept in a library.
- Add effects (blur, glow, color fill, color correction), mark layers for the game's censorship
  option, and preview the result live.
- Export: the tool writes the `.inkwidget`, `.inkatlas` and `.inkanim` (as WolvenKit JSON), the
  textures and a TweakXL script into a WolvenKit project. Import the JSON in WolvenKit, pack, done.
  In game, the exported ad needs [TweakXL](https://www.nexusmods.com/cyberpunk2077/mods/4197); it
  is added to the game's ads and replaces none.
- English by default, French available.

## Download

Ready-to-run builds are on the [Releases](../../releases) page. They are built by
[GitHub Actions](.github/workflows/build.yml) from the tagged source, so anyone can check that
the published exe comes from this code.

Unzip, then run `NC CrAds/CrAds.exe`. Nothing to install. Settings, error log and preset library
are written next to `CrAds.exe` (or in `%APPDATA%\NC CrAds` if that folder is read-only).
To uninstall, delete the folder (and `%APPDATA%\NC CrAds` if it exists).

The exe is not code-signed: Windows SmartScreen or an antivirus may warn about it.

## Run from source

Python 3.14 on Windows:

```
python -m pip install -r requirements.txt
python crads_app.py
```

## Build the exe

```
python -m pip install -r requirements.txt -r requirements-build.txt
python build.py --smoke
```

The result is `dist/NC CrAds/` and `dist/NC_CrAds_<version>.zip`. `--smoke` starts the built exe
for a few seconds and fails if it stops or writes an error.

To publish a release, push a tag such as `v1.0.0`: the workflow builds the zip and attaches it to
a new release.

## Layout

| path | content |
|---|---|
| `crads_app.py` | entry point |
| `ncads/model.py`, `ncads/formats.py` | the project file and the ad formats |
| `ncads/anim.py`, `ncads/effects.py`, `ncads/recipes.py`, `ncads/presets/` | animations, effects, presets |
| `ncads/export/` | the export to WolvenKit JSON, textures and TweakXL, and its checks |
| `ncads/ui/` | the Qt interface |
| `ncads/i18n/en.json` | English texts (French is written in the code) |
| `build.py`, `packaging/` | the Windows build |

## License

The source code is released under the [GNU General Public License v3.0](LICENSE).

The files in `ncads/export/templates/` are **not** covered by this license: they are derived
from game files of Cyberpunk 2077 (© CD PROJEKT S.A.) and are included only so that the tool can
produce files the game accepts. Cyberpunk 2077 is a trademark of CD PROJEKT S.A. This is a fan
project, not affiliated with or endorsed by CD PROJEKT RED.

Made by Modnartihs.
