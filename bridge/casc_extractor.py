"""
casc_extractor.py - Extractor local 100% automatico de mapas desde World of Warcraft (_forever_).

Cumple estrictamente con AGENTS.md:
- 100 % SOLO LECTURA sobre la instalacion local legal de World of Warcraft del usuario (Data/).
- CERO imagenes ni texturas de Blizzard distribuidas en GitHub: solo usa forever_map_layout.json
  (metadatos numericos de FileDataIDs y offsets) para leer los .blp locales del propio disco del jugador,
  ensamblar los 12 tiles base + overlays de subzonas exploradas con Pillow y guardarlos en webapp/maps/<uiMapID>.webp.
- Cero dependencias externas aparte de Pillow (usa stdlib struct + zlib + bisect).

Uso:
  .venv\\Scripts\\python.exe bridge\\casc_extractor.py
  .venv\\Scripts\\python.exe bridge\\casc_extractor.py --wow-dir "D:\\World of Warcraft" --only-missing
"""

import argparse
import bisect
import io
import json
import os
import struct
import sys
import time
import zlib
from pathlib import Path
from typing import Optional

from PIL import Image

IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    _BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    _USER_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AzerothCompass"
    BASE_DIR = _BUNDLE_DIR
    BRIDGE_DIR = _BUNDLE_DIR / "bridge"
    MAPS_DIR = _USER_DATA_DIR / "maps"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    BRIDGE_DIR = Path(__file__).resolve().parent
    MAPS_DIR = BASE_DIR / "webapp" / "maps"
LAYOUT_FILE = BRIDGE_DIR / "forever_map_layout.json"

TARGET_SIZE = (1500, 1000)
WOW_TILE_CROP = (0, 0, 1002, 668)

DEFAULT_WOW_ROOTS = [
    Path(r"C:\Program Files (x86)\World of Warcraft"),
    Path(r"C:\Program Files\World of Warcraft"),
    Path(r"D:\World of Warcraft"),
    Path(r"E:\World of Warcraft"),
    Path(r"C:\Games\World of Warcraft"),
    Path(r"D:\Games\World of Warcraft"),
    Path("/Applications/World of Warcraft"),
]


def autodetect_wow_root() -> Optional[Path]:
    for root in DEFAULT_WOW_ROOTS:
        if (root / ".build.info").exists() and (root / "Data" / "data").is_dir():
            return root
    return None


def decode_blte(data: bytes) -> bytes:
    """Descomprime un bloque BLTE (N=raw, Z=zlib, F=recursivo)."""
    if len(data) < 8 or data[:4] != b"BLTE":
        raise ValueError("Bloque BLTE invalido")

    header_size = struct.unpack_from(">I", data, 4)[0]
    if header_size == 0:
        return _decode_blte_chunk(data[8:])

    if header_size < 12 or header_size > len(data):
        raise ValueError(f"Cabecera BLTE invalida: {header_size}")

    chunk_count = int.from_bytes(data[9:12], "big")
    chunks_meta = []
    pos = 12
    for _ in range(chunk_count):
        comp_size, decomp_size = struct.unpack_from(">II", data, pos)
        pos += 24  # 4 + 4 + 16 (md5)
        chunks_meta.append((comp_size, decomp_size))

    out = bytearray()
    data_pos = header_size
    for comp_size, _decomp_size in chunks_meta:
        chunk = data[data_pos:data_pos + comp_size]
        data_pos += comp_size
        out.extend(_decode_blte_chunk(chunk))
    return bytes(out)


def _decode_blte_chunk(chunk: bytes) -> bytes:
    if not chunk:
        return b""
    mode = chunk[0]
    if mode == 0x4E:  # 'N' sin compresion
        return chunk[1:]
    if mode == 0x5A:  # 'Z' zlib
        return zlib.decompress(chunk[1:])
    if mode == 0x46:  # 'F' BLTE anidado
        return decode_blte(chunk[1:])
    raise ValueError(f"Modo BLTE no soportado (posiblemente encriptado): 0x{mode:02X}")


class LocalCASCStorage:
    """Lector minimalista de solo lectura para archivos CASC locales de WoW (v7 idx + EN + MFST)."""

    def __init__(self, wow_root: Path, product: str = "wowf"):
        self.wow_root = wow_root
        self.data_dir = wow_root / "Data" / "data"
        self.config_dir = wow_root / "Data" / "config"
        self.product = product

        self.root_ckey: bytes = b""
        self.encoding_ekey: bytes = b""
        self.idx_map: dict[bytes, tuple[int, int, int]] = {}  # ekey[:9] -> (archive, offset, size)
        self._archive_handles: dict[int, io.BufferedReader] = {}

        # Datos de encoding para busqueda binaria ultrarrapida
        self._enc_raw: bytes = b""
        self._ckey_size: int = 16
        self._ekey_size: int = 16
        self._ckey_page_size: int = 4096
        self._ckey_page_keys: list[bytes] = []
        self._ckey_pages_start: int = 0

    def open(self):
        self._parse_build_info()
        self._load_indices()
        self._load_encoding()

    def close(self):
        for fh in self._archive_handles.values():
            try:
                fh.close()
            except Exception:
                pass
        self._archive_handles.clear()

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *_exc):
        self.close()

    def _parse_build_info(self):
        binfo_path = self.wow_root / ".build.info"
        lines = [ln.strip() for ln in binfo_path.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        headers = [h.split("!")[0].strip() for h in lines[0].split("|")]

        chosen = None
        for ln in lines[1:]:
            cols = ln.split("|")
            row = dict(zip(headers, cols))
            if row.get("Product") == self.product:
                chosen = row
                break
            if chosen is None and row.get("Active") == "1":
                chosen = row

        if not chosen or not chosen.get("Build Key"):
            raise RuntimeError(f"No se encontro Build Key para producto '{self.product}' en {binfo_path}")

        bkey = chosen["Build Key"].strip().lower()
        cfg_path = self.config_dir / bkey[:2] / bkey[2:4] / bkey
        if not cfg_path.exists():
            raise RuntimeError(f"No existe build config: {cfg_path}")

        for ln in cfg_path.read_text(encoding="utf-8", errors="replace").splitlines():
            ln = ln.strip()
            if not ln or ln.startswith("#") or "=" not in ln:
                continue
            k, v = [x.strip() for x in ln.split("=", 1)]
            if k == "root":
                self.root_ckey = bytes.fromhex(v.split()[0])
            elif k == "encoding":
                parts = v.split()
                self.encoding_ekey = bytes.fromhex(parts[1] if len(parts) >= 2 else parts[0])

        if not self.root_ckey or not self.encoding_ekey:
            raise RuntimeError("No se encontraron llaves root/encoding en build config.")

    def _load_indices(self):
        # Elegir el .idx de mayor version en cada bucket 00..0f
        buckets: dict[str, Path] = {}
        for f in self.data_dir.glob("*.idx"):
            if len(f.stem) >= 10:
                b = f.stem[:2].lower()
                prev = buckets.get(b)
                if prev is None or f.name.lower() > prev.name.lower():
                    buckets[b] = f

        for idx_path in sorted(buckets.values()):
            raw = idx_path.read_bytes()
            if len(raw) < 40:
                continue
            header_hash_size = struct.unpack_from("<I", raw, 0)[0]
            version = struct.unpack_from("<H", raw, 8)[0]
            if version != 7:
                continue
            encoded_size_len = raw[12]
            storage_offset_len = raw[13]
            ekey_len = raw[14]
            file_offset_bits = raw[15]

            # Alinear fin de cabecera a 16 bytes -> entries_size (u32), entries_hash (u32), entradas
            data_header_pos = (8 + header_hash_size + 15) & ~15
            entries_size = struct.unpack_from("<I", raw, data_header_pos)[0]
            entries_start = data_header_pos + 8
            entry_len = ekey_len + storage_offset_len + encoded_size_len
            entries_end = min(len(raw), entries_start + entries_size)

            offset_mask = (1 << file_offset_bits) - 1
            pos = entries_start
            while pos + entry_len <= entries_end:
                ekey = raw[pos:pos + ekey_len]
                # Saltar entradas vacias
                if any(ekey):
                    off_val = int.from_bytes(raw[pos + ekey_len:pos + ekey_len + storage_offset_len], "big")
                    arch_idx = off_val >> file_offset_bits
                    arch_off = off_val & offset_mask
                    enc_size = int.from_bytes(
                        raw[pos + ekey_len + storage_offset_len:pos + entry_len], "little"
                    )
                    self.idx_map[ekey] = (arch_idx, arch_off, enc_size)
                pos += entry_len

    def read_by_ekey(self, ekey: bytes) -> Optional[bytes]:
        loc = self.idx_map.get(ekey[:9])
        if loc is None:
            return None
        arch_idx, arch_off, enc_size = loc
        fh = self._archive_handles.get(arch_idx)
        if fh is None:
            arch_path = self.data_dir / f"data.{arch_idx:03d}"
            if not arch_path.exists():
                return None
            fh = arch_path.open("rb")
            self._archive_handles[arch_idx] = fh

        # Saltar cabecera local CASC de 30 bytes antes del bloque BLTE
        fh.seek(arch_off + 30)
        blte_bytes = fh.read(max(0, enc_size - 30))
        return decode_blte(blte_bytes)

    def _load_encoding(self):
        raw = self.read_by_ekey(self.encoding_ekey)
        if not raw or raw[:2] != b"EN":
            raise RuntimeError("No se pudo descomprimir la tabla encoding local.")

        self._enc_raw = raw
        _ver, ckey_size, ekey_size, ckey_page_kb, _ekey_page_kb, ckey_page_count, _ekey_page_count, _unk, espec_size = (
            struct.unpack_from(">BBBHHIIBI", raw, 2)
        )
        self._ckey_size = ckey_size
        self._ekey_size = ekey_size
        self._ckey_page_size = ckey_page_kb * 1024

        index_start = 22 + espec_size
        index_entry_len = ckey_size + 16
        keys = []
        pos = index_start
        for _ in range(ckey_page_count):
            keys.append(raw[pos:pos + ckey_size])
            pos += index_entry_len
        self._ckey_page_keys = keys
        self._ckey_pages_start = pos

    def ckey_to_ekey(self, ckey: bytes) -> Optional[bytes]:
        idx = bisect.bisect_right(self._ckey_page_keys, ckey) - 1
        if idx < 0:
            return None
        page_start = self._ckey_pages_start + idx * self._ckey_page_size
        page_end = min(len(self._enc_raw), page_start + self._ckey_page_size)
        raw = self._enc_raw
        csz = self._ckey_size
        esz = self._ekey_size
        pos = page_start

        while pos + 6 <= page_end:
            key_count = raw[pos]
            if key_count == 0:
                break
            # 1 byte key_count + 5 bytes file_size (big-endian)
            pos += 6
            entry_ckey = raw[pos:pos + csz]
            pos += csz
            if entry_ckey == ckey:
                return raw[pos:pos + esz]
            pos += key_count * esz
        return None

    def load_wanted_filedataids(self, wanted_fids: set[int]) -> dict[int, bytes]:
        """Parsea el archivo root (MFST v1/v2) y retorna {fileDataID: ckey} solo para los IDs pedidos."""
        root_ekey = self.ckey_to_ekey(self.root_ckey)
        if not root_ekey:
            raise RuntimeError("No se encontro EKey del archivo root.")
        raw = self.read_by_ekey(root_ekey)
        if not raw or raw[:4] not in (b"TSFM", b"MFST"):
            raise RuntimeError("Archivo root invalido (no empieza con TSFM/MFST).")

        # Detectar formato MFST:
        #   - WoW 8.2..10.1: TSFM + totalCount(u32) + namedCount(u32) (sin header_size)
        #   - WoW 10.1.7+:   TSFM + header_size(u32 <= 256) + version(u32) + totalCount(u32) + namedCount(u32) + ...
        field1 = struct.unpack_from("<I", raw, 4)[0]
        if field1 <= 256:
            header_size = field1
            version = struct.unpack_from("<I", raw, 8)[0]
            pos = header_size
        else:
            version = 1
            pos = 12

        result: dict[int, bytes] = {}
        best_score: dict[int, int] = {}
        n = len(raw)

        while pos + 12 <= n:
            if version >= 2:
                if pos + 17 > n:
                    break
                num_records, locale_flags, c1, c2, c3 = struct.unpack_from("<IIIIB", raw, pos)
                pos += 17
                content_flags = c1 | c2 | (c3 << 17)
            else:
                num_records, content_flags, locale_flags = struct.unpack_from("<III", raw, pos)
                pos += 12

            if num_records == 0 or pos + num_records * 20 > n:
                break

            has_name_hash = (content_flags & 0x10000000) == 0

            # Delta-decoded FileDataIDs
            fids = []
            prev_fid = -1
            for _ in range(num_records):
                delta = struct.unpack_from("<i", raw, pos)[0]
                pos += 4
                prev_fid = prev_fid + delta + 1
                fids.append(prev_fid)

            # CKeys (16 bytes por registro)
            ckeys_start = pos
            pos += num_records * 16

            # Name hashes opcionales (8 bytes por registro)
            if has_name_hash:
                pos += num_records * 8

            # Elegir SIEMPRE una entrada cuyo EKey exista realmente en el CASC local del usuario
            # (funciona en cualquier idioma: enUS, esMX, esES, deDE, frFR, ptBR, ruRU, koKR, zhCN, etc.)
            # Nota: 0x2=enUS, 0x200=enGB, 0x80=esES, 0x1000=esMX (0x40 es zhCN, nunca debe pisar un locale local!)
            if locale_flags == 0xFFFFFFFF:
                loc_prio = 20
            elif locale_flags & (0x1000 | 0x80):
                loc_prio = 26
            elif locale_flags & (0x2 | 0x200):
                loc_prio = 25
            else:
                loc_prio = 10

            for i, fid in enumerate(fids):
                if fid in wanted_fids:
                    off = ckeys_start + i * 16
                    ckey = raw[off:off + 16]
                    ekey = self.ckey_to_ekey(ckey)
                    in_local = bool(ekey and (ekey[:9] in self.idx_map))
                    score = loc_prio if in_local else 0
                    prev_score = best_score.get(fid, -1)
                    if score > prev_score:
                        best_score[fid] = score
                        result[fid] = ckey

        return result


def extract_all_maps(
    wow_root: Optional[Path] = None,
    only_missing: bool = False,
    target_map_id: Optional[int] = None,
    quality: int = 86,
    maps_dir: Optional[Path] = None,
) -> tuple[int, int]:
    """
    Extrae y ensambla automaticamente todos los mapas de WoW: Forever desde el CASC local del usuario.
    Retorna (generados, omitidos).
    """
    target_maps_dir = Path(maps_dir) if maps_dir else MAPS_DIR
    if not LAYOUT_FILE.exists():
        raise RuntimeError(f"No existe el layout de mapas: {LAYOUT_FILE}")

    if wow_root is None:
        wow_root = autodetect_wow_root()
    if wow_root is None or not (wow_root / ".build.info").exists():
        raise RuntimeError("No se detecto una instalacion local de World of Warcraft (_forever_).")

    layout = json.loads(LAYOUT_FILE.read_text(encoding="utf-8"))
    if target_map_id is not None:
        layout = [m for m in layout if int(m["mapId"]) == target_map_id]

    target_maps_dir.mkdir(parents=True, exist_ok=True)
    todo = []
    skipped = 0
    for entry in layout:
        out_path = target_maps_dir / f"{entry['mapId']}.webp"
        if only_missing and out_path.exists():
            skipped += 1
            continue
        todo.append(entry)

    if not todo:
        print(f"[MAPAS] Todos los mapas ya estan instalados ({skipped} presentes).")
        return 0, skipped

    wanted_fids: set[int] = set()
    for entry in todo:
        for _r, _c, fid in entry["base"]:
            wanted_fids.add(int(fid))
        for ov in entry.get("overlays", []):
            for _r, _c, fid in ov["tiles"]:
                wanted_fids.add(int(fid))

    t0 = time.perf_counter()
    print(f"[MAPAS] Leyendo CASC local de {wow_root} ({len(todo)} mapas, {len(wanted_fids)} texturas BLP)...")

    generated = 0
    with LocalCASCStorage(wow_root, product="wowf") as casc:
        fid_to_ckey = casc.load_wanted_filedataids(wanted_fids)
        print(f"[MAPAS] Indice local listo ({len(fid_to_ckey)}/{len(wanted_fids)} texturas localizadas en {time.perf_counter() - t0:.1f}s).")

        def open_blp(fid: int) -> Optional[Image.Image]:
            ckey = fid_to_ckey.get(fid)
            if not ckey:
                return None
            ekey = casc.ckey_to_ekey(ckey)
            if not ekey:
                return None
            raw = casc.read_by_ekey(ekey)
            if not raw:
                return None
            return Image.open(io.BytesIO(raw)).convert("RGBA")

        for entry in todo:
            mid = int(entry["mapId"])
            base_tiles = entry["base"]
            if not base_tiles:
                continue

            max_r = max(r for r, _, _ in base_tiles)
            max_c = max(c for _, c, _ in base_tiles)
            canvas_w = (max_c + 1) * 256
            canvas_h = (max_r + 1) * 256
            canvas = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 255))

            base_ok = True
            for r, c, fid in base_tiles:
                tile = open_blp(int(fid))
                if tile is None:
                    base_ok = False
                    break
                canvas.paste(tile, (c * 256, r * 256))
            if not base_ok:
                print(f"  [OMITIDO] mapID={mid}: faltan tiles base en el CASC local")
                continue

            ov_count = 0
            for ov in entry.get("overlays", []):
                ox, oy = int(ov["ox"]), int(ov["oy"])
                applied = False
                for r, c, fid in ov["tiles"]:
                    otile = open_blp(int(fid))
                    if otile is None:
                        continue
                    px = ox + c * 256
                    py = oy + r * 256
                    tw, th = otile.size
                    clip_x1 = max(0, -px)
                    clip_y1 = max(0, -py)
                    clip_x2 = min(tw, canvas_w - px)
                    clip_y2 = min(th, canvas_h - py)
                    if clip_x2 > clip_x1 and clip_y2 > clip_y1:
                        patch = otile.crop((clip_x1, clip_y1, clip_x2, clip_y2))
                        canvas.alpha_composite(patch, dest=(px + clip_x1, py + clip_y1))
                        applied = True
                if applied:
                    ov_count += 1

            cropped = canvas.crop(WOW_TILE_CROP) if (canvas_w == 1024 and canvas_h == 768) else canvas
            rgb = cropped.convert("RGB").resize(TARGET_SIZE, Image.Resampling.LANCZOS)
            out_path = target_maps_dir / f"{mid}.webp"
            rgb.save(out_path, format="WEBP", quality=quality, method=4)
            generated += 1
            print(f"  [OK] mapID={mid:4d} ({ov_count:2d} overlays) -> {out_path.name} ({out_path.stat().st_size / 1024:.0f} KB)")

    elapsed = time.perf_counter() - t0
    print(f"\n[MAPAS] Extraccion local completada: {generated} mapa(s) generados, {skipped} ya existentes ({elapsed:.1f}s).")
    return generated, skipped


def main():
    parser = argparse.ArgumentParser(description="Extractor local automatico de mapas desde WoW: Forever (CASC)")
    parser.add_argument("--wow-dir", default=None, help="Ruta a la carpeta raiz de World of Warcraft")
    parser.add_argument("--only-missing", action="store_true", help="Solo generar mapas que aun no existan en webapp/maps/")
    parser.add_argument("--id", type=int, default=None, help="Extraer solo un uiMapID especifico")
    parser.add_argument("--quality", type=int, default=86)
    args = parser.parse_args()

    wow_root = Path(args.wow_dir) if args.wow_dir else None
    try:
        extract_all_maps(wow_root=wow_root, only_missing=args.only_missing, target_map_id=args.id, quality=args.quality)
    except Exception as e:
        print(f"[ERROR] {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
