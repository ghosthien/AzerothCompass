"""
build_windows_exe.py - Compila el ejecutable standalone AzerothCompass-Companion.exe (sin Python).

Caracteristicas del binario generado:
  - 1 solo archivo portable (dist/AzerothCompass-Companion.exe), sin ventana de consola.
  - Incluye el icono del fantasma de AzerothCompass en el .exe y en la Bandeja del Sistema.
  - 100 % limpio de derechos de autor: NO empaqueta ningun mapa ni textura de Blizzard
    (extrae los mapas localmente desde el World of Warcraft instalado en el PC del usuario).
  - No requiere que el usuario tenga Python instalado.

Uso:
  .venv\\Scripts\\python.exe bridge\\build_windows_exe.py
"""

import subprocess
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build_exe"
ICON_SRC = ROOT / "webapp" / "icon-512.png"
ICON_ICO = ROOT / "assets" / "icon.ico"


def make_ico():
    ICON_ICO.parent.mkdir(parents=True, exist_ok=True)
    img = Image.open(ICON_SRC).convert("RGBA")
    img.save(
        ICON_ICO,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    print(f"[ICO] Generado: {ICON_ICO}")


def main():
    make_ico()
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    sep = ";" if sys.platform.startswith("win") else ":"
    data_files = [
        (ROOT / "webapp" / "index.html", "webapp"),
        (ROOT / "webapp" / "manifest.json", "webapp"),
        (ROOT / "webapp" / "icon-192.png", "webapp"),
        (ROOT / "webapp" / "icon-512.png", "webapp"),
        (ROOT / "addon" / "AzerothCompass" / "icon.png", "addon/AzerothCompass"),
        (ROOT / "bridge" / "forever_map_layout.json", "bridge"),
    ]
    for src, _dst in data_files:
        if not src.exists():
            raise FileNotFoundError(f"Falta archivo requerido: {src}")

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--noconsole",
        "--name",
        "AzerothCompass-Companion",
        "--icon",
        str(ICON_ICO),
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR),
        "--specpath",
        str(BUILD_DIR),
        "--paths",
        str(ROOT / "bridge"),
        "--hidden-import",
        "bridge",
        "--hidden-import",
        "pixel_reader",
        "--hidden-import",
        "casc_extractor",
        "--hidden-import",
        "pystray._win32",
        "--hidden-import",
        "PIL.BlpImagePlugin",
        "--hidden-import",
        "PIL.WebPImagePlugin",
        "--hidden-import",
        "PIL.PngImagePlugin",
        "--hidden-import",
        "PIL.IcoImagePlugin",
        "--hidden-import",
        "qrcode.image.svg",
        "--hidden-import",
        "mss.windows",
    ]
    for src, dst in data_files:
        cmd.extend(["--add-data", f"{src}{sep}{dst}"])

    cmd.append(str(ROOT / "bridge" / "tray_app.py"))

    print("[BUILD] Ejecutando PyInstaller...")
    res = subprocess.run(cmd, cwd=str(ROOT))
    if res.returncode != 0:
        sys.exit(res.returncode)

    exe_path = DIST_DIR / "AzerothCompass-Companion.exe"
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"\n[OK] Ejecutable generado: {exe_path} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
