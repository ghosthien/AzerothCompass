import argparse
import asyncio
import json
import math
import os
import re
import socket
import sys
import threading
import time
import webbrowser
from pathlib import Path
from aiohttp import web

try:
    import qrcode
except ImportError:
    qrcode = None

IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    USER_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AzerothCompass"
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    BASE_DIR = BUNDLE_DIR
    BRIDGE_DIR = BUNDLE_DIR / "bridge"
    WEBAPP_DIR = BUNDLE_DIR / "webapp"
    MAPS_DIR = USER_DATA_DIR / "maps"
    CONFIG_FILE = USER_DATA_DIR / "config.json"
    LOCAL_CONFIG_FILE = USER_DATA_DIR / "config.local.json"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    BRIDGE_DIR = Path(__file__).resolve().parent
    WEBAPP_DIR = BASE_DIR / "webapp"
    MAPS_DIR = WEBAPP_DIR / "maps"
    CONFIG_FILE = BRIDGE_DIR / "config.json"
    LOCAL_CONFIG_FILE = BRIDGE_DIR / "config.local.json"

sys.path.insert(0, str(BRIDGE_DIR))
try:
    from pixel_reader import PixelBridgeReader, PixelPacket, StreamChunkPacket, StreamAssembler
except Exception:
    PixelBridgeReader = None
    PixelPacket = None
    StreamChunkPacket = None
    StreamAssembler = None

# Nombres conocidos de zonas (se enriquecen dinamicamente con SavedVariables)
KNOWN_ZONE_NAMES: dict[int, str] = {
    1411: "Durotar",
    1412: "Mulgore",
    1413: "Los Baldíos",
    1416: "Montañas de Alterac",
    1417: "Tierras Altas de Arathi",
    1418: "Tierras Inhóspitas",
    1419: "Tierras Devastadas",
    1420: "Claros de Tirisfal",
    1421: "Bosque de Argénteos",
    1422: "Tierras de la Peste del Oeste",
    1423: "Tierras de la Peste del Este",
    1424: "Laderas de Trabalomas",
    1425: "Tierras del Interior",
    1426: "Dun Morogh",
    1427: "La Garganta de Fuego",
    1428: "Las Estepas Ardientes",
    1429: "Bosque de Elwynn",
    1430: "Paso de la Muerte",
    1431: "Bosque del Ocaso",
    1432: "Loch Modan",
    1433: "Montañas Crestagrana",
    1434: "Vega de Tuercespina",
    1435: "Pantano de las Penas",
    1436: "Páramos de Poniente",
    1437: "Los Humedales",
    1438: "Teldrassil",
    1439: "Costa Oscura",
    1440: "Vallefresno",
    1441: "Las Mil Agujas",
    1442: "Sierra Espolón",
    1443: "Desolace",
    1444: "Feralas",
    1445: "Marjal Revolcafango",
    1446: "Tanaris",
    1447: "Azshara",
    1448: "Frondavil",
    1449: "Cráter de Un'Goro",
    1450: "Claro de la Luna",
    1451: "Silithus",
    1452: "Cuna del Invierno",
    1453: "Ciudad de Ventormenta",
    1454: "Orgrimmar",
    1455: "Forjaz",
    1456: "Cima del Trueno",
    1457: "Darnassus",
    1458: "Entrañas",
}

CLIENTS = set()
PIXEL_READER = PixelBridgeReader() if PixelBridgeReader else None
STREAM_ASSEMBLER = StreamAssembler() if StreamAssembler else None
LAST_PIXEL_BROADCAST: dict = {
    "mapId": None,
    "x": None,
    "y": None,
    "facing": None,
    "inInstance": None,
    "inCombat": None,
    "hasQuestUpdate": None,
}

LATEST_STATE = {
    "demo": True,
    "source": "demo",
    "player": "Explorador",
    "class": "WARRIOR",
    "faction": "Horde",
    "level": 12,
    "mapId": 1411,
    "zone": "Durotar",
    "subZone": "Cerrotajo (Modo Demo - haz /ac r en WoW)",
    "inInstance": False,
    "instanceType": "none",
    "inCombat": False,
    "hasQuestUpdate": False,
    "questRev": 0,
    "corpse": None,
    "x": 0.4820,
    "y": 0.3650,
    "facing": 0.78,
    "quests": [
        {
            "id": 1001,
            "title": "Suministros del puesto",
            "level": 6,
            "complete": False,
            "x": 0.5620,
            "y": 0.4410,
            "objectives": [
                {"text": "Cajas recuperadas: 4/8", "finished": False},
                {"text": "Inspeccionar el campamento costero", "finished": True},
            ],
        },
        {
            "id": 1002,
            "title": "Informe al comandante",
            "level": 7,
            "complete": True,
            "x": 0.4150,
            "y": 0.2980,
            "objectives": [
                {"text": "Habla con el oficial en Cerrotajo", "finished": True}
            ],
        },
        {
            "id": 1003,
            "title": "Amenaza en las colinas",
            "level": 9,
            "complete": False,
            "x": 0.3320,
            "y": 0.5480,
            "objectives": [
                {"text": "Exploradores derrotados: 2/10", "finished": False}
            ],
        },
    ],
    "party": [
        {"name": "CamaradaRex", "class": "SHAMAN", "x": 0.5110, "y": 0.3880}
    ],
}


def load_config() -> dict:
    default = {
        "port": 8080,
        "saved_vars_path": "",
        "poll_interval_ms": 500,
        "pixel_bridge_enabled": True,
        "pixel_hz": 5,
    }
    for cfg_path in (CONFIG_FILE, LOCAL_CONFIG_FILE):
        if cfg_path.exists():
            try:
                data = json.loads(cfg_path.read_text(encoding="utf-8"))
                default.update(data)
            except Exception as e:
                print(f"[WARN] No se pudo leer {cfg_path.name} ({e}), continuando.")
    return default


def get_local_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def autodetect_savedvars() -> Path | None:
    """Busca automaticamente AzerothCompass.lua (o fallback legado) en SavedVariables de WoW: Forever."""
    roots = [
        Path(r"C:\Program Files (x86)\World of Warcraft"),
        Path(r"C:\Program Files\World of Warcraft"),
        Path(r"D:\World of Warcraft"),
        Path(r"E:\World of Warcraft"),
        Path(r"C:\Games\World of Warcraft"),
        Path(r"D:\Games\World of Warcraft"),
        Path("/Applications/World of Warcraft"),
    ]
    flavors = ["_forever_", "_classic_era_", "_classic_", "_retail_"]

    primary_files = []
    legacy_files = []
    candidate_dirs = []

    for root in roots:
        if not root.exists():
            continue
        for flavor in flavors:
            acc_root = root / flavor / "WTF" / "Account"
            if not acc_root.exists():
                continue
            for acc in acc_root.iterdir():
                if not acc.is_dir() or acc.name.upper() == "SAVEDVARIABLES":
                    continue
                sv_dir = acc / "SavedVariables"
                target = sv_dir / "AzerothCompass.lua"
                legacy = sv_dir / "AzerothTabletMap.lua"
                if target.exists():
                    primary_files.append(target)
                elif legacy.exists():
                    legacy_files.append(legacy)
                elif sv_dir.exists():
                    candidate_dirs.append(target)

    if primary_files:
        primary_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return primary_files[0]
    if legacy_files:
        legacy_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return legacy_files[0]
    if candidate_dirs:
        candidate_dirs.sort(key=lambda p: p.parent.stat().st_mtime, reverse=True)
        return candidate_dirs[0]
    return None


def unescape_lua_string(raw: str) -> str:
    escapes = {'"': '"', "\\": "\\", "n": "\n", "r": "\r", "t": "\t"}
    return re.sub(r'\\(["\\nrt])', lambda m: escapes[m.group(1)], raw)


def parse_saved_variables(filepath: Path):
    if not filepath.exists():
        return None
    text = filepath.read_text(encoding="utf-8", errors="replace")
    match = re.search(r'\["payload"\]\s*=\s*"((?:\\.|[^"\\])*)"', text)
    if not match:
        return None
    json_str = unescape_lua_string(match.group(1))
    data = json.loads(json_str)
    data["demo"] = False
    return data


def learn_zone_names(state: dict):
    mid = state.get("mapId")
    zname = state.get("zone")
    if mid and zname:
        KNOWN_ZONE_NAMES[int(mid)] = str(zname)
    for q in state.get("quests", []):
        tmid = q.get("targetMapId")
        tz = q.get("targetZone")
        if tmid and tz:
            KNOWN_ZONE_NAMES[int(tmid)] = str(tz)


def remap_quests_for_map(quests: list, active_map_id: int | None, in_instance: bool):
    """Al cambiar de zona en tiempo real por Pixel Bridge, activa pines de misiones de la nueva zona."""
    for q in quests:
        if in_instance or not active_map_id:
            q["x"] = None
            q["y"] = None
            continue
        tmid = q.get("targetMapId")
        tx, ty = q.get("targetX"), q.get("targetY")
        if tmid is not None:
            if int(tmid) == int(active_map_id) and tx is not None and ty is not None:
                q["x"] = tx
                q["y"] = ty
            else:
                q["x"] = None
                q["y"] = None


def make_qr_svg(url: str) -> str:
    if not qrcode:
        return "<p>Instala la libreria qrcode para ver el QR.</p>"
    qr = qrcode.QRCode(border=2, box_size=1)
    qr.add_data(url)
    qr.make(fit=True)
    matrix = qr.get_matrix()
    size = len(matrix)
    rects = []
    for r, row in enumerate(matrix):
        for c, val in enumerate(row):
            if val:
                rects.append(f'<rect x="{c}" y="{r}" width="1" height="1" fill="#0d1016"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {size} {size}" '
        f'width="240" height="240" shape-rendering="crispEdges">'
        f'<rect width="{size}" height="{size}" fill="#ffffff"/>'
        + "".join(rects)
        + "</svg>"
    )


async def broadcast(state: dict):
    if not CLIENTS:
        return
    msg = json.dumps(state, ensure_ascii=False)
    dead = []
    for ws in list(CLIENTS):
        try:
            await ws.send_str(msg)
        except Exception:
            dead.append(ws)
    for ws in dead:
        CLIENTS.discard(ws)


def _pixel_meaningfully_changed(pkt) -> bool:
    prev = LAST_PIXEL_BROADCAST
    if (
        prev["mapId"] != pkt.map_id
        or prev["inInstance"] != pkt.in_instance
        or prev["inCombat"] != pkt.in_combat
        or prev["hasQuestUpdate"] != pkt.has_quest_update
    ):
        return True
    if (prev["x"] is None) != (pkt.x is None) or (prev["y"] is None) != (pkt.y is None):
        return True
    if pkt.x is not None and prev["x"] is not None:
        if math.hypot(pkt.x - prev["x"], pkt.y - prev["y"]) >= 0.0002:
            return True
    if pkt.facing is not None and prev["facing"] is not None:
        da = abs(((pkt.facing - prev["facing"] + math.pi) % (2 * math.pi)) - math.pi)
        if da >= 0.015:
            return True
    elif pkt.facing != prev["facing"]:
        return True
    return False


DIFF_FROM_SHORT = {
    "g": "gray",
    "v": "green",
    "y": "yellow",
    "o": "orange",
    "r": "red",
}


def _parse_coord1000(val: str) -> float | None:
    val = (val or "").strip()
    if not val:
        return None
    try:
        return round(max(0, min(1000, int(val))) / 1000.0, 4)
    except ValueError:
        return None


def _parse_stream_objectives(raw: str) -> list[dict]:
    if not raw:
        return []
    out = []
    for part in raw.split("\x1f"):
        if not part:
            continue
        finished = part[0] == "1"
        text = part[1:]
        if text:
            out.append({"text": text, "finished": finished})
    return out


def apply_live_delta(payload_text: str):
    """Aplica un delta de misiones y bolsas recibido en vivo por Pixel Stream v2 sin /reload."""
    global LATEST_STATE
    if not payload_text:
        return

    if LATEST_STATE.get("demo"):
        LATEST_STATE["demo"] = False
        LATEST_STATE["quests"] = []
        LATEST_STATE["party"] = []

    quests = LATEST_STATE.setdefault("quests", [])
    by_id = {int(q["id"]): q for q in quests if q.get("id") is not None}

    added, updated, deleted = 0, 0, 0
    bags_changed = False
    corpse_changed = False

    for line in payload_text.split("\n"):
        if not line:
            continue
        parts = line.split("\t")
        kind = parts[0]

        if kind == "Q" and len(parts) >= 12:
            try:
                qid = int(parts[1])
                level = int(parts[2] or 0)
            except ValueError:
                continue
            diff = DIFF_FROM_SHORT.get(parts[3], "yellow")
            complete = parts[4] == "1"
            tmap = int(parts[5]) if parts[5].isdigit() else None
            tx = _parse_coord1000(parts[6])
            ty = _parse_coord1000(parts[7])
            title = parts[8]
            category = parts[9]
            tzone = parts[10]
            objs = _parse_stream_objectives(parts[11])

            if tmap and tzone:
                KNOWN_ZONE_NAMES[tmap] = tzone

            q_obj = {
                "id": qid,
                "title": title,
                "level": level,
                "difficulty": diff,
                "category": category,
                "complete": complete,
                "x": None,
                "y": None,
                "targetMapId": tmap,
                "targetZone": tzone or (KNOWN_ZONE_NAMES.get(tmap, "") if tmap else ""),
                "targetX": tx,
                "targetY": ty,
                "objectives": objs,
            }
            if qid in by_id:
                by_id[qid].update(q_obj)
                updated += 1
            else:
                quests.append(q_obj)
                by_id[qid] = q_obj
                added += 1

        elif kind == "U" and len(parts) >= 7:
            try:
                qid = int(parts[1])
            except ValueError:
                continue
            existing = by_id.get(qid)
            if not existing:
                continue
            existing["complete"] = parts[2] == "1"
            if parts[3].isdigit():
                new_tmap = int(parts[3])
                if existing.get("targetMapId") != new_tmap:
                    existing["targetMapId"] = new_tmap
                    if new_tmap in KNOWN_ZONE_NAMES:
                        existing["targetZone"] = KNOWN_ZONE_NAMES[new_tmap]
                elif not existing.get("targetZone") and new_tmap in KNOWN_ZONE_NAMES:
                    existing["targetZone"] = KNOWN_ZONE_NAMES[new_tmap]
            tx = _parse_coord1000(parts[4])
            ty = _parse_coord1000(parts[5])
            if tx is not None and ty is not None:
                existing["targetX"] = tx
                existing["targetY"] = ty
            existing["objectives"] = _parse_stream_objectives(parts[6])
            updated += 1

        elif kind == "D" and len(parts) >= 2:
            try:
                qid = int(parts[1])
            except ValueError:
                continue
            if qid in by_id:
                quests[:] = [q for q in quests if int(q.get("id", -1)) != qid]
                by_id.pop(qid, None)
                deleted += 1

        elif kind == "B" and len(parts) >= 6:
            try:
                free_s = int(parts[1])
                total_s = int(parts[2])
                money = int(parts[3])
                junk_c = int(parts[4])
                junk_cp = int(parts[5])
            except ValueError:
                continue
            bags = LATEST_STATE.get("bags")
            if not isinstance(bags, dict):
                bags = {"items": []}
            bags["free"] = free_s
            bags["total"] = total_s
            bags["money"] = money
            bags["junkCount"] = junk_c
            bags["junkCopper"] = junk_cp
            bags.setdefault("items", [])
            LATEST_STATE["bags"] = bags
            bags_changed = True

        elif kind == "C":
            if len(parts) >= 4 and parts[1].isdigit():
                cx = _parse_coord1000(parts[2])
                cy = _parse_coord1000(parts[3])
                if cx is not None and cy is not None:
                    LATEST_STATE["corpse"] = {"mapId": int(parts[1]), "x": cx, "y": cy}
                    corpse_changed = True
            else:
                if LATEST_STATE.get("corpse") is not None:
                    LATEST_STATE["corpse"] = None
                    corpse_changed = True

    if added or updated or deleted or bags_changed or corpse_changed:
        remap_quests_for_map(
            quests,
            LATEST_STATE.get("mapId"),
            bool(LATEST_STATE.get("inInstance")),
        )
        LATEST_STATE["hasQuestUpdate"] = False
        LATEST_STATE["questRev"] = int(LATEST_STATE.get("questRev", 0)) + 1
        LATEST_STATE["timestamp"] = int(time.time())
        corpse_txt = ""
        if corpse_changed:
            corpse_txt = ", cadaver marcado" if LATEST_STATE.get("corpse") else ", resucitado"
        print(
            f"[PIXEL-LIVE] Sincronizado sin /reload -> "
            f"+{added} nueva(s), ~{updated} act., -{deleted} entregada(s)"
            f"{', bolsas/oro actualizados' if bags_changed else ''}{corpse_txt}"
        )
        asyncio.create_task(broadcast(LATEST_STATE))


def apply_pixel_packet(pkt, locked: bool, lock_changed: bool):
    """Fusiona un paquete valido del Pixel Bridge dentro de LATEST_STATE en el event loop."""
    global LATEST_STATE

    if pkt is None:
        if lock_changed and not locked and LATEST_STATE.get("source") == "pixel":
            LATEST_STATE["source"] = "demo" if LATEST_STATE.get("demo") else "savedvars"
            print("[PIXEL] Tira pausada/fuera de vista (Alt-Tab o carga). Volviendo a estado sincronizado.")
            asyncio.create_task(broadcast(LATEST_STATE))
        return

    if StreamChunkPacket is not None and isinstance(pkt, StreamChunkPacket):
        if lock_changed and locked:
            cal = PIXEL_READER.calibration if PIXEL_READER else None
            cal_txt = f"box=({cal.capture_left},{cal.capture_top},{cal.capture_width}x{cal.capture_height}) pitch={cal.pitch:.2f}px" if cal else ""
            print(f"[PIXEL] Enlazado en tiempo real! {cal_txt} (stream activo)")
        if STREAM_ASSEMBLER is not None:
            assembled = STREAM_ASSEMBLER.feed(pkt)
            if assembled:
                apply_live_delta(assembled)
        return

    if lock_changed and locked:
        cal = PIXEL_READER.calibration if PIXEL_READER else None
        cal_txt = f"box=({cal.capture_left},{cal.capture_top},{cal.capture_width}x{cal.capture_height}) pitch={cal.pitch:.2f}px" if cal else ""
        print(f"[PIXEL] Enlazado en tiempo real! {cal_txt} | mapID={pkt.map_id}")

    changed = lock_changed or _pixel_meaningfully_changed(pkt) or LATEST_STATE.get("source") != "pixel"
    if not changed:
        return

    prev_map_id = LATEST_STATE.get("mapId")
    new_map_id = pkt.map_id if pkt.map_id > 0 else prev_map_id

    if LATEST_STATE.get("demo"):
        LATEST_STATE["demo"] = False
        LATEST_STATE["quests"] = []
        LATEST_STATE["party"] = []

    LATEST_STATE["source"] = "pixel"
    LATEST_STATE["inInstance"] = pkt.in_instance
    LATEST_STATE["inCombat"] = pkt.in_combat
    LATEST_STATE["hasQuestUpdate"] = pkt.has_quest_update
    LATEST_STATE["timestamp"] = int(time.time())

    if new_map_id and new_map_id != prev_map_id:
        LATEST_STATE["mapId"] = new_map_id
        LATEST_STATE["zone"] = KNOWN_ZONE_NAMES.get(new_map_id, f"Zona {new_map_id}")
        LATEST_STATE["subZone"] = "En instancia" if pkt.in_instance else "En vivo (Pixel)"
        remap_quests_for_map(LATEST_STATE.get("quests", []), new_map_id, pkt.in_instance)
        print(f"[PIXEL] Cambio de zona -> {LATEST_STATE['zone']} [mapID={new_map_id}]")

    if pkt.in_instance or not pkt.has_valid_coords:
        LATEST_STATE["x"] = None
        LATEST_STATE["y"] = None
        LATEST_STATE["facing"] = None
    else:
        LATEST_STATE["x"] = pkt.x
        LATEST_STATE["y"] = pkt.y
        LATEST_STATE["facing"] = pkt.facing

    LAST_PIXEL_BROADCAST.update({
        "mapId": pkt.map_id,
        "x": pkt.x,
        "y": pkt.y,
        "facing": pkt.facing,
        "inInstance": pkt.in_instance,
        "inCombat": pkt.in_combat,
        "hasQuestUpdate": pkt.has_quest_update,
    })

    asyncio.create_task(broadcast(LATEST_STATE))


def start_pixel_bridge_thread(loop: asyncio.AbstractEventLoop, hz: float) -> threading.Event:
    """Ejecuta PixelBridgeReader en un unico hilo dedicado (seguro para handles GDI de mss en Windows)."""
    stop_event = threading.Event()
    if PIXEL_READER is None or not PIXEL_READER.available:
        print("[PIXEL] mss no esta instalado; Pixel Bridge desactivado (usando solo SavedVariables).")
        return stop_event

    base_interval = 1.0 / max(1.0, min(15.0, float(hz)))
    burst_interval = 0.04  # 25 Hz solo durante rafagas cortas de Pixel Stream v2

    def worker():
        print(f"[PIXEL] Buscando tira de pixeles en esquina superior izquierda ({hz:.0f} Hz / 25 Hz burst, solo lectura)...")
        burst_until = 0.0
        try:
            while not stop_event.is_set():
                t0 = time.perf_counter()
                pkt, lock_changed = PIXEL_READER.poll_once()
                if pkt is not None or lock_changed:
                    if StreamChunkPacket is not None and isinstance(pkt, StreamChunkPacket):
                        burst_until = time.perf_counter() + 2.5
                    elif PixelPacket is not None and isinstance(pkt, PixelPacket) and pkt.has_quest_update:
                        burst_until = max(burst_until, time.perf_counter() + 1.5)
                    loop.call_soon_threadsafe(apply_pixel_packet, pkt, PIXEL_READER.locked, lock_changed)
                cur_interval = burst_interval if time.perf_counter() < burst_until else base_interval
                dt = time.perf_counter() - t0
                sleep_for = cur_interval - dt
                if sleep_for > 0:
                    stop_event.wait(sleep_for)
        finally:
            PIXEL_READER.close()

    t = threading.Thread(target=worker, name="PixelBridgeWorker", daemon=True)
    t.start()
    return stop_event


async def watch_savedvars(filepath: Path | None, poll_sec: float):
    global LATEST_STATE
    if not filepath:
        print("[INFO] Sin ruta de SavedVariables configurada. Funcionando en Modo Demo.")
        print("       Edita bridge/config.json o pasa --path \"C:\\...\\AzerothCompass.lua\"")
        return

    last_sig = None
    waiting_logged = False

    while True:
        try:
            # Si estabamos en el archivo legado y el usuario ya sincronizo v1.0.0, migramos automaticamente
            if filepath.name == "AzerothTabletMap.lua":
                upgraded = filepath.parent / "AzerothCompass.lua"
                if upgraded.exists():
                    filepath = upgraded
                    last_sig = None
                    print("[SYNC] Detectado AzerothCompass.lua (v1.0.0). Cambiando archivo activo automaticamente.")

            if filepath.exists():
                waiting_logged = False
                stat = filepath.stat()
                sig = (stat.st_mtime_ns, stat.st_size)
                if sig != last_sig:
                    parsed = parse_saved_variables(filepath)
                    if parsed:
                        learn_zone_names(parsed)
                        pixel_live = (
                            PIXEL_READER is not None
                            and PIXEL_READER.locked
                            and (time.time() - PIXEL_READER.last_valid_ts) < 1.2
                        )
                        if pixel_live and PIXEL_READER.last_packet is not None:
                            # Fusion hibrida: misiones/grupo/texto desde SavedVariables + posicion viva desde Pixel
                            pkt = PIXEL_READER.last_packet
                            parsed["source"] = "pixel"
                            parsed["inInstance"] = pkt.in_instance
                            parsed["inCombat"] = pkt.in_combat
                            parsed["hasQuestUpdate"] = pkt.has_quest_update
                            if pkt.map_id > 0:
                                orig_map_id = parsed.get("mapId")
                                parsed["mapId"] = pkt.map_id
                                if orig_map_id != pkt.map_id:
                                    parsed["zone"] = KNOWN_ZONE_NAMES.get(pkt.map_id, parsed.get("zone", ""))
                                remap_quests_for_map(parsed.get("quests", []), pkt.map_id, pkt.in_instance)
                            if not pkt.in_instance and pkt.has_valid_coords:
                                parsed["x"] = pkt.x
                                parsed["y"] = pkt.y
                                parsed["facing"] = pkt.facing
                            else:
                                parsed["x"] = None
                                parsed["y"] = None
                                parsed["facing"] = None
                        else:
                            parsed["source"] = "savedvars"
                            parsed.setdefault("inCombat", False)
                            parsed.setdefault("hasQuestUpdate", False)

                        parsed["questRev"] = int(LATEST_STATE.get("questRev", 0)) + 1
                        LATEST_STATE = parsed
                        last_sig = sig
                        print(
                            f"[SYNC] {parsed.get('player', '?')} -> {parsed.get('zone', '?')} "
                            f"[mapID={parsed.get('mapId')}] | misiones={len(parsed.get('quests', []))}"
                        )
                        await broadcast(LATEST_STATE)
            else:
                if not waiting_logged:
                    print(f"[ESPERA] Aun no existe {filepath.name}. Entra a WoW y ejecuta /ac r")
                    waiting_logged = True
        except Exception as e:
            print(f"[WARN] Error leyendo SavedVariables: {e}")
        await asyncio.sleep(poll_sec)


async def index_handler(_request):
    return web.FileResponse(WEBAPP_DIR / "index.html")


async def manifest_handler(_request):
    return web.FileResponse(WEBAPP_DIR / "manifest.json")


async def icon_192_handler(_request):
    p = WEBAPP_DIR / "icon-192.png"
    if not p.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(p)


async def icon_512_handler(_request):
    p = WEBAPP_DIR / "icon-512.png"
    if not p.exists():
        raise web.HTTPNotFound()
    return web.FileResponse(p)


async def state_handler(_request):
    return web.json_response(LATEST_STATE)


async def pixel_status_handler(_request):
    status = PIXEL_READER.get_status() if PIXEL_READER else {"available": False, "locked": False}
    status["activeSource"] = LATEST_STATE.get("source", "demo")
    status["streamMessagesDecoded"] = STREAM_ASSEMBLER.messages_decoded if STREAM_ASSEMBLER else 0
    return web.json_response(status)


def list_installed_maps() -> dict[str, str]:
    """Devuelve un diccionario {mapId: url} para las imagenes locales en webapp/maps/."""
    priority = {".webp": 0, ".png": 1, ".jpg": 2, ".jpeg": 3}
    found: dict[str, tuple[int, str]] = {}
    if MAPS_DIR.exists():
        for f in MAPS_DIR.iterdir():
            if not f.is_file():
                continue
            ext = f.suffix.lower()
            if ext not in priority or not f.stem.isdigit():
                continue
            rank = priority[ext]
            prev = found.get(f.stem)
            if prev is None or rank < prev[0]:
                found[f.stem] = (rank, f"/maps/{f.name}?v={int(f.stat().st_mtime)}")
    return {k: v[1] for k, v in sorted(found.items(), key=lambda kv: int(kv[0]))}


async def maps_handler(_request):
    return web.json_response({"maps": list_installed_maps()})


def format_safe_sv_display(savedvars_path: Path | None) -> str:
    """Oculta el ID de cuenta de Blizzard en /qr para proteger privacidad en capturas o streams."""
    if not savedvars_path:
        return "Not configured (Demo Mode)"
    parts = list(savedvars_path.parts)
    for i, part in enumerate(parts):
        if part.lower() == "account" and i + 1 < len(parts):
            parts[i + 1] = "&lt;Account&gt;"
            break
    try:
        # Mostrar desde _forever_ (o ultimas 4 partes) para que sea limpio y legible
        for i, part in enumerate(parts):
            if part.startswith("_") and part.endswith("_"):
                return "...\\" + "\\".join(parts[i:])
    except Exception:
        pass
    return "...\\" + "\\".join(parts[-4:])


def build_qr_handler(url: str, savedvars_path: Path | None):
    async def qr_handler(_request):
        svg = make_qr_svg(url)
        sv_text = format_safe_sv_display(savedvars_path)
        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Connect Device - AzerothCompass</title>
  <link rel="icon" type="image/png" href="/icon-192.png" />
  <style>
    body {{
      margin: 0; min-height: 100vh; display: grid; place-items: center;
      background: radial-gradient(circle at top, #1b2434, #0c0f15);
      color: #f0eadc; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
    }}
    .card {{
      position: relative;
      background: rgba(16, 20, 29, 0.9); border: 1px solid rgba(200, 164, 93, 0.5);
      border-radius: 20px; padding: 32px; max-width: 460px; text-align: center;
      box-shadow: 0 20px 50px rgba(0,0,0,0.55);
    }}
    .lang-btn {{
      position: absolute; top: 14px; right: 14px;
      padding: 4px 11px; border-radius: 999px;
      border: 1px solid rgba(200, 164, 93, 0.45);
      background: rgba(200, 164, 93, 0.14); color: #f3d796;
      font-size: 0.76rem; font-weight: 700; cursor: pointer;
    }}
    .lang-btn:hover {{ background: rgba(200, 164, 93, 0.28); }}
    h1 {{ margin: 0 0 8px; color: #f3d796; font-size: 1.5rem; }}
    p {{ color: #a9b6c9; line-height: 1.5; font-size: 0.95rem; }}
    .qr-box {{
      display: inline-block; padding: 14px; background: #fff; border-radius: 16px;
      margin: 16px 0; box-shadow: 0 8px 24px rgba(0,0,0,0.35);
    }}
    .url {{
      display: inline-block; padding: 8px 14px; border-radius: 10px;
      background: rgba(200, 164, 93, 0.15); border: 1px solid rgba(200, 164, 93, 0.4);
      color: #f7e2b2; font-family: monospace; font-size: 1.05rem; text-decoration: none;
    }}
    .meta {{
      margin-top: 18px; font-size: 0.8rem; color: #7e8da3; word-break: break-all;
      background: rgba(255,255,255,0.03); padding: 10px; border-radius: 10px;
    }}
  </style>
</head>
<body>
  <div class="card">
    <button id="qrLangBtn" class="lang-btn" title="Switch language ES/EN">EN</button>
    <img src="/icon-192.png" alt="AzerothCompass" style="width:68px;height:68px;border-radius:16px;margin-bottom:10px;border:1px solid rgba(200,164,93,0.5);box-shadow:0 6px 18px rgba(0,0,0,0.45);" onerror="this.style.display='none'" />
    <h1>AzerothCompass</h1>
    <p id="qrSub">Scan this QR code with your <b>iPad or smartphone</b> on the same Wi-Fi, or open the link on a <b>second monitor</b>.</p>
    <div class="qr-box">{svg}</div><br/>
    <a class="url" href="{url}">{url}</a>
    <p id="qrSafari" style="margin-top:16px;">In Safari, tap <b>Share &rarr; Add to Home Screen</b> to launch full-screen like a native app.</p>
    <div class="meta"><b>SavedVariables:</b><br/>{sv_text}<br/><br/><b>&copy; 2026 Ghost &middot; WoW: Forever</b></div>
  </div>
  <script>
    let lang = localStorage.getItem("ac_lang") || ((navigator.language || "en").toLowerCase().startsWith("es") ? "es" : "en");
    function applyQrLang() {{
      const btn = document.getElementById("qrLangBtn");
      const sub = document.getElementById("qrSub");
      const saf = document.getElementById("qrSafari");
      if (lang === "es") {{
        document.title = "Conectar dispositivo - AzerothCompass";
        btn.textContent = "EN";
        sub.innerHTML = "Escanea este c&oacute;digo QR con tu <b>iPad o celular</b> en el mismo Wi-Fi, o abre el enlace en un <b>segundo monitor</b>.";
        saf.innerHTML = "En Safari toca <b>Compartir &rarr; A&ntilde;adir a pantalla de inicio</b> para usarlo en pantalla completa.";
      }} else {{
        document.title = "Connect Device - AzerothCompass";
        btn.textContent = "ES";
        sub.innerHTML = "Scan this QR code with your <b>iPad or smartphone</b> on the same Wi-Fi, or open the link on a <b>second monitor</b>.";
        saf.innerHTML = "In Safari, tap <b>Share &rarr; Add to Home Screen</b> to launch full-screen like a native app.";
      }}
    }}
    document.getElementById("qrLangBtn").onclick = () => {{
      lang = lang === "es" ? "en" : "es";
      try {{ localStorage.setItem("ac_lang", lang); }} catch (_e) {{}}
      applyQrLang();
    }};
    applyQrLang();
  </script>
</body>
</html>"""
        return web.Response(text=html, content_type="text/html")

    return qr_handler


async def ws_handler(request):
    ws = web.WebSocketResponse(heartbeat=15.0)
    await ws.prepare(request)
    CLIENTS.add(ws)
    print(f"[iPad/Web] Conectado ({len(CLIENTS)} activo/s)")
    await ws.send_str(json.dumps(LATEST_STATE, ensure_ascii=False))

    try:
        async for msg in ws:
            if msg.type == web.WSMsgType.TEXT:
                if msg.data == "ping":
                    await ws.send_str('{"type":"pong"}')
                elif msg.data == "sync":
                    await ws.send_str(json.dumps(LATEST_STATE, ensure_ascii=False))
    finally:
        CLIENTS.discard(ws)
        print(f"[iPad/Web] Desconectado ({len(CLIENTS)} activo/s)")
    return ws


def print_banner(url: str, port: int, savedvars_path: Path | None, pixel_enabled: bool):
    print("\n" + "=" * 64)
    print("  AZEROTHCOMPASS by Ghost - PUENTE LOCAL (v1.0.0 - WoW: Forever)")
    print("=" * 64)
    print(f"  Abrir en iPad/Celular : {url}")
    print(f"  Ver QR nitido en PC   : http://localhost:{port}/qr")
    print(f"  Estado Pixel Bridge   : {'ACTIVO (5 Hz solo lectura)' if pixel_enabled else 'Desactivado'}")
    print(f"  SavedVariables        : {savedvars_path or 'No detectado (Modo Demo)'}")
    print("  Comandos en WoW       : /ac connect (guia) | /ac r (misiones)")
    print("=" * 64 + "\n")
    if qrcode:
        qr = qrcode.QRCode(border=1)
        qr.add_data(url)
        try:
            qr.print_ascii(invert=True)
        except Exception:
            print(f"(Abre http://localhost:{port}/qr en tu PC para escanear el QR)")


def read_preferred_port(filepath: Path | None) -> int | None:
    if not filepath or not filepath.exists():
        return None
    try:
        text = filepath.read_text(encoding="utf-8", errors="replace")
        m = re.search(r'\["preferredPort"\]\s*=\s*(\d+)', text)
        if m:
            p = int(m.group(1))
            if 1024 <= p <= 65535:
                return p
    except Exception:
        pass
    return None


def find_available_port(preferred_port: int, max_tries: int = 25) -> int:
    """Devuelve preferred_port si esta libre, o el siguiente puerto disponible automaticamente."""
    for offset in range(max_tries):
        cand = preferred_port + offset
        if cand > 65535:
            break
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", cand))
                return cand
            except OSError:
                continue
    return preferred_port


def get_runtime_snapshot() -> dict:
    """Resumen liviano del estado actual para la app de bandeja del sistema."""
    return {
        "zone": LATEST_STATE.get("zone") or "",
        "subZone": LATEST_STATE.get("subZone") or "",
        "source": LATEST_STATE.get("source") or "demo",
        "demo": bool(LATEST_STATE.get("demo", True)),
        "inInstance": bool(LATEST_STATE.get("inInstance", False)),
        "inCombat": bool(LATEST_STATE.get("inCombat", False)),
        "clients": len(CLIENTS),
        "quests": len(LATEST_STATE.get("quests") or []),
        "pixelLocked": bool(PIXEL_READER and PIXEL_READER.locked),
    }


async def watch_savedvars_stoppable(filepath: Path | None, poll_sec: float, stop_event: threading.Event | None):
    if stop_event is None:
        await watch_savedvars(filepath, poll_sec)
        return
    watcher = asyncio.create_task(watch_savedvars(filepath, poll_sec))
    try:
        while not stop_event.is_set():
            if watcher.done():
                break
            await asyncio.sleep(0.25)
    finally:
        if not watcher.done():
            watcher.cancel()
            try:
                await watcher
            except asyncio.CancelledError:
                pass


async def run_bridge_server(
    sv_path: str | None = None,
    port_override: int | None = None,
    no_pixel: bool = False,
    open_qr: bool = False,
    stop_event: threading.Event | None = None,
    on_ready=None,
    quiet_banner: bool = False,
):
    cfg = load_config()
    raw_path = sv_path or cfg.get("saved_vars_path") or ""
    savedvars_path = None
    if raw_path.strip():
        candidate = Path(raw_path.strip())
        if candidate.exists() or candidate.parent.exists():
            savedvars_path = candidate
        else:
            print("[INFO] Ruta guardada no existe en este PC; autodetectando instalacion local de WoW: Forever...")
    if savedvars_path is None:
        savedvars_path = autodetect_savedvars()

    poll_sec = max(0.2, float(cfg.get("poll_interval_ms", 500)) / 1000.0)
    pixel_enabled = bool(cfg.get("pixel_bridge_enabled", True)) and (not no_pixel)
    pixel_hz = float(cfg.get("pixel_hz", 5))

    sv_port = read_preferred_port(savedvars_path)
    requested_port = port_override or sv_port or int(cfg.get("port", 8080))
    active_port = find_available_port(requested_port)
    if active_port != requested_port:
        print(f"[INFO] El puerto {requested_port} esta ocupado en este PC; usando automaticamente el puerto libre {active_port}.")

    MAPS_DIR.mkdir(parents=True, exist_ok=True)
    ip = get_local_ip()
    url = f"http://{ip}:{active_port}"
    qr_url = f"http://localhost:{active_port}/qr"
    local_url = f"http://localhost:{active_port}"

    app = web.Application()
    app.router.add_get("/", index_handler)
    app.router.add_get("/manifest.json", manifest_handler)
    app.router.add_get("/icon-192.png", icon_192_handler)
    app.router.add_get("/icon-512.png", icon_512_handler)
    app.router.add_get("/api/state", state_handler)
    app.router.add_get("/api/maps", maps_handler)
    app.router.add_get("/api/pixel/status", pixel_status_handler)
    app.router.add_get("/qr", build_qr_handler(url, savedvars_path))
    app.router.add_get("/ws", ws_handler)
    app.router.add_static("/maps", MAPS_DIR)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", active_port)
    await site.start()

    if not quiet_banner:
        print_banner(url, active_port, savedvars_path, pixel_enabled and PIXEL_READER is not None and PIXEL_READER.available)
    else:
        print(f"[TRAY] AzerothCompass activo en {url} (QR: {qr_url})")

    if on_ready is not None:
        try:
            on_ready({
                "port": active_port,
                "ip": ip,
                "url": url,
                "local_url": local_url,
                "qr_url": qr_url,
                "savedvars_path": savedvars_path,
            })
        except Exception:
            pass

    if open_qr:
        print(f"[INFO] Abriendo codigo QR en tu navegador: {qr_url}")
        try:
            webbrowser.open(qr_url)
        except Exception:
            pass

    loop = asyncio.get_running_loop()
    stop_pixel = start_pixel_bridge_thread(loop, pixel_hz) if pixel_enabled else threading.Event()
    try:
        await watch_savedvars_stoppable(savedvars_path, poll_sec, stop_event)
    finally:
        stop_pixel.set()
        for ws in list(CLIENTS):
            try:
                await ws.close()
            except Exception:
                pass
        await runner.cleanup()


async def main():
    parser = argparse.ArgumentParser(description="Puente local de AzerothCompass")
    parser.add_argument("legacy_path", nargs="?", default=None, help="Ruta opcional a AzerothCompass.lua")
    parser.add_argument("--path", "-p", dest="sv_path", default=None, help="Ruta a AzerothCompass.lua")
    parser.add_argument("--port", type=int, default=None, help="Puerto HTTP/WS (fallback automatico si esta ocupado)")
    parser.add_argument("--no-pixel", action="store_true", help="Desactivar lector en tiempo real Pixel Bridge")
    parser.add_argument("--open-qr", action="store_true", help="Abrir automaticamente la pagina del codigo QR en el navegador")
    args = parser.parse_args()

    await run_bridge_server(
        sv_path=args.sv_path or args.legacy_path,
        port_override=args.port,
        no_pixel=args.no_pixel,
        open_qr=args.open_qr,
    )


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nPuente detenido correctamente.")
