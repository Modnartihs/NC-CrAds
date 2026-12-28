"""Build the Windows release of NC CrAds: dist/NC CrAds/ (CrAds.exe + _internal + LISEZ-MOI.txt)
and dist/NC_CrAds_<version>.zip.

    python -m pip install -r requirements.txt -r requirements-build.txt
    python build.py            # build and zip
    python build.py --smoke    # also start the exe for a few seconds and check it stays up
"""
from __future__ import annotations

import argparse
import ast
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"
NAME = "NC CrAds"
EXE = "CrAds"
DATA = ("i18n", "export/templates", "ui/img")
ICON_PNG = ROOT / "ncads" / "ui" / "img" / "crads.png"


def version() -> str:
    tree = ast.parse((ROOT / "ncads" / "edition.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "VERSION" for t in node.targets):
            return node.value.value
    raise SystemExit("VERSION not found in ncads/edition.py")


def make_ico(png: Path, ico: Path) -> None:
    from PIL import Image
    with Image.open(png) as im:
        if im.width != im.height or im.width < 256:
            raise SystemExit(f"the icon must be square and at least 256 x 256: {png} is {im.width} x {im.height}")
        im.convert("RGBA").save(ico, format="ICO", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])


def freeze() -> Path:
    for d in (BUILD, DIST):
        if d.exists():
            shutil.rmtree(d)
    BUILD.mkdir()
    ico = BUILD / "crads.ico"
    make_ico(ICON_PNG, ico)
    datas = []
    for d in DATA:
        datas += ["--add-data", f"{ROOT / 'ncads' / d}{os.pathsep}ncads/{d}"]
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onedir", "--windowed",
           "--name", EXE, "--icon", str(ico), "--distpath", str(DIST), "--workpath", str(BUILD / "work"),
           "--specpath", str(BUILD), "--paths", str(ROOT), "--collect-submodules", "ncads", *datas,
           "--exclude-module", "tkinter", str(ROOT / "crads_app.py")]
    subprocess.run(cmd, check=True, cwd=ROOT)
    frozen = DIST / EXE
    if not (frozen / f"{EXE}.exe").is_file():
        raise SystemExit(f"PyInstaller did not produce {frozen / (EXE + '.exe')}")
    out = DIST / NAME
    frozen.rename(out)
    shutil.copyfile(ROOT / "packaging" / "LISEZ-MOI.txt", out / "LISEZ-MOI.txt")
    return out


def smoke(folder: Path, seconds: float = 10.0) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        here = Path(tmp) / NAME
        shutil.copytree(folder, here)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("PYTHON")}
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        env["PATH"] = os.pathsep.join([str(Path(system_root) / "System32"), system_root])
        env["QT_QPA_PLATFORM"] = "offscreen"
        p = subprocess.Popen([str(here / f"{EXE}.exe")], cwd=tmp, env=env)
        time.sleep(seconds)
        alive = p.poll() is None
        if alive:
            subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
            p.wait(10)
        log = here / "ncads_erreur.log"
        err = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if not alive:
            raise SystemExit(f"the exe stopped on its own (code {p.returncode})\n{err}")
        if err:
            raise SystemExit(f"the exe wrote to its error log:\n{err}")
        print(f"smoke test: still running after {seconds:.0f} s, error log empty", flush=True)


def make_zip(folder: Path) -> Path:
    z = DIST / f"NC_CrAds_{version()}.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for p in sorted(folder.rglob("*")):
            if p.is_file():
                out.write(p, Path(NAME) / p.relative_to(folder))
    return z


def main() -> int:
    ap = argparse.ArgumentParser(description="Build the Windows release of NC CrAds.")
    ap.add_argument("--smoke", action="store_true", help="start the built exe and check it stays up")
    args = ap.parse_args()
    folder = freeze()
    if args.smoke:
        smoke(folder)
    print(make_zip(folder))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
