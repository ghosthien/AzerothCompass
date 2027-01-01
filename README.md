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

### Why does AzerothCompass have 2 parts (Addon + Companion App)?
For security reasons, World of Warcraft addons run in a sandbox and **cannot open network connections or launch external programs**. Because of this, **AzerothCompass** works in two clean, 100% open-source parts:
1. **In-Game Addon (`addon/AzerothCompass/`):** Pure Lua addon installed in WoW (via CurseForge or `instalar_addon_windows.ps1`). Exports 100% read-only data (`SavedVariables` + a tiny `60×1 px` optical strip).
2. **Local Companion App (`AzerothCompass-Companion.exe` or open-source Python bridge):** Runs locally on your PC, reads zone map tiles directly from your own local WoW installation (**zero Blizzard textures are redistributed**), and serves the live map + QR code to your iPad, phone, or second monitor.

---

### Getting Started (3 Steps)

The easiest way to get started is to install the addon from **CurseForge** and download the standalone **AzerothCompass Companion App** from [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest) — **no Python installation required**.

#### Step 1 — Install the Addon in WoW: Forever
- **Recommended (CurseForge):** Search for **AzerothCompass** on CurseForge and install it.
- **Strongly Recommended Companion Addon — Questie:** AzerothCompass works standalone using Blizzard's native quest APIs, **however installing [Questie](https://www.curseforge.com/wow/addons/questie) (for WoW: Forever) is strongly recommended** so AzerothCompass can read (100% read-only) all classic/hint quest pins and **exact multi-zone irregular spawn areas** (e.g. showing every hunting camp for a quest when selected).
- **Manual install from GitHub:** Right-click `instalar_addon_windows.ps1` → *Run with PowerShell*, or copy `addon/AzerothCompass` into `World of Warcraft\_forever_\Interface\AddOns\`.

#### Step 2 — Run the Companion App on your PC (Choose Option 1 or Option 2)

##### Option 1 — Windows System Tray App (`AzerothCompass-Companion.exe`) [Recommended · No Python Required]
1. Download **`AzerothCompass-Companion.exe`** from [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest) and save it anywhere you like (Desktop, Documents, etc.).
2. **Double-click `AzerothCompass-Companion.exe`** — no installer, no Python, and no black console window:
   - The **Ghost icon** appears quietly in your **Windows System Tray** (next to the clock) and opens your **QR code** automatically in the browser.
   - On **first launch only**, it reads your local WoW: Forever installation to assemble the zone maps (~10–15 seconds, stored in `%LOCALAPPDATA%\AzerothCompass\maps\`). From the second launch onward, it starts in **1 second**.
3. **Does it run automatically when I turn on my PC?**
   - **No, not by default.** It does **not** add itself to Windows Startup unless you choose to. You simply open it when you want to play WoW, and right-click the Ghost icon → **Exit AzerothCompass** when you finish (0% CPU, 0 MB RAM).
   - **Optional Auto-Start:** If you prefer not to open it manually every session, right-click the Ghost icon → click **"Enable start with Windows"**. It will then start silently in the System Tray on boot (no browser popup, no console). You can click **"Disable start with Windows"** at any time in 1 click to turn it off immediately.
   - **Windows SmartScreen note:** Because this is a free, independent open-source app without a commercial code-signing certificate, Windows SmartScreen may show *"Windows protected your PC"* on the first launch. Click **More info → Run anyway** (or audit/run the open-source Python scripts in Option 2 below, or rebuild the `.exe` yourself).
4. **System Tray Menu (Right-click Ghost icon):**
   - *Open QR Code (iPad / Phone)* (or left-click the Ghost icon)
   - *Open Map on this PC (2nd Monitor)*
   - *Copy Wi-Fi Link*
   - *Enable / Disable start with Windows* (1-click toggle)
   - *Refresh local WoW maps* (handy after WoW: Forever patches)
   - *Switch language to: Español / English* and *Exit AzerothCompass*

##### Option 2 — Open-Source Script (`.bat` / `.sh`) [Requires Python 3.10+ · Windows, macOS & Linux]
Use this option if you are on **macOS / Linux**, or on Windows if you prefer running directly from the open-source Python scripts instead of the `.exe`.
- **Requirement:** **Python 3.10 or newer** installed on your PC:
  - **Windows:** Download from [python.org/downloads](https://www.python.org/downloads/) and check **"Add Python to PATH"** (or run `winget install -e --id Python.Python.3.12` in PowerShell).
  - **macOS / Linux:** `brew install python` or `sudo apt install python3 python3-venv`.
- **How to run:**
  1. Download `Source code (zip)` from [Releases](https://github.com/ghosthien/AzerothCompass/releases) and **extract the full folder** anywhere on your PC (e.g. `C:\AzerothCompass\`). Keep the `.bat` / `.sh` file inside that folder next to `bridge/` and `webapp/`.
  2. **Windows (Console mode — stops completely when closed):** Double-click **`iniciar_windows.bat`**.
  3. **Windows (Tray mode via Python):** Double-click **`iniciar_bandeja_windows.bat`**.
  4. **macOS / Linux:** Run `chmod +x iniciar_mac_linux.sh && ./iniciar_mac_linux.sh`.
  - On first run only, the script creates `.venv`, installs dependencies (`aiohttp`, `qrcode`, `Pillow`, `mss`, `pystray`), extracts local maps, and opens the QR page. From the second run onward it starts in 1 second.

*(You can also rebuild `AzerothCompass-Companion.exe` yourself from source at any time by running `.venv\Scripts\python.exe bridge\build_windows_exe.py`.)*

#### Step 3 — Open on iPad, Phone, or Second Monitor
1. Make sure your PC and iPad/phone are on the **same Wi-Fi network** and scan the **QR code** (or open `http://localhost:8080` directly on a **second monitor**).
2. In iPad/iPhone Safari, tap **Share → Add to Home Screen** to use it full-screen like a native app.
3. If Windows Firewall asks on first launch, allow access on **Private networks**.

---

### Key Features
- **Real-Time Movement & Facing:** 5 Hz read-only tracking smoothly interpolated to 60 FPS on your tablet/browser.
- **Live Quests, Bags, Gold & Corpse Without `/reload` (Pixel Stream v2):** Accepting, progressing, completing, or turning in quests, bag free slots, gold, and your **corpse tombstone location when you die** sync automatically over the `60×1 px` strip in ~1–2 seconds with no `/reload` needed.
- **Official WoW: Forever Colors, Smart Action Icons, Live XP, Non-Blocking Quest Card & Multi-Zone Irregular Areas:** Active quest pins use WoW: Forever's native quest difficulty API (**Gray**, **Green**, **Yellow**, **Orange**, **Red**), display an objective icon — **Sword** (Kill), **Skull + Sword** (Kill & Loot), **Pouch** (Gather), and **Cogwheel** (Interact) — plus a visible **level badge** directly on each pin. Quests are sorted from lowest to highest level with dedicated **Dungeon** (`Calabozo`), Class, and Seasonal filters and show **live XP rewards** scaled to your level. Selecting any quest highlights **all of its irregular translucent cyan hunting/gathering zones** (1 to 10 zones) with a **non-blocking bottom quest card** (including a 1-click **All zones** fit button and tap-to-GPS on any secondary hunting camp).
- **Exact-Coordinate Services & Persistent Map Filters (50 Zones):** Includes **149 verified repair hubs** and **58 faction-filtered Innkeepers** (automatically showing only your faction's + Neutral Hearthstone inns) across Kalimdor, Eastern Kingdoms, capitals, and WoW: Forever zones (Mount Hyjal, Zephras Isle, Riverglades, Shen'dralas), alongside flight masters, boats, zeppelins, mailboxes, auction houses, and class/profession trainers — anchored to their exact map coordinates with screen-pixel micro-spacing on zoom, plus a persistent right-side **Map Filters** panel (*Show all / Quests only* presets and individual layer toggles).
- **Questie Compatibility (6,152 Quests):** Works 100% standalone using WoW's native APIs, and automatically reads **Questie** in 100% read-only mode across all 6,152 WoW: Forever quests for classic/hint markers and exact multi-zone irregular spawn polygons.
- **Live GPS Guidance & Distance in Meters:** Tap **GPS Route** on any quest, corpse, repair vendor, innkeeper, flight master, mailbox, auction house, trainer, or custom note to draw a live route line with real-time distance (`m` / `km`) and directional arrow.
- **Custom Map Notes & Persistent Pins:** Long-press (tablet/phone) or right-click (PC) anywhere on the map to save your own notes and markers (farming spots, rare spawns, reminders) with live distance to your character and 1-click GPS routing.
- **Interactive World & Continent Map + Zone Links:** Tap neighboring zone arrows or the Globe button to explore Kalimdor, Eastern Kingdoms, or any zone map, and jump back to your live zone in 1 tap.
- **Read-Only Bag Viewer & Auto-Sell Gray Junk:** Check your free bag slots, gold, and item list on your tablet/browser without opening bags in-game, plus optional automatic selling of gray junk items at vendors (`/ac junk on|off`).
- **Full Mobile & Bilingual UI (EN / ES):** Dedicated bottom dock for Quests and Bags on smartphones, Cinema Mode, Dark/Parchment themes, breadcrumb trail, live party pins, and automatic English/Spanish interface detection.

### In-Game Commands & Minimap Button
*(Both `/ac` and `/atm` work identically)*
- **Minimap Ghost Button:** Left-click to open the setup guide & QR link, right-click to sync full bag item details & reload (`/ac r`), `Shift + Right-click` to toggle the live pixel strip, drag to move around the minimap.
- `/ac connect` — Open the in-game setup guide, GitHub link, QR URL, and port selector.
- `/ac` — Print current zone, `mapID`, coordinates, quest count, and live status.
- `/ac sync` — Push all current quests & bag summary live without `/reload`.
- `/ac r` — Save quests & full item-by-item bag list and reload UI.
- `/ac minimap` — Show or hide the minimap button.
- `/ac junk on|off` — Toggle automatic selling of gray junk items at vendors (hold `Shift` to skip).
- `/ac pixel on|off|calibrate|size 2|3|4|6` — Toggle, calibrate, or resize the real-time strip (default: `2` = `60×1 px`).

### Safety, Compliance & Visual Notice
- **100% Read-Only:** Never reads WoW process memory, never injects DLLs, never sends clicks/keys, and never captures full-screen video.
- **Visual Notice (`60×1 px` Real-Time Strip & Calibrate Pixel):** To stream live position, quests, corpse, and gold without reading game memory, the addon renders a virtually imperceptible, dimmed **`60×1 px`** strip (`1 px` tall, locked to physical pixels) at the very top-left corner of your screen. **Keep that tiny top-left corner uncovered** (avoid placing FPS/Discord overlays over it). Use **Calibrate Pixel** in `/ac connect` (or `/ac pixel calibrate`) to highlight it for 6 seconds and verify nothing blocks it. Note that hiding it with `/ac pixel off` pauses real-time movement/live updates (the map will still sync whenever you use `/ac r` or `/reload`).

  ![Zoomed preview of the 60x1 px real-time strip at the top-left edge](assets/pixel-strip-preview.png)

- **WoW: Forever `1.60.2+` Safe:** Full `issecretvalue` & `pcall` guards and strict instance coordinate blocking (`IsInInstance()`).
- **Copyright-Clean:** Zero Blizzard textures are distributed in GitHub or inside `AzerothCompass-Companion.exe`; zone maps are assembled locally from your own `World of Warcraft/Data/` folder.

---

<a id="español"></a>
## Español

### ¿Por qué tiene 2 partes (Addon + App Compañera)?
Por seguridad de Blizzard, los addons en Lua dentro de World of Warcraft **no pueden abrir conexiones de red ni ejecutar programas externos**. Por eso **AzerothCompass** funciona en dos piezas limpias y 100 % de código abierto:
1. **Addon en Lua (`addon/AzerothCompass/`):** addon puro en Lua instalado en WoW (desde CurseForge o con `instalar_addon_windows.ps1`). Exporta datos 100 % de solo lectura (`SavedVariables` + una micro-línea óptica de `60×1 px`).
2. **App Compañera local (`AzerothCompass-Companion.exe` o puente Python abierto):** corre localmente en tu PC, lee los mapas directamente desde tu instalación local de WoW (**sin redistribuir texturas de Blizzard**) y sirve el mapa en vivo + código QR a tu iPad, celular o segundo monitor.

---

### Primeros pasos (3 pasos)

La forma más sencilla de empezar es instalar el addon desde **CurseForge** y descargar la app de escritorio independiente **AzerothCompass Companion** desde [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest) — **no necesitas instalar Python**.

#### Paso 1 — Instalar el addon en WoW: Forever
- **Recomendado (CurseForge):** busca **AzerothCompass** en CurseForge e instálalo.
- **Addon compañero muy recomendado — Questie:** AzerothCompass funciona por sí solo con las APIs nativas de Blizzard, **pero recomendamos instalar [Questie](https://www.curseforge.com/wow/addons/questie) (para WoW: Forever)** para que AzerothCompass pueda leer (100 % solo lectura) todos los pines de misiones clásicas/de pistas y **todas las áreas irregulares de spawn por zona** (mostrando cada campamento de la misión al seleccionarla).
- **Instalación manual desde GitHub:** clic derecho sobre `instalar_addon_windows.ps1` → *Ejecutar con PowerShell*, o copia `addon/AzerothCompass` dentro de `World of Warcraft\_forever_\Interface\AddOns\`.

#### Paso 2 — Ejecutar la App Compañera en tu PC (Elige Opción 1 u Opción 2)

##### Opción 1 — App en Bandeja del Sistema (`AzerothCompass-Companion.exe`) [Recomendada · Sin instalar Python]
1. Descarga el archivo **`AzerothCompass-Companion.exe`** desde [GitHub Releases](https://github.com/ghosthien/AzerothCompass/releases/latest) y guárdalo donde prefieras (Escritorio, Documentos, etc.).
2. **Haz doble clic en `AzerothCompass-Companion.exe`** — no requiere instalador, no requiere Python y no abre ninguna ventana negra de consola:
   - Aparecerá el **ícono del fantasma en tu Bandeja del Sistema** (junto al reloj de Windows) y se abrirá automáticamente el **código QR** en tu navegador.
   - **Solo la primera vez**, extrae automáticamente los mapas locales desde tu carpeta de WoW: Forever (~10–15 segundos, guardados en `%LOCALAPPDATA%\AzerothCompass\maps\`). Desde la segunda vez en adelante, inicia en **1 segundo**.
3. **¿Se abre sola al encender el computador o consume recursos?**
   - **No, por defecto NO se inicia con Windows.** No toca el inicio del sistema salvo que tú lo actives. Puedes abrirla solo cuando vayas a jugar WoW y cerrarla con clic derecho en el fantasma → **Salir de AzerothCompass** (0 % CPU, 0 MB RAM).
   - **Inicio automático opcional:** si prefieres no abrirla manualmente cada vez que juegas, haz clic derecho en el fantasma → pulsa **"Activar inicio con Windows"**. A partir de ahí arrancará en silencio junto al reloj (sin abrir navegador ni consola). Puedes pulsar **"Desactivar inicio con Windows"** en cualquier momento con 1 clic para desactivarlo al instante.
   - **Aviso de Windows SmartScreen:** al ser una app independiente, gratuita y de código abierto sin certificado comercial de pago, Windows SmartScreen puede mostrar *"Windows protegió su PC"* la primera vez que la abras. Pulsa **Más información → Ejecutar de todas formas** (o usa la Opción 2 ejecutando el código fuente en Python, o compila el `.exe` tú mismo).
4. **Menú de la Bandeja del Sistema (Clic derecho en el ícono del fantasma):**
   - *Abrir código QR (iPad / Celular)* (o clic izquierdo directo en el fantasma)
   - *Abrir mapa en este PC (2do monitor)*
   - *Copiar enlace Wi-Fi*
   - *Activar / Desactivar inicio con Windows* (en 1 clic)
   - *Actualizar mapas locales de WoW* (útil tras nuevos parches de WoW: Forever)
   - *Cambiar idioma a: English / Español* y *Salir de AzerothCompass*

##### Opción 2 — Script abierto (`.bat` / `.sh`) [Requiere Python 3.10+ · Windows, macOS y Linux]
Usa esta opción si estás en **macOS / Linux**, o en Windows si prefieres ejecutar el puente directamente desde el código fuente en Python en lugar del `.exe`.
- **Requisito:** tener **Python 3.10 o superior** instalado en tu PC:
  - **Windows:** descárgalo desde [python.org/downloads](https://www.python.org/downloads/) y marca **"Add Python to PATH"** (o ejecuta `winget install -e --id Python.Python.3.12` en PowerShell).
  - **macOS / Linux:** `brew install python` o `sudo apt install python3 python3-venv`.
- **Cómo ejecutarlo:**
  1. Descarga `Source code (zip)` desde [Releases](https://github.com/ghosthien/AzerothCompass/releases) y **descomprime la carpeta completa** en cualquier ubicación (ej. `C:\AzerothCompass\`). Mantén el archivo `.bat` / `.sh` dentro de esa carpeta junto a `bridge/` y `webapp/`.
  2. **Windows (Modo Consola — se detiene por completo al cerrar la ventana):** doble clic en **`iniciar_windows.bat`**.
  3. **Windows (Modo Bandeja vía Python):** doble clic en **`iniciar_bandeja_windows.bat`**.
  4. **macOS / Linux:** ejecuta `chmod +x iniciar_mac_linux.sh && ./iniciar_mac_linux.sh`.
  - Solo la primera vez crea `.venv`, instala las dependencias (`aiohttp`, `qrcode`, `Pillow`, `mss`, `pystray`), extrae tus mapas locales y abre el QR. Desde la segunda vez arranca en 1 segundo.

*(También puedes compilar tu propio `AzerothCompass-Companion.exe` desde el código fuente ejecutando `.venv\Scripts\python.exe bridge\build_windows_exe.py`.)*

#### Paso 3 — Abrir en tu iPad, celular o segundo monitor
1. Asegúrate de que tu PC y tu iPad/celular estén en el **mismo Wi-Fi** y escanea el **código QR** (o abre `http://localhost:8080` directo en tu **segundo monitor**).
2. En Safari (iPad/iPhone) toca **Compartir → Añadir a pantalla de inicio** para usarlo a pantalla completa como app nativa.
3. Si el Firewall de Windows pregunta la primera vez, permite el acceso en **Redes privadas**.

---

### Funciones principales
- **Movimiento y orientación en vivo:** lectura a 5 Hz interpolada suavemente a 60 FPS en tu tablet o navegador.
- **Misiones, bolsas, oro y cadáver en vivo sin `/reload` (Pixel Stream v2):** al aceptar, avanzar, completar o entregar misiones, cambiar espacio de bolsas/oro o **morir (marca tu tumba/cadáver en el mapa con ruta GPS)**, todo se actualiza automáticamente en ~1–2 segundos sin recargar la interfaz.
- **Colores oficiales de WoW: Forever, íconos de acción, XP en vivo, ficha inferior sin tapar y zonas irregulares:** cada pin usa la API nativa de dificultad de WoW: Forever (**Gris**, **Verde**, **Amarillo**, **Naranja**, **Rojo**), muestra un ícono según su objetivo — **Espada** (Matar), **Calavera + Espada** (Matar y recoger), **Bolsa** (Recolección) y **Engranaje** (Interactuar) — y su **nivel visible sobre el pin**. La lista ordena de menor a mayor nivel con filtros de **Calabozo**, Clase y Estacional y muestra la **experiencia (XP) en vivo**. Al seleccionar una misión se dibujan **todas sus zonas celestes irregulares** (1 a 10 zonas) con una **ficha inferior flotante que nunca tapa el mapa** (con botón **Ver zonas** y ruta GPS directa tocando cualquier campamento secundario).
- **Servicios en coordenadas exactas y panel persistente de Filtros del mapa (50 zonas):** incluye **149 puntos verificados de reparación** y **58 posaderos filtrados automáticamente por tu facción** (solo tu facción + neutrales) en Kalimdor, Reinos del Este, capitales y zonas de WoW: Forever (Monte Hyjal, Isla de Zephras, Clarofluvial, Shen'dralas), junto con vuelos, barcos, zepelines, buzones, subastas e instructores — siempre anclados a su coordenada exacta con micro-separación en píxeles al hacer zoom y un panel derecho de **Filtros del mapa** (*Mostrar todo / Solo misiones* e interruptores individuales guardados).
- **Compatibilidad con Questie (6.152 misiones):** funciona 100 % solo con APIs nativas de WoW, y si tienes **Questie** instalado lee su base en modo 100 % solo lectura en las 6.152 misiones para pines clásicos/de pistas y polígonos exactos multi-zona.
- **Guía GPS en vivo y distancia en metros:** pulsa **Ruta GPS** en cualquier misión, cadáver, reparación, posadero, vuelo, buzón, subasta, instructor o nota propia para trazar una línea en vivo con distancia (`m` / `km`) y flecha direccional.
- **Notas personalizadas y pines persistentes en el mapa:** mantén presionado (iPad/celular) o haz clic derecho (PC) en cualquier punto del mapa para guardar tus propias notas y marcas (rutas de farmeo, enemigos raros, recordatorios) con distancia en vivo y ruta GPS en 1 clic.
- **Mapa interactivo de Continentes/Azeroth y enlaces entre zonas:** toca las flechas de zonas vecinas o el botón del globo para explorar Kalimdor, Reinos del Este o cualquier zona y vuelve a tu mapa real con un toque.
- **Visor de bolsas solo lectura y auto-venta de grises:** revisa espacio libre, oro y objetos de tus bolsas desde el mapa sin tapar el juego, además de venta automática opcional de objetos grises al hablar con mercaderes (`/ac junk on|off`).
- **Diseño móvil y bilingüe (ES / EN):** botones inferiores dedicados para Misiones y Bolsas en celulares, Modo Cine, temas Oscuro/Pergamino, rastro recorrido, pines de grupo en vivo y detección automática de idioma.

### Comandos en WoW y botón del minimapa
*(Alias disponibles: `/ac` o `/atm`)*
- **Botón del fantasma en el minimapa:** clic izquierdo abre la guía de conexión y QR, clic derecho sincroniza detalle completo de objetos de bolsas y recarga (`/ac r`), `Shift + Clic derecho` activa/oculta la micro-línea Pixel, arrastra para moverlo alrededor del minimapa.
- `/ac connect` — Abre la guía de conexión en el juego, enlace de GitHub, URL del QR y selector de puerto.
- `/ac` — Muestra tu zona, `mapID`, coordenadas, misiones y estado de tiempo real.
- `/ac sync` — Envía en vivo todas tus misiones y resumen de bolsas sin hacer `/reload`.
- `/ac r` — Guarda misiones y lista detallada de objetos de bolsas y recarga la interfaz.
- `/ac minimap` — Muestra u oculta el botón del fantasma alrededor del minimapa.
- `/ac junk on|off` — Activa o desactiva la venta automática de objetos grises al hablar con mercaderes (mantén `Shift` para omitir).
- `/ac pixel on|off|calibrate|size 2|3|4|6` — Controla, oculta o ajusta la micro-línea de tiempo real (`60×1 px` por defecto).

### Seguridad, cumplimiento y aviso visual
- **100 % solo lectura:** no lee memoria del proceso de WoW, no inyecta DLLs, no envía clics ni teclas y no captura pantalla completa.
- **Aviso visual (micro-línea de `60×1 px` y botón *Calibrar Pixel*):** para transmitir tu posición, misiones, cadáver y oro en vivo sin leer la memoria del juego, el addon dibuja una micro-línea prácticamente imperceptible de **`60×1 px`** (`1` píxel de alto, bloqueada en píxeles físicos) en la esquina superior izquierda. **Mantén esa pequeña esquina destapada** (sin overlays de FPS/Discord encima). El botón **Calibrar Pixel** de `/ac connect` (o `/ac pixel calibrate`) resalta su ubicación 6 segundos para comprobar que nada la tape. Ten en cuenta que ocultarla con `/ac pixel off` pausa el seguimiento en tiempo real (el mapa seguirá sincronizando manualmente cada vez que uses `/ac r` o `/reload`).

  ![Vista ampliada de la micro-línea de 60×1 px en la esquina superior izquierda](assets/pixel-strip-preview.png)

- **Respeto a WoW: Forever `1.60.2+`:** blindaje completo con `issecretvalue` y `pcall`, y bloqueo estricto de coordenadas dentro de instancias/mazmorras (`IsInInstance()`).
- **Respeto a derechos de autor:** cero texturas de Blizzard en GitHub ni dentro de `AzerothCompass-Companion.exe`; los mapas se ensamblan localmente desde tu propia carpeta `World of Warcraft\Data\`.

---

## License & Contact / Licencia y contacto
**GNU General Public License v3.0 (GPL-3.0)** — Developed by **Ghost** © 2026 (`ghost.swengineer@proton.me`)  
Repository: https://github.com/ghosthien/AzerothCompass
