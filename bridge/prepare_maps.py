"""
Herramienta auxiliar local para preparar mapas ilustrados de WoW: Forever
por uiMapID y guardarlos optimizados en webapp/maps/<uiMapID>.webp.

Uso:
  python bridge/prepare_maps.py status
  python bridge/prepare_maps.py convert <imagen> --id 1421
  python bridge/prepare_maps.py stitch <carpeta_12_tiles> --id 1421
  python bridge/prepare_maps.py batch <carpeta_con_imagenes_por_id>
  python bridge/prepare_maps.py crop-screenshot <captura_wow> --id 1421 [--box x1,y1,x2,y2]
"""

import argparse
import csv
import json
import math
import os
import re
import struct
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
BRIDGE_DIR = Path(__file__).resolve().parent
MAPS_DIR = BASE_DIR / "webapp" / "maps"

# Proporcion canonica de los mapas de zona de WoW (1002x668 = 3:2)
TARGET_SIZE = (1500, 1000)
WOW_TILE_CROP = (0, 0, 1002, 668)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tga"}

# Mapeo estandar de carpetas interface/worldmap/<zona> -> uiMapID (Classic / Forever)
WORLDMAP_FOLDER_TO_ID = {
    "durotar": 1411,
    "mulgore": 1412,
    "barrens": 1413,
    "alterac": 1416,
    "arathi": 1417,
    "badlands": 1418,
    "blastedlands": 1419,
    "tirisfal": 1420,
    "silverpine": 1421,
    "westernplaguelands": 1422,
    "easternplaguelands": 1423,
    "hilsbrad": 1424,
    "hillsbrad": 1424,
    "hinterlands": 1425,
    "dunmorogh": 1426,
    "searinggorge": 1427,
    "burningsteppes": 1428,
    "elwynn": 1429,
    "deadwindpass": 1430,
    "duskwood": 1431,
    "lochmodan": 1432,
    "redridge": 1433,
    "stranglethorn": 1434,
    "swampofsorrows": 1435,
    "westfall": 1436,
    "wetlands": 1437,
    "teldrassil": 1438,
    "darkshore": 1439,
    "ashenvale": 1440,
    "thousandneedles": 1441,
    "stonetalonmountains": 1442,
    "desolace": 1443,
    "feralas": 1444,
    "dustwallow": 1445,
    "tanaris": 1446,
    "aszhara": 1447,
    "azshara": 1447,
    "felwood": 1448,
    "ungorocrater": 1449,
    "moonglade": 1450,
    "silithus": 1451,
    "winterspring": 1452,
    "stormwind": 1453,
    "orgrimmar": 1454,
    "ironforge": 1455,
    "thunderbluff": 1456,
    "darnassis": 1457,
    "darnassus": 1457,
    "undercity": 1458,
}


def require_pillow():
    try:
        from PIL import Image  # noqa: F401
        return Image
    except ImportError:
        print("[ERROR] Falta la libreria Pillow para convertir/recortar imagenes.")
        print("        Instala con: .venv\\Scripts\\pip.exe install Pillow")
        sys.exit(1)


def save_as_webp(img, map_id: int, quality: int = 86, resize: bool = True) -> Path:
    Image = require_pillow()
    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    out = MAPS_DIR / f"{map_id}.webp"
    rgb = img.convert("RGB")
    if resize and rgb.size != TARGET_SIZE:
        rgb = rgb.resize(TARGET_SIZE, Image.Resampling.LANCZOS)
    rgb.save(out, format="WEBP", quality=quality, method=6)
    size_kb = out.stat().st_size / 1024
    print(f"[OK] Mapa {map_id} guardado en {out} ({rgb.size[0]}x{rgb.size[1]}, {size_kb:.1f} KB)")
    return out


def cmd_convert(args):
    Image = require_pillow()
    src = Path(args.input)
    if not src.exists():
        print(f"[ERROR] No existe el archivo: {src}")
        sys.exit(1)
    with Image.open(src) as img:
        w, h = img.size
        ratio = w / h if h else 0
        if abs(ratio - 1.5) > 0.08:
            print(
                f"[AVISO] La imagen mide {w}x{h} (proporcion {ratio:.2f}:1). "
                "Los mapas de WoW son 3:2 (1.50:1); si tiene bordes/UI, usa 'crop-screenshot'."
            )
        save_as_webp(img, args.id, quality=args.quality, resize=not args.no_resize)


def find_base_tiles(folder: Path) -> dict[int, Path] | None:
    """Encuentra el set completo de 12 tiles base (1..12) ignorando overlays de subzonas."""
    folder_key = folder.name.lower()

    # 1) Coincidencia exacta con el nombre de la carpeta (soporta prefijos con digitos como orgrimmar_c601..12)
    exact: dict[int, Path] = {}
    for f in folder.iterdir():
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        stem = f.stem.lower()
        if stem.startswith(folder_key):
            rest = stem[len(folder_key):]
            if rest.isdigit():
                idx = int(rest)
                if 1 <= idx <= 12:
                    exact[idx] = f
    if len(exact) == 12:
        return exact

    # 2) Fallback generico por prefijo mas corto con 12 tiles
    groups: dict[str, dict[int, Path]] = {}
    for f in folder.iterdir():
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        m = re.match(r"^(.*?)(\d+)$", f.stem)
        if not m:
            continue
        prefix = m.group(1).lower()
        idx = int(m.group(2))
        if 1 <= idx <= 12:
            groups.setdefault(prefix, {})[idx] = f

    complete = [(p, d) for p, d in groups.items() if len(d) == 12]
    if not complete:
        return None
    complete.sort(key=lambda item: len(item[0]))
    return complete[0][1]


def stitch_tiles_to_webp(tiles: dict[int, Path], map_id: int, quality: int = 86, resize: bool = True) -> Path:
    Image = require_pillow()
    canvas = Image.new("RGB", (1024, 768))
    for idx in range(1, 13):
        col = (idx - 1) % 4
        row = (idx - 1) // 4
        with Image.open(tiles[idx]) as tile:
            canvas.paste(tile.convert("RGB"), (col * 256, row * 256))
    cropped = canvas.crop(WOW_TILE_CROP)
    return save_as_webp(cropped, map_id, quality=quality, resize=resize)


def cmd_stitch(args):
    """Une los 12 tiles (4x3 de 256x256, ej. exportados con wow.export) y recorta a 1002x668."""
    require_pillow()
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"[ERROR] No existe la carpeta: {folder}")
        sys.exit(1)

    tiles = find_base_tiles(folder)
    if not tiles:
        print(f"[ERROR] No se encontro un set completo de 12 tiles (1..12) en {folder}")
        sys.exit(1)

    stitch_tiles_to_webp(tiles, args.id, quality=args.quality, resize=not args.no_resize)


def cmd_import_wowexport(args):
    """Importa automaticamente todas las zonas exportadas de interface/worldmap/ con wow.export."""
    require_pillow()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"[ERROR] No existe la carpeta: {root}")
        sys.exit(1)

    # Si el usuario apunta a la raiz de exportacion, bajar a interface/worldmap si existe
    wm_candidate = root / "interface" / "worldmap"
    if wm_candidate.is_dir():
        root = wm_candidate

    # Elegir la mejor carpeta por mapId dando prioridad a las variantes *_c60 de WoW: Forever
    selected: dict[int, tuple[int, Path, dict[int, Path]]] = {}
    unknown = []

    for sub in sorted(root.iterdir()):
        if not sub.is_dir():
            continue
        tiles = find_base_tiles(sub)
        if not tiles:
            continue
        key = sub.name.lower()
        priority = 0
        base_key = key
        if key.endswith("_c60"):
            priority = 2
            base_key = key[:-4]
        elif key.endswith("_forever"):
            priority = 3
            base_key = key[:-8]
        else:
            priority = 1

        map_id = WORLDMAP_FOLDER_TO_ID.get(base_key)
        if map_id:
            prev = selected.get(map_id)
            if prev is None or priority > prev[0]:
                selected[map_id] = (priority, sub, tiles)
        else:
            unknown.append(sub)

    imported = 0
    for map_id, (_prio, sub, tiles) in sorted(selected.items()):
        print(f"[SRC] mapID={map_id} <- {sub.name}")
        stitch_tiles_to_webp(tiles, map_id, quality=args.quality, resize=not args.no_resize)
        imported += 1

    print(f"\n=== Resumen import-wowexport: {imported} mapa(s) importado(s) ===")
    if unknown:
        print("Carpetas con 12 tiles listos sin uiMapID estandar (posibles zonas nuevas de Forever):")
        for u in unknown:
            print(f'  - {u.name}  -> usa: .venv\\Scripts\\python.exe bridge\\prepare_maps.py stitch "{u}" --id <uiMapID>')


def cmd_crop_screenshot(args):
    """Recorta el lienzo del mapa de una captura de pantalla de WoW (_forever_/Screenshots)."""
    Image = require_pillow()
    src = Path(args.input)
    if not src.exists():
        print(f"[ERROR] No existe la captura: {src}")
        sys.exit(1)

    with Image.open(src) as img:
        w, h = img.size
        if args.box:
            parts = [float(x.strip()) for x in args.box.split(",")]
            if len(parts) != 4:
                print("[ERROR] --box debe tener 4 valores: x1,y1,x2,y2 (en pixeles o 0..1).")
                sys.exit(1)
            # Soporta tanto pixeles absolutos como fracciones 0..1
            if max(parts) <= 1.0:
                box = (int(parts[0] * w), int(parts[1] * h), int(parts[2] * w), int(parts[3] * h))
            else:
                box = tuple(int(v) for v in parts)
        else:
            # Recorte centrado 3:2 estandar para el mapa a pantalla completa en WoW 16:9
            crop_h = int(h * 0.90)
            crop_w = int(crop_h * 1.5)
            if crop_w > w:
                crop_w = w
                crop_h = int(crop_w / 1.5)
            x1 = (w - crop_w) // 2
            y1 = (h - crop_h) // 2
            box = (x1, y1, x1 + crop_w, y1 + crop_h)
            print(f"[INFO] Usando recorte automatico centrado 3:2: box={box} (imagen {w}x{h})")
            print("       Si los pines quedan ligeramente desplazados, ajusta con --box x1,y1,x2,y2")

        cropped = img.crop(box)
        save_as_webp(cropped, args.id, quality=args.quality, resize=not args.no_resize)


def cmd_batch(args):
    Image = require_pillow()
    folder = Path(args.folder)
    if not folder.is_dir():
        print(f"[ERROR] No existe la carpeta: {folder}")
        sys.exit(1)

    count = 0
    for f in sorted(folder.iterdir()):
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        if not f.stem.isdigit():
            continue
        map_id = int(f.stem)
        with Image.open(f) as img:
            save_as_webp(img, map_id, quality=args.quality, resize=not args.no_resize)
            count += 1
    print(f"\nTotal convertidos: {count}")


def load_map_catalog_from_savedvars() -> list[dict]:
    sys.path.insert(0, str(BRIDGE_DIR))
    from bridge import load_config, autodetect_savedvars, unescape_lua_string

    cfg = load_config()
    raw_path = (cfg.get("saved_vars_path") or "").strip()
    sv_path = Path(raw_path) if raw_path else autodetect_savedvars()
    if not sv_path or not sv_path.exists():
        print("[ERROR] No se encontro AzerothCompass.lua.")
        sys.exit(1)

    text = sv_path.read_text(encoding="utf-8", errors="replace")
    match = re.search(r'\["mapCatalog"\]\s*=\s*"((?:\\.|[^"\\])*)"', text)
    if not match:
        print("[ERROR] Aun no existe mapCatalog en AzerothCompass.lua.")
        print("        En WoW: Forever ejecuta /ac dump-maps y luego /ac r.")
        sys.exit(1)
    return json.loads(unescape_lua_string(match.group(1)))


def cmd_catalog(args):
    """Muestra el catalogo de mapas y FileDataIDs exactos extraidos de WoW: Forever."""
    catalog = load_map_catalog_from_savedvars()
    if args.id:
        matches = [m for m in catalog if int(m["mapId"]) == args.id]
        if not matches:
            print(f"[ERROR] No se encontro mapID={args.id} en mapCatalog.")
            sys.exit(1)
        m = matches[0]
        print(f"MapID {m['mapId']} - {m['name']} (artId={m['artId']}, {m['w']}x{m['h']}, tile {m['tw']}x{m['th']})")
        print("FileDataIDs (en orden 1..N):")
        print("  " + ", ".join(str(x) for x in m["textures"]))
        print("\nFiltro regex para pegar en wow.export (Textures -> habilitar Regex):")
        print("  " + "|".join(str(x) for x in m["textures"]))
        return

    print(f"=== Catalogo de mapas de WoW: Forever ({len(catalog)} mapas) ===")
    for m in catalog:
        t0 = m["textures"][0] if m["textures"] else "?"
        print(f"  [{m['mapId']:4d}] {m['name']:32s} | art={m['artId']:4d} | {m['w']}x{m['h']} | {len(m['textures']):2d} tiles (desde {t0})")


def cmd_import_catalog(args):
    """
    Busca recursivamente PNGs exportados por FileDataID (ej. 8093509.png) en una carpeta de wow.export
    y une automaticamente cada mapa del catalogo de WoW: Forever con su alineacion exacta.
    """
    Image = require_pillow()
    catalog = load_map_catalog_from_savedvars()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"[ERROR] No existe la carpeta: {root}")
        sys.exit(1)

    # Indexar todos los archivos de imagen por su FileDataID numerico en el nombre
    by_fid: dict[int, Path] = {}
    for f in root.rglob("*"):
        if not f.is_file() or f.suffix.lower() not in IMAGE_EXTS:
            continue
        if f.stem.isdigit():
            by_fid[int(f.stem)] = f
        else:
            m = re.search(r"(\d{5,8})$", f.stem)
            if m:
                by_fid.setdefault(int(m.group(1)), f)

    imported = 0
    partial = 0
    for entry in catalog:
        if args.id and int(entry["mapId"]) != args.id:
            continue
        texs = entry.get("textures", [])
        if not texs:
            continue
        present = [tid for tid in texs if int(tid) in by_fid]
        if len(present) == 0:
            continue
        if len(present) < len(texs):
            partial += 1
            print(f"[INCOMPLETO] {entry['mapId']} ({entry['name']}): solo {len(present)}/{len(texs)} tiles encontrados.")
            continue

        lw, lh = int(entry["w"]), int(entry["h"])
        tw, th = int(entry["tw"]), int(entry["th"])
        cols = math.ceil(lw / tw)
        rows = math.ceil(lh / th)
        canvas = Image.new("RGB", (cols * tw, rows * th))
        for idx, tid in enumerate(texs):
            col = idx % cols
            row = idx // cols
            with Image.open(by_fid[int(tid)]) as tile:
                canvas.paste(tile.convert("RGB"), (col * tw, row * th))
        cropped = canvas.crop((0, 0, lw, lh))
        save_as_webp(cropped, int(entry["mapId"]), quality=args.quality, resize=not args.no_resize)
        imported += 1

    print(f"\n=== Resumen import-catalog: {imported} mapa(s) importado(s) | {partial} incompleto(s) ===")


def load_worldmap_listfile(listfile_path: Path | None = None) -> dict[int, str]:
    """Lee listfile-pf-textures.dat de wow.export y retorna {fileDataID: ruta_relativa} para interface/worldmap/."""
    if listfile_path is None:
        local_app = os.environ.get("LOCALAPPDATA", "")
        if local_app:
            listfile_path = Path(local_app) / "wow.export" / "User Data" / "Default" / "casc" / "listfile" / "listfile-pf-textures.dat"
    if not listfile_path or not listfile_path.exists():
        return {}

    data = listfile_path.read_bytes()
    if len(data) < 4:
        return {}
    count = struct.unpack_from(">I", data, 0)[0]
    pos = 4
    n = len(data)
    result: dict[int, str] = {}
    prefix = b"interface/worldmap/"

    for _ in range(count):
        if pos + 4 > n:
            break
        fid = struct.unpack_from(">I", data, pos)[0]
        pos += 4
        end = data.find(b"\x00", pos)
        if end == -1:
            break
        raw_path = data[pos:end]
        pos = end + 1
        if raw_path.startswith(prefix):
            result[fid] = raw_path.decode("utf-8", errors="ignore")
    return result


def _read_semicolon_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter=";"))


def cmd_import_db2(args):
    """
    Usa los 4 CSV exportados de wow.export (UiMapXMapArt, UiMapArtTile, WorldMapOverlay,
    WorldMapOverlayTile) + el listfile local de wow.export para ensamblar cada zona con
    sus overlays de subzonas 100 % revelados (sin niebla de guerra) en webapp/maps/<uiMapID>.webp.
    """
    Image = require_pillow()
    root = Path(args.folder)
    if not root.is_dir():
        print(f"[ERROR] No existe la carpeta: {root}")
        sys.exit(1)

    req_files = [
        "UiMapXMapArt.csv",
        "UiMapArtTile.csv",
        "WorldMapOverlay.csv",
        "WorldMapOverlayTile.csv",
    ]
    csv_paths: dict[str, Path] = {}
    for name in req_files:
        direct = root / name
        if direct.exists():
            csv_paths[name] = direct
        else:
            found = next(root.rglob(name), None)
            if not found:
                print(f"[ERROR] Falta {name} en {root}. Exportalo desde la pestana Data (DB2) de wow.export.")
                sys.exit(1)
            csv_paths[name] = found

    fid_to_rel = load_worldmap_listfile(Path(args.listfile) if args.listfile else None)
    if not fid_to_rel:
        print("[ERROR] No se encontro listfile-pf-textures.dat de wow.export.")
        sys.exit(1)

    # Resolver FileDataID -> ruta real de PNG exportado en disco
    def resolve_png(fid: int) -> Path | None:
        rel = fid_to_rel.get(fid)
        if rel:
            png_rel = Path(rel).with_suffix(".png")
            cand = root / png_rel
            if cand.exists():
                return cand
        # Fallback por nombre numerico <fid>.png
        cand_num = root / f"{fid}.png"
        if cand_num.exists():
            return cand_num
        return None

    # 1) UiMapID -> UiMapArtID (preferir PhaseID == 0)
    map_to_art: dict[int, tuple[int, int]] = {}
    for row in _read_semicolon_csv(csv_paths["UiMapXMapArt.csv"]):
        mid = int(row["UiMapID"])
        art = int(row["UiMapArtID"])
        phase = int(row.get("PhaseID") or 0)
        prev = map_to_art.get(mid)
        if prev is None or (phase == 0 and prev[0] != 0):
            map_to_art[mid] = (phase, art)

    # 2) UiMapArtID -> lista de tiles base (LayerIndex == 0)
    art_tiles: dict[int, list[tuple[int, int, int]]] = {}
    for row in _read_semicolon_csv(csv_paths["UiMapArtTile.csv"]):
        if int(row.get("LayerIndex") or 0) != 0:
            continue
        art = int(row["UiMapArtID"])
        art_tiles.setdefault(art, []).append((
            int(row["RowIndex"]),
            int(row["ColIndex"]),
            int(row["FileDataID"]),
        ))

    # 3) WorldMapOverlayTile: overlayID -> [(row, col, fid)]
    overlay_tiles: dict[int, list[tuple[int, int, int]]] = {}
    for row in _read_semicolon_csv(csv_paths["WorldMapOverlayTile.csv"]):
        if int(row.get("LayerIndex") or 0) != 0:
            continue
        oid = int(row["WorldMapOverlayID"])
        overlay_tiles.setdefault(oid, []).append((
            int(row["RowIndex"]),
            int(row["ColIndex"]),
            int(row["FileDataID"]),
        ))

    # 4) WorldMapOverlay: artID -> lista de overlays
    art_overlays: dict[int, list[dict]] = {}
    for row in _read_semicolon_csv(csv_paths["WorldMapOverlay.csv"]):
        art = int(row["UiMapArtID"])
        art_overlays.setdefault(art, []).append({
            "id": int(row["ID"]),
            "ox": int(row["OffsetX"]),
            "oy": int(row["OffsetY"]),
            "w": int(row["TextureWidth"]),
            "h": int(row["TextureHeight"]),
        })

    imported = 0
    for mid, (_phase, art_id) in sorted(map_to_art.items()):
        if args.id and mid != args.id:
            continue
        btiles = art_tiles.get(art_id)
        if not btiles:
            continue

        resolved_base = []
        missing_base = False
        for r, c, fid in btiles:
            p = resolve_png(fid)
            if p is None:
                missing_base = True
                break
            resolved_base.append((r, c, p))
        if missing_base:
            continue

        max_r = max(r for r, _, _ in resolved_base)
        max_c = max(c for _, c, _ in resolved_base)
        canvas_w = (max_c + 1) * 256
        canvas_h = (max_r + 1) * 256
        canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 255))

        for r, c, p in resolved_base:
            with Image.open(p) as tile:
                canvas.paste(tile.convert("RGBA"), (c * 256, r * 256))

        # Pegar todos los overlays de subzonas exploradas con transparencia alfa
        ov_applied = 0
        for ov in art_overlays.get(art_id, []):
            otiles = overlay_tiles.get(ov["id"], [])
            if not otiles:
                continue
            ov_ok = False
            for r, c, fid in otiles:
                p = resolve_png(fid)
                if p is None:
                    continue
                px = ov["ox"] + c * 256
                py = ov["oy"] + r * 256
                with Image.open(p) as otile:
                    rgba = otile.convert("RGBA")
                    # Recortar si sobresale del lienzo
                    tw, th = rgba.size
                    clip_x1 = max(0, -px)
                    clip_y1 = max(0, -py)
                    clip_x2 = min(tw, canvas_w - px)
                    clip_y2 = min(th, canvas_h - py)
                    if clip_x2 > clip_x1 and clip_y2 > clip_y1:
                        patch = rgba.crop((clip_x1, clip_y1, clip_x2, clip_y2))
                        canvas.alpha_composite(patch, dest=(px + clip_x1, py + clip_y1))
                        ov_ok = True
            if ov_ok:
                ov_applied += 1

        # Recorte estandar 1002x668 si es una grilla 4x3 (1024x768)
        if canvas_w == 1024 and canvas_h == 768:
            cropped = canvas.crop(WOW_TILE_CROP)
        else:
            cropped = canvas

        print(f"[DB2] mapID={mid} (artID={art_id}) | base={len(resolved_base)} tiles | overlays revelados={ov_applied}")
        save_as_webp(cropped, mid, quality=args.quality, resize=not args.no_resize)
        imported += 1

    print(f"\n=== Resumen import-db2: {imported} mapa(s) ensamblado(s) con overlays ===")


def cmd_status(_args):
    sys.path.insert(0, str(BRIDGE_DIR))
    from bridge import load_config, autodetect_savedvars, parse_saved_variables, list_installed_maps

    installed = list_installed_maps()
    print(f"=== Mapas instalados en {MAPS_DIR} ({len(installed)}) ===")
    if installed:
        for mid, url in installed.items():
            print(f"  [OK] {mid} -> {url}")
    else:
        print("  (Ninguno todavia - usando grilla cartografica 3:2)")

    cfg = load_config()
    raw_path = (cfg.get("saved_vars_path") or "").strip()
    sv_path = Path(raw_path) if raw_path else autodetect_savedvars()
    if sv_path and sv_path.exists():
        data = parse_saved_variables(sv_path)
        if data:
            zones: dict[int, str] = {}
            if data.get("mapId"):
                zones[int(data["mapId"])] = data.get("zone", "Zona actual")
            for q in data.get("quests", []):
                tmid = q.get("targetMapId")
                if tmid:
                    zones[int(tmid)] = q.get("targetZone") or q.get("category") or f"Mapa {tmid}"
            print("\n=== Zonas detectadas en tu partida actual ===")
            for mid, zname in sorted(zones.items()):
                mark = "OK" if str(mid) in installed else "PENDIENTE"
                print(f"  [{mark:9}] {mid} - {zname}")


def main():
    parser = argparse.ArgumentParser(description="Preparar mapas locales por uiMapID para AzerothCompass")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_status = sub.add_parser("status", help="Listar mapas instalados y zonas detectadas en WoW")
    p_status.set_defaults(func=cmd_status)

    p_conv = sub.add_parser("convert", help="Convertir una imagen a webapp/maps/<id>.webp")
    p_conv.add_argument("input", help="Ruta de la imagen fuente (PNG/JPG/BMP/TGA/WEBP)")
    p_conv.add_argument("--id", type=int, required=True, help="uiMapID real de WoW Forever (ej. 1421)")
    p_conv.add_argument("--quality", type=int, default=86)
    p_conv.add_argument("--no-resize", action="store_true")
    p_conv.set_defaults(func=cmd_convert)

    p_stitch = sub.add_parser("stitch", help="Unir 12 tiles (4x3 de 256x256) y recortar a 1002x668")
    p_stitch.add_argument("folder", help="Carpeta que contiene los 12 tiles numerados 1..12")
    p_stitch.add_argument("--id", type=int, required=True, help="uiMapID real de WoW Forever")
    p_stitch.add_argument("--quality", type=int, default=86)
    p_stitch.add_argument("--no-resize", action="store_true")
    p_stitch.set_defaults(func=cmd_stitch)

    p_crop = sub.add_parser("crop-screenshot", help="Recortar una captura del mapa del mundo de WoW")
    p_crop.add_argument("input", help="Ruta a la captura de pantalla")
    p_crop.add_argument("--id", type=int, required=True, help="uiMapID real de WoW Forever")
    p_crop.add_argument("--box", default=None, help="Opcional: x1,y1,x2,y2 en pixeles o fracciones 0..1")
    p_crop.add_argument("--quality", type=int, default=86)
    p_crop.add_argument("--no-resize", action="store_true")
    p_crop.set_defaults(func=cmd_crop_screenshot)

    p_batch = sub.add_parser("batch", help="Convertir una carpeta entera de imagenes <uiMapID>.png/jpg")
    p_batch.add_argument("folder", help="Carpeta con archivos nombrados por uiMapID")
    p_batch.add_argument("--quality", type=int, default=86)
    p_batch.add_argument("--no-resize", action="store_true")
    p_batch.set_defaults(func=cmd_batch)

    p_we = sub.add_parser("import-wowexport", help="Importar en lote carpetas de interface/worldmap/ exportadas con wow.export")
    p_we.add_argument("folder", help="Carpeta raiz exportada por wow.export (o subcarpeta interface/worldmap)")
    p_we.add_argument("--quality", type=int, default=86)
    p_we.add_argument("--no-resize", action="store_true")
    p_we.set_defaults(func=cmd_import_wowexport)

    p_cat = sub.add_parser("catalog", help="Ver los FileDataIDs exactos de los mapas de WoW: Forever (tras /ac dump-maps)")
    p_cat.add_argument("--id", type=int, default=None, help="Filtrar por un uiMapID especifico (ej. 1454)")
    p_cat.set_defaults(func=cmd_catalog)

    p_ic = sub.add_parser("import-catalog", help="Unir mapas automaticamente por FileDataID desde wow.export")
    p_ic.add_argument("folder", help="Carpeta donde wow.export guardo las texturas (ej. C:\\Users\\nicol\\wow.export)")
    p_ic.add_argument("--id", type=int, default=None, help="Opcional: importar solo un uiMapID")
    p_ic.add_argument("--quality", type=int, default=86)
    p_ic.add_argument("--no-resize", action="store_true")
    p_ic.set_defaults(func=cmd_import_catalog)

    p_db2 = sub.add_parser("import-db2", help="Ensamblar mapas 100% revelados usando los 4 CSV DB2 de wow.export")
    p_db2.add_argument("folder", help="Carpeta raiz de wow.export (ej. C:\\Users\\nicol\\wow.export)")
    p_db2.add_argument("--id", type=int, default=None, help="Opcional: importar solo un uiMapID")
    p_db2.add_argument("--listfile", default=None, help="Opcional: ruta a listfile-pf-textures.dat")
    p_db2.add_argument("--quality", type=int, default=86)
    p_db2.add_argument("--no-resize", action="store_true")
    p_db2.set_defaults(func=cmd_import_db2)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
