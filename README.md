<p align="center">
  <img src="assets/icon-512.png" alt="AzerothCompass Logo" width="96" />
</p>

<h1 align="center">AzerothCompass (v1.0.0 — WoW: Forever)</h1>

<p align="center">
  <b>Real-time, touch-friendly companion map for iPad, smartphones, and second-monitor browsers.</b><br/>
  100% read-only · Zero video capture · Near-zero FPS impact.<br/><br/>
  <a href="#english">English</a> · <a href="#español">Español</a>
</p>

---

<a id="english"></a>
## English

### Why does AzerothCompass have 2 parts (Addon + Local Bridge)?
For security reasons, World of Warcraft addons run in a sandbox and **cannot open network connections or launch external programs**. Because of this, **AzerothCompass** works in two clean, open-source parts:
1. **In-Game Addon (`addon/AzerothCompass/`):** Installed in WoW (via CurseForge or `instalar_addon_windows.ps1`). Exports 100% read-only data (`SavedVariables` + a tiny `60×1 px` optical strip).
2. **Local Companion Bridge (`bridge/` + `webapp/`):** Runs on your PC with a double-click (`iniciar_windows.bat` or `iniciar_mac_linux.sh`), reads zone map tiles directly from your own local WoW installation (**zero Blizzard textures are redistributed**), and serves the live map + QR code to your tablet, phone, or second monitor.

### Requirements
- **World of Warcraft: Forever** (`1.60.x`).
- **Python 3.10 or newer** on the PC running WoW:
  - **Windows:** Download from [python.org/downloads](https://www.python.org/downloads/) and check **"Add Python to PATH"** (or run `winget install -e --id Python.Python.3.12` in PowerShell).
  - **macOS / Linux:** `python3` installed (`brew install python` or `sudo apt install python3 python3-venv`).
- *(For iPad / phone)* Your PC and mobile device must be on the **same Wi-Fi network**.

### Getting Started (3 Steps)

The easiest way to get started is to install the addon from CurseForge and run the lightweight open-source **AzerothCompass Companion Bridge** (System Tray app) from [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest).

#### 1. Install the Addon in WoW: Forever
- **Recommended (CurseForge):** Search for **AzerothCompass** in CurseForge and install it.
- **Manual install from GitHub:** Right-click `instalar_addon_windows.ps1` → *Run with PowerShell*, or copy `addon/AzerothCompass` into `World of Warcraft\_forever_\Interface\AddOns\`.

#### 2. Download & Run the Local Companion Bridge
1. Download this repository (**Code → Download ZIP**, or `Source code (zip)` from [Releases](https://github.com/ghosthien/AzerothCompass/releases)) and **extract the full folder** anywhere convenient on your PC, for example:
   - `C:\AzerothCompass\`
   - `Documents\AzerothCompass\`
   - `Desktop\AzerothCompass\`
   - You do **not** need to place the bridge inside `World of Warcraft\_forever_\Interface\AddOns\` (only the addon goes there). The bridge auto-detects your WoW: Forever installation automatically.
2. **Important:** Always keep **`iniciar_windows.bat`** (or **`iniciar_mac_linux.sh`**) **inside that extracted folder** next to `bridge/` and `webapp/` — do **not** move the `.bat` file by itself to your Desktop, or it won't find the bridge files.
   - *Windows tip:* If you want a Desktop icon, right-click `iniciar_windows.bat` → **Create shortcut** (or *Send to → Desktop*) and move only the **shortcut**.
3. **Choose how to start the bridge (two options):**
   - **Option A — System Tray App (Recommended, Windows — no console window):** Double-click **`iniciar_bandeja_windows.bat`**. AzerothCompass runs quietly as the **Ghost icon in your Windows System Tray** (next to the clock) with a 1-click menu:
     - *Open QR Code (iPad / Phone)* (or left-click the Ghost icon)
     - *Open Map on this PC (2nd Monitor)*
     - *Copy Wi-Fi Link*
     - **Start with Windows** checkbox (1-click toggle using only your standard Windows `Startup` folder — no Registry edits, no admin rights; next time you boot your PC, the Ghost icon starts automatically in < 1 second without opening any console)
     - *Switch Language (EN / ES)* and *Exit*
   - **Option B — Classic Console / Portable Mode (no tray, nothing left in background):**
     - **Windows:** Double-click **`iniciar_windows.bat`** (shows live logs; closing the window stops the bridge immediately).
     - **macOS / Linux:** Open a terminal inside that folder and run `chmod +x iniciar_mac_linux.sh && ./iniciar_mac_linux.sh`.

On **first run only**, either launcher automatically creates `.venv`, installs dependencies (`aiohttp`, `qrcode`, `Pillow`, `mss`, `pystray`), extracts your local WoW maps (~10–15 s), and **opens the QR code page in your browser**. From the **second run onward**, it starts in **1 second** without reinstalling or re-extracting anything *(keep this folder on your PC; you can also toggle Windows auto-start via `auto_inicio_windows.bat` or directly from the tray menu)*. *(If port `8080` is busy, it automatically picks a free port, or you can pass `--port 8081`.)*

#### 3. Open on iPad, Phone, or Second Monitor
1. Scan the **QR code** that opens on your PC using your **iPad or smartphone** (or open `http://localhost:8080` directly on a **second monitor**).
2. In iPad/iPhone Safari, tap **Share → Add to Home Screen** to launch it full-screen like a native app.
3. If Windows Firewall prompts on first run, allow access on **Private networks**.

### Real-Time Sync Without `/reload`
- **Live Movement & Facing:** 5 Hz read-only tracking smoothly interpolated to 60 FPS on your device.
- **Live Quests, Bags & Gold (Pixel Stream v2):** Accepting, progressing, completing, or turning in quests — as well as bag free slots and gold updates — sync automatically over the same `60×1 px` strip in ~1–2 seconds with **no `/reload` required**. Use `/ac r` (or right-click the minimap ghost button) only if you want to refresh the detailed item-by-item bag list.
- **Optional Questie Compatibility:** AzerothCompass works 100% standalone using WoW's native quest APIs. If you also use **Questie** (or any Questie-based database addon), AzerothCompass automatically reads its map pins in read-only mode as a fallback for classic/hint quests that Blizzard does not mark natively.

### In-Game Commands & Minimap Button
*(Both `/ac` and `/atm` work identically)*
- **Minimap Ghost Button:** Left-click to open the setup guide & QR link, right-click to sync & reload (`/ac r`), `Shift + Right-click` to toggle the live pixel strip, drag to move around the minimap.
- `/ac connect` — Open the in-game setup guide, GitHub link, QR URL, and port selector.
- `/ac` — Print current zone, `mapID`, coordinates, quest count, and live status.
- `/ac sync` — Push all current quests & bag summary live without `/reload`.
- `/ac r` — Save quests & full item list and reload UI.
- `/ac minimap` — Show or hide the minimap button.
- `/ac junk on|off` — Toggle automatic selling of gray junk items at vendors (hold `Shift` to skip).
- `/ac pixel on|off|calibrate|size 2|3|4|6` — Toggle, calibrate, or resize the real-time strip (default: `2` = `60×1 px`).

### Safety, Compliance & Visual Notice
- **100% Read-Only:** Never reads WoW process memory, never injects DLLs, never sends clicks/keys, and never captures full-screen video.
- **Visual Notice (`60×1 px` Real-Time Strip & Calibrate Pixel):** To stream live position, quests, and gold without reading game memory, the addon renders a virtually imperceptible, dimmed **`60×1 px`** strip (`1 px` tall, locked to physical pixels so it never scales up on high-DPI monitors) at the very top-left edge of your screen. **Keep that tiny top-left corner uncovered** (avoid placing FPS/Discord overlays or other windows directly on top of it). You can use the **Calibrate Pixel** button inside `/ac connect` (or `/ac pixel calibrate`) to highlight its exact position for 6 seconds and verify nothing is blocking it, resize it with `/ac pixel size 3` (`90×2 px`), or hide it completely with `/ac pixel off`.

  ![Zoomed preview of the 60x1 px real-time strip at the top-left edge](assets/pixel-strip-preview.png)

- **WoW: Forever `1.60.2+` Safe:** Full `issecretvalue` & `pcall` guards and strict instance coordinate blocking (`IsInInstance()`).
- **Copyright-Clean:** Zero Blizzard textures are distributed; zone maps are assembled locally from your own `World of Warcraft/Data/` folder.

---

<a id="español"></a>
## Español

### ¿Por qué tiene 2 partes (Addon + Puente local)?
Por seguridad de Blizzard, los addons en Lua dentro de World of Warcraft **no pueden abrir conexiones de red ni ejecutar programas externos**. Por eso **AzerothCompass** funciona en dos piezas limpias y abiertas:
1. **Addon en Lua (`addon/AzerothCompass/`):** se instala en WoW (desde CurseForge o con `instalar_addon_windows.ps1`). Exporta datos 100 % de solo lectura (`SavedVariables` + una micro-línea óptica de `60×1 px`).
2. **Puente local (`bridge/` + `webapp/`):** corre en tu PC con un doble clic (`iniciar_windows.bat` o `iniciar_mac_linux.sh`), extrae los mapas directamente desde tu instalación local de WoW (**sin redistribuir arte de Blizzard**) y abre el mapa en vivo + código QR para tu tablet, celular o segundo monitor.

### Requisitos previos
- **World of Warcraft: Forever** (`1.60.x`).
- **Python 3.10 o superior** instalado en el PC donde juegas:
  - **Windows:** descárgalo desde [python.org/downloads](https://www.python.org/downloads/) y marca la casilla **"Add Python to PATH"** (o abre PowerShell y ejecuta `winget install -e --id Python.Python.3.12`).
  - **macOS / Linux:** `python3` instalado (`brew install python` o `sudo apt install python3 python3-venv`).
- *(Para tablet/celular)* El PC y tu iPad/teléfono deben estar en el **mismo Wi-Fi**.

### Primeros pasos (3 pasos)

La forma más sencilla de empezar es instalar el addon desde CurseForge y ejecutar el puente abierto **AzerothCompass Companion Bridge** (app en Bandeja del Sistema) desde [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest).

#### 1. Instalar el addon en WoW: Forever
- **Recomendado (CurseForge):** busca **AzerothCompass** en CurseForge e instálalo.
- **Instalación manual desde GitHub:** clic derecho sobre `instalar_addon_windows.ps1` → *Ejecutar con PowerShell*, o copia `addon/AzerothCompass` dentro de `World of Warcraft\_forever_\Interface\AddOns\`.

#### 2. Descargar y ejecutar el puente local en tu PC
1. Descarga este repositorio (**Code → Download ZIP**, o `Source code (zip)` en [Releases](https://github.com/ghosthien/AzerothCompass/releases)) y **descomprime la carpeta completa** en cualquier lugar cómodo de tu PC, por ejemplo:
   - `C:\AzerothCompass\`
   - `Documentos\AzerothCompass\`
   - `Escritorio\AzerothCompass\`
   - **No** necesitas meter el puente dentro de `World of Warcraft\_forever_\Interface\AddOns\` (ahí solo va el addon). El puente detecta tu instalación de WoW automáticamente.
2. **Importante:** mantén **`iniciar_windows.bat`** (o **`iniciar_mac_linux.sh`**) **siempre dentro de esa misma carpeta** junto a `bridge/` y `webapp/` — **no saques el `.bat` suelto al Escritorio**, o no encontrará los archivos del puente.
   - *Tip para Windows:* si quieres abrirlo desde el Escritorio, haz **clic derecho en `iniciar_windows.bat` → Crear acceso directo** (o *Enviar a → Escritorio*) y mueve solo el **acceso directo**.
3. **Elige cómo iniciar el puente (dos opciones):**
   - **Opción A — App en Bandeja del Sistema (Recomendada en Windows, sin ventana negra):** haz doble clic en **`iniciar_bandeja_windows.bat`**. AzerothCompass corre silenciosamente como el **ícono del fantasma junto al reloj de Windows** con un menú en 1 clic:
     - *Abrir código QR (iPad / Celular)* (o clic izquierdo directo en el fantasma)
     - *Abrir mapa en este PC (2do monitor)*
     - *Copiar enlace Wi-Fi*
     - Casilla **Iniciar con Windows** (activar/desactivar en 1 clic usando solo la carpeta estándar `Startup` de Windows — sin tocar el Registro ni pedir permisos de administrador; al reiniciar el PC, el fantasma arranca solo en < 1 segundo sin abrir consola)
     - *Cambiar idioma (ES / EN)* y *Salir*
   - **Opción B — Modo Consola clásico / portable (sin bandeja, no deja nada en segundo plano):**
     - **Windows:** doble clic en **`iniciar_windows.bat`** (muestra los registros en vivo; al cerrar la ventana se detiene por completo).
     - **macOS / Linux:** abre una terminal dentro de esa carpeta y ejecuta `chmod +x iniciar_mac_linux.sh && ./iniciar_mac_linux.sh`.

La **primera vez únicamente**, cualquiera de los lanzadores crea `.venv`, instala las dependencias automáticamente (`aiohttp`, `qrcode`, `Pillow`, `mss`, `pystray`), extrae tus mapas locales de WoW (~10–15 s) y **abre automáticamente la página del código QR en tu navegador**. Desde la **segunda vez en adelante**, arranca en **1 segundo** sin volver a instalar ni extraer nada *(mantén esta carpeta en tu PC; también puedes activar/desactivar el inicio automático desde `auto_inicio_windows.bat` o directo en el menú del fantasma)*. *(Si el puerto `8080` está ocupado, busca un puerto libre automáticamente o puedes pasar `--port 8081`.)*

#### 3. Abrir en tu iPad, celular o segundo monitor
1. Escanea el **código QR** que se abrió en tu PC desde tu **iPad o celular** (o abre `http://localhost:8080` directamente en un **segundo monitor**).
2. En Safari (iPad/iPhone) toca **Compartir → Añadir a pantalla de inicio** para abrirlo como app en pantalla completa.
3. Si el Firewall de Windows pregunta la primera vez, permite el acceso en **Redes privadas**.

### Sincronización en tiempo real sin `/reload`
- **Movimiento y orientación en vivo:** lectura a 5 Hz interpolada suavemente a 60 FPS en tu dispositivo.
- **Misiones, bolsas y oro en vivo (Pixel Stream v2):** al aceptar, avanzar, completar o entregar misiones —así como al cambiar tu espacio libre de bolsas u oro—, los cambios se transmiten automáticamente por la misma micro-línea de `60×1 px` en ~1–2 segundos **sin necesidad de hacer `/reload`**. Usa `/ac r` (o clic derecho en el botón del fantasma del minimapa) solo si deseas refrescar la lista detallada de cada objeto dentro de tus bolsas.
- **Compatibilidad opcional con Questie:** AzerothCompass funciona 100 % por sí solo con las APIs nativas de WoW. Además, si tienes **Questie** instalado (o cualquier base de datos compatible con Questie), AzerothCompass lee automáticamente sus pines en modo solo lectura como respaldo para misiones clásicas o de pistas que Blizzard no marca de forma nativa.

### Comandos en WoW y botón del minimapa
*(Alias disponibles: `/ac` o `/atm`)*
- **Botón del fantasma en el minimapa:** clic izquierdo abre la guía de conexión y QR, clic derecho sincroniza y recarga (`/ac r`), `Shift + Clic derecho` activa/oculta la micro-línea Pixel, arrastra para moverlo alrededor del minimapa.
- `/ac connect` — Abre la guía de conexión en el juego, enlace de GitHub, URL del QR y selector de puerto.
- `/ac` — Muestra tu zona, `mapID`, coordenadas, misiones y estado de tiempo real.
- `/ac sync` — Envía en vivo todas tus misiones y resumen de bolsas sin hacer `/reload`.
- `/ac r` — Guarda misiones y lista completa de objetos de bolsas y recarga la interfaz.
- `/ac minimap` — Muestra u oculta el botón del fantasma alrededor del minimapa.
- `/ac junk on|off` — Activa o desactiva la venta automática de objetos grises al hablar con mercaderes (mantén `Shift` para omitir).
- `/ac pixel on|off|calibrate|size 2|3|4|6` — Controla, oculta o ajusta la micro-línea de tiempo real (`60×1 px` por defecto).

### Seguridad, cumplimiento y aviso visual
- **100 % solo lectura:** no lee memoria del proceso de WoW, no inyecta DLLs, no envía clics ni teclas y no captura pantalla completa.
- **Aviso visual (micro-línea de `60×1 px` y botón *Calibrar Pixel*):** para transmitir tu posición, misiones y oro en vivo sin leer la memoria del juego, el addon dibuja una micro-línea prácticamente imperceptible de **`60×1 px`** (`1` solo píxel de alto, bloqueada en píxeles físicos para que nunca se agrande en monitores de alto DPI) con brillo atenuado en la esquina superior izquierda. **Esa pequeña esquina debe permanecer destapada** (sin overlays de FPS/Discord ni otras ventanas encima). El botón **Calibrar Pixel** del modal `/ac connect` (o `/ac pixel calibrate`) sirve solo como diagnóstico para resaltar su ubicación 6 segundos y comprobar que nada la tape; también puedes ajustarla con `/ac pixel size 3` (`90×2 px`) u ocultarla por completo con `/ac pixel off`.

  ![Vista ampliada de la micro-línea de 60×1 px en la esquina superior izquierda](assets/pixel-strip-preview.png)

- **Respeto a WoW: Forever `1.60.2+`:** blindaje completo con `issecretvalue` y `pcall`, y bloqueo estricto de coordenadas dentro de instancias/mazmorras (`IsInInstance()`).
- **Respeto a derechos de autor:** no redistribuye texturas de Blizzard; los mapas se ensamblan localmente desde tu propia carpeta `World of Warcraft\Data\`.

---

## License & Contact / Licencia y contacto
**MIT License** — Developed by **Ghost** © 2026 (`ghost.swengineer@proton.me`)  
Repository: https://github.com/ghosthien/AzerothCompass
