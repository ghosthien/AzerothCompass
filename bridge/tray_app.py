"""
tray_app.py - Aplicacion de Bandeja del Sistema (System Tray) para AzerothCompass.

Corre el puente local (HTTP + WebSocket + Pixel Bridge 100 % solo lectura) en segundo
plano sin ventana negra de consola, mostrando el icono del fantasma junto al reloj de
Windows con menu rapido en 1 clic:
  - Abrir codigo QR (iPad / Celular)
  - Abrir mapa en este PC (2do monitor)
  - Copiar enlace Wi-Fi
  - Activar / desactivar Inicio automatico con Windows (carpeta Startup estandar)
  - Cambiar idioma (ES / EN)
  - Salir limpiamente
"""

import argparse
import asyncio
import locale
import os
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

IS_FROZEN = getattr(sys, "frozen", False)
if IS_FROZEN:
    BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    USER_DATA_DIR = Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "AzerothCompass"
    USER_DATA_DIR.mkdir(parents=True, exist_ok=True)
    BASE_DIR = BUNDLE_DIR
    BRIDGE_DIR = BUNDLE_DIR / "bridge"
    LOG_FILE = USER_DATA_DIR / "tray.log"
else:
    BASE_DIR = Path(__file__).resolve().parent.parent
    BRIDGE_DIR = Path(__file__).resolve().parent
    LOG_FILE = BRIDGE_DIR / "tray.log"

# Bajo pythonw.exe o .exe --noconsole en Windows stdout/stderr pueden ser None; redirigimos a tray.log
if sys.stdout is None or sys.stderr is None:
    try:
        _log_fh = open(LOG_FILE, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = _log_fh
        if sys.stderr is None:
            sys.stderr = _log_fh
    except Exception:
        pass

sys.path.insert(0, str(BRIDGE_DIR))
import bridge  # noqa: E402
try:
    import casc_extractor  # noqa: E402
except Exception:
    casc_extractor = None

try:
    import pystray
    from PIL import Image, ImageDraw
except ImportError:
    pystray = None
    Image = None
    ImageDraw = None


STRINGS = {
    "es": {
        "starting": "Iniciando servidor...",
        "live": "En vivo: {zone} ({clients} conectado/s)",
        "synced": "Sincronizado: {zone} ({clients} conectado/s)",
        "waiting": "Esperando WoW: Forever ({clients} conectado/s)",
        "open_qr": "Abrir código QR (iPad / Celular)",
        "open_local": "Abrir mapa en este PC (2do monitor)",
        "copy_url": "Copiar enlace Wi-Fi ({url})",
        "copied_title": "AzerothCompass",
        "copied_msg": "Enlace copiado al portapapeles: {url}",
        "autostart_enable": "Activar inicio con Windows",
        "autostart_disable": "Desactivar inicio con Windows",
        "autostart_on": "Inicio automático con Windows activado (arranque silencioso).",
        "autostart_off": "Inicio automático con Windows desactivado.",
        "extract_maps": "Actualizar mapas locales de WoW",
        "extracting_maps": "Extrayendo mapas locales de WoW (~15 s)...",
        "maps_ready": "Mapas de WoW listos ({count} mapas). Recarga el navegador si estaba abierto.",
        "maps_err": "No se encontraron mapas locales de WoW (usando grilla cartográfica).",
        "switch_lang": "Cambiar idioma a: English",
        "quit": "Salir de AzerothCompass",
        "started_msg": "Activo en {url}. Clic izquierdo para abrir el QR.",
    },
    "en": {
        "starting": "Starting server...",
        "live": "Live: {zone} ({clients} connected)",
        "synced": "Synced: {zone} ({clients} connected)",
        "waiting": "Waiting for WoW: Forever ({clients} connected)",
        "open_qr": "Open QR Code (iPad / Phone)",
        "open_local": "Open Map on this PC (2nd Monitor)",
        "copy_url": "Copy Wi-Fi Link ({url})",
        "copied_title": "AzerothCompass",
        "copied_msg": "Link copied to clipboard: {url}",
        "autostart_enable": "Enable start with Windows",
        "autostart_disable": "Disable start with Windows",
        "autostart_on": "Start with Windows enabled (silent tray start).",
        "autostart_off": "Start with Windows disabled.",
        "extract_maps": "Refresh local WoW maps",
        "extracting_maps": "Extracting local WoW maps (~15 s)...",
        "maps_ready": "WoW maps ready ({count} maps). Reload browser if already open.",
        "maps_err": "Local WoW folder not found (using cartographic grid).",
        "switch_lang": "Switch language to: Español",
        "quit": "Exit AzerothCompass",
        "started_msg": "Running at {url}. Click icon to open QR code.",
    },
}


def detect_default_lang() -> str:
    try:
        loc = locale.getlocale()[0] or os.environ.get("LANG", "")
        low = str(loc).lower()
        if low.startswith("es") or "spanish" in low or "español" in low:
            return "es"
    except Exception:
        pass
    return "en"


def get_startup_vbs_path() -> Path | None:
    if os.name != "nt":
        return None
    appdata = os.environ.get("APPDATA")
    if not appdata:
        return None
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "AzerothCompassBridge.vbs"


def is_autostart_enabled() -> bool:
    p = get_startup_vbs_path()
    return bool(p and p.exists())


def set_autostart(enable: bool) -> bool:
    vbs_path = get_startup_vbs_path()
    if not vbs_path:
        return False
    if not enable:
        try:
            if vbs_path.exists():
                vbs_path.unlink()
            return True
        except Exception:
            return False

    if IS_FROZEN:
        exe_path = Path(sys.executable).resolve()
        app_dir = str(exe_path.parent)
        vbs_content = (
            'Set sh = CreateObject("WScript.Shell")\n'
            f'sh.CurrentDirectory = "{app_dir}"\n'
            f'sh.Run """{exe_path}"" --silent", 0, False\n'
        )
    else:
        pyw = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
        if not pyw.exists():
            pyw = Path(sys.executable)
        script = BRIDGE_DIR / "tray_app.py"
        app_dir = str(BASE_DIR)
        vbs_content = (
            'Set sh = CreateObject("WScript.Shell")\n'
            f'sh.CurrentDirectory = "{app_dir}"\n'
            f'sh.Run """{pyw}"" ""{script}"" --silent", 0, False\n'
        )
    try:
        vbs_path.parent.mkdir(parents=True, exist_ok=True)
        vbs_path.write_text(vbs_content, encoding="utf-8")
        return True
    except Exception as e:
        print(f"[TRAY] Error configurando inicio automatico: {e}")
        return False


def copy_to_clipboard(text: str):
    if os.name == "nt":
        try:
            subprocess.run(
                ["cmd", "/c", "clip"],
                input=text.encode("utf-8"),
                check=False,
                creationflags=0x08000000,  # CREATE_NO_WINDOW
            )
            return
        except Exception:
            pass
    try:
        import tkinter as tk
        r = tk.Tk()
        r.withdraw()
        r.clipboard_clear()
        r.clipboard_append(text)
        r.update()
        r.destroy()
    except Exception:
        pass


def load_tray_icon():
    candidates = [
        BASE_DIR / "addon" / "AzerothCompass" / "icon.png",
        BASE_DIR / "webapp" / "icon-192.png",
        BASE_DIR / "assets" / "icon-512.png",
    ]
    for path in candidates:
        if path.exists():
            try:
                return Image.open(path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            except Exception:
                continue
    # Icono de respaldo simple si no existiera imagen
    img = Image.new("RGBA", (64, 64), (13, 21, 34, 255))
    draw = ImageDraw.Draw(img)
    draw.ellipse((4, 4, 60, 60), outline=(200, 164, 93, 255), width=4)
    draw.ellipse((18, 16, 46, 48), fill=(240, 244, 250, 255))
    draw.ellipse((24, 26, 30, 34), fill=(0, 229, 255, 255))
    draw.ellipse((34, 26, 40, 34), fill=(0, 229, 255, 255))
    return img


def find_running_bridge_port(preferred_port: int = 8080) -> int | None:
    """Si ya hay una instancia de AzerothCompass corriendo, retorna su puerto."""
    for p in (preferred_port, preferred_port + 1, preferred_port + 2):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{p}/api/state", timeout=0.45) as resp:
                if resp.status == 200 and b'"mapId"' in resp.read(512):
                    return p
        except Exception:
            continue
    return None


def run_tray():
    parser = argparse.ArgumentParser(description="AzerothCompass System Tray App")
    parser.add_argument("--path", "-p", dest="sv_path", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--no-pixel", action="store_true")
    parser.add_argument("--open-qr", action="store_true")
    parser.add_argument("--silent", action="store_true", help="Iniciar en bandeja sin abrir el navegador")
    args = parser.parse_args()

    # Al hacer doble clic en el .exe standalone abrimos el QR automaticamente (salvo --silent)
    should_open_qr = bool(args.open_qr or (IS_FROZEN and not args.silent))

    # Evitar instancias duplicadas: si ya corre en segundo plano, solo abre el QR y sale
    existing_port = find_running_bridge_port(args.port or 8080)
    if existing_port is not None:
        if should_open_qr and not args.silent:
            webbrowser.open(f"http://localhost:{existing_port}/qr")
        return

    if pystray is None or Image is None:
        print("[WARN] pystray no esta instalado; iniciando puente en modo consola.")
        asyncio.run(bridge.run_bridge_server(
            sv_path=args.sv_path,
            port_override=args.port,
            no_pixel=args.no_pixel,
            open_qr=should_open_qr,
        ))
        return

    stop_event = threading.Event()
    server_info = {
        "port": args.port or 8080,
        "url": f"http://127.0.0.1:{args.port or 8080}",
        "local_url": f"http://localhost:{args.port or 8080}",
        "qr_url": f"http://localhost:{args.port or 8080}/qr",
        "ready": False,
    }
    lang_box = {"lang": detect_default_lang()}
    tray_holder = {"icon": None}
    maps_busy = {"running": False}

    def tr(key: str, **kwargs) -> str:
        t = STRINGS.get(lang_box["lang"], STRINGS["en"])
        return t[key].format(**kwargs)

    def run_map_extraction(only_missing: bool = True, notify_user: bool = False):
        if casc_extractor is None or maps_busy["running"]:
            return
        maps_busy["running"] = True
        icon = tray_holder.get("icon")
        if notify_user and icon is not None:
            try:
                icon.notify(tr("extracting_maps"), "AzerothCompass")
            except Exception:
                pass
        try:
            gen, skip = casc_extractor.extract_all_maps(
                only_missing=only_missing,
                maps_dir=bridge.MAPS_DIR,
            )
            if (gen > 0 or notify_user) and icon is not None:
                try:
                    icon.notify(tr("maps_ready", count=gen + skip), "AzerothCompass")
                except Exception:
                    pass
        except Exception as e:
            print(f"[TRAY][MAPAS] {e}")
            if notify_user and icon is not None:
                try:
                    icon.notify(tr("maps_err"), "AzerothCompass")
                except Exception:
                    pass
        finally:
            maps_busy["running"] = False

    def status_text(_item=None) -> str:
        if maps_busy["running"]:
            return tr("extracting_maps")
        if not server_info["ready"]:
            return tr("starting")
        snap = bridge.get_runtime_snapshot()
        if snap["pixelLocked"] or snap["source"] == "pixel":
            return tr("live", zone=snap["zone"] or "Azeroth", clients=snap["clients"])
        if not snap["demo"] and snap["zone"]:
            return tr("synced", zone=snap["zone"], clients=snap["clients"])
        return tr("waiting", clients=snap["clients"])

    def on_ready(info: dict):
        server_info.update(info)
        server_info["ready"] = True
        icon = tray_holder.get("icon")
        if icon is not None:
            try:
                icon.title = f"AzerothCompass ({info['url']})"
                icon.update_menu()
            except Exception:
                pass
        # Primera ejecucion (o extraccion incompleta): extraer mapas locales faltantes en segundo plano
        existing_maps = len(list(bridge.MAPS_DIR.glob("*.webp"))) if bridge.MAPS_DIR.exists() else 0
        if casc_extractor is not None and existing_maps < 30:
            threading.Thread(
                target=run_map_extraction,
                args=(True, True),
                name="AzerothCompassMapExtractor",
                daemon=True,
            ).start()

    def bridge_thread_target():
        try:
            asyncio.run(bridge.run_bridge_server(
                sv_path=args.sv_path,
                port_override=args.port,
                no_pixel=args.no_pixel,
                open_qr=should_open_qr,
                stop_event=stop_event,
                on_ready=on_ready,
                quiet_banner=True,
            ))
        except Exception as e:
            print(f"[TRAY] Error en el servidor puente: {e}")

    srv_thread = threading.Thread(target=bridge_thread_target, name="AzerothCompassBridge", daemon=True)
    srv_thread.start()

    def on_open_qr(icon, _item):
        webbrowser.open(server_info["qr_url"])

    def on_open_local(icon, _item):
        webbrowser.open(server_info["local_url"])

    def on_copy_url(icon, _item):
        url = server_info["url"]
        copy_to_clipboard(url)
        try:
            icon.notify(tr("copied_msg", url=url), tr("copied_title"))
        except Exception:
            pass

    def on_toggle_autostart(icon, _item):
        new_state = not is_autostart_enabled()
        set_autostart(new_state)
        try:
            icon.update_menu()
            icon.notify(tr("autostart_on" if new_state else "autostart_off"), "AzerothCompass")
        except Exception:
            pass

    def on_extract_maps(_icon, _item):
        threading.Thread(
            target=run_map_extraction,
            args=(True, True),
            name="AzerothCompassMapExtractorManual",
            daemon=True,
        ).start()

    def on_switch_lang(icon, _item):
        lang_box["lang"] = "en" if lang_box["lang"] == "es" else "es"
        try:
            icon.update_menu()
        except Exception:
            pass

    def on_quit(icon, _item):
        stop_event.set()
        icon.stop()

    def build_menu():
        items = [
            pystray.MenuItem(status_text, None, enabled=False),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _i: tr("open_qr"), on_open_qr, default=True),
            pystray.MenuItem(lambda _i: tr("open_local"), on_open_local),
            pystray.MenuItem(lambda _i: tr("copy_url", url=server_info["url"]), on_copy_url),
            pystray.Menu.SEPARATOR,
        ]
        if os.name == "nt":
            items.append(pystray.MenuItem(
                lambda _i: tr("autostart_disable" if is_autostart_enabled() else "autostart_enable"),
                on_toggle_autostart,
                checked=lambda _i: is_autostart_enabled(),
            ))
        if casc_extractor is not None:
            items.append(pystray.MenuItem(lambda _i: tr("extract_maps"), on_extract_maps))
        items.extend([
            pystray.MenuItem(lambda _i: tr("switch_lang"), on_switch_lang),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(lambda _i: tr("quit"), on_quit),
        ])
        return pystray.Menu(*items)

    icon = pystray.Icon(
        "AzerothCompass",
        load_tray_icon(),
        "AzerothCompass (WoW: Forever)",
        menu=build_menu(),
    )
    tray_holder["icon"] = icon

    def tooltip_updater():
        while not stop_event.is_set():
            time.sleep(3.0)
            if stop_event.is_set():
                break
            try:
                icon.title = f"AzerothCompass — {status_text()}"[:120]
            except Exception:
                pass

    threading.Thread(target=tooltip_updater, name="TrayTooltipUpdater", daemon=True).start()

    try:
        icon.run()
    finally:
        stop_event.set()
        srv_thread.join(timeout=3.0)


if __name__ == "__main__":
    run_tray()
