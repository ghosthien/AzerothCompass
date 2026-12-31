"""
Empaquetador local para CurseForge (WoW AddOns).
Genera un archivo ZIP limpio con UNICAMENTE el addon de Lua (.toc, .lua, LICENSE),
sin ejecutables (.exe), sin scripts de Python y sin mapas/texturas de Blizzard.

Uso:
  .venv\\Scripts\\python.exe bridge\\build_curseforge_zip.py
"""

import re
import zipfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ADDON_DIR = BASE_DIR / "addon" / "AzerothCompass"
TOC_FILE = ADDON_DIR / "AzerothCompass.toc"
LICENSE_FILE = BASE_DIR / "LICENSE"
README_FILE = BASE_DIR / "README.md"
DIST_DIR = BASE_DIR / "dist"


def get_addon_version() -> str:
    if TOC_FILE.exists():
        text = TOC_FILE.read_text(encoding="utf-8", errors="replace")
        m = re.search(r"^##\s*Version:\s*(.+)$", text, re.MULTILINE)
        if m:
            return m.group(1).strip()
    return "1.0.0"


def build_zip() -> Path:
    version = get_addon_version()
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    out_zip = DIST_DIR / f"AzerothCompass-v{version}.zip"

    allowed_exts = {".toc", ".lua", ".png", ".tga", ".blp", ".txt", ".md"}
    added = []

    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for file in sorted(ADDON_DIR.rglob("*")):
            if not file.is_file():
                continue
            if file.suffix.lower() not in allowed_exts:
                continue
            rel = file.relative_to(ADDON_DIR)
            arcname = f"AzerothCompass/{rel.as_posix()}"
            zf.write(file, arcname)
            added.append(arcname)

        if LICENSE_FILE.exists():
            arcname = "AzerothCompass/LICENSE"
            zf.write(LICENSE_FILE, arcname)
            added.append(arcname)

        if README_FILE.exists():
            arcname = "AzerothCompass/README.md"
            zf.write(README_FILE, arcname)
            added.append(arcname)

    size_kb = out_zip.stat().st_size / 1024
    print(f"[OK] Paquete CurseForge listo: {out_zip} ({size_kb:.1f} KB)")
    for item in added:
        print(f"  + {item}")
    return out_zip


if __name__ == "__main__":
    build_zip()
