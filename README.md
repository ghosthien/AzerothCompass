# AzerothCompass (v1.0.0 — WoW: Forever)

**Desarrollado por Ghost · © 2026** (`ghost.swengineer@proton.me`)  
**Repositorio oficial:** https://github.com/ghosthien/AzerothCompass

Mapa interactivo en tiempo real para **iPad, celulares y segundos monitores** vía navegador PWA — **100 % solo lectura**, sin duplicar la pantalla del juego y con impacto prácticamente nulo en los FPS.

---

## ¿Por qué tiene 2 partes (Addon + Puente local)?
Por seguridad de Blizzard, los addons en Lua dentro de World of Warcraft **no pueden abrir conexiones de red ni ejecutar programas externos**. Por eso **AzerothCompass** funciona en dos piezas limpias y abiertas:
1. **Addon en Lua (`addon/AzerothCompass/`):** se instala en WoW (desde CurseForge o con `instalar_addon_windows.ps1`). Exporta datos de solo lectura (`SavedVariables` + micro-tira de píxeles).
2. **Puente local (`bridge/` + `webapp/`):** corre en tu PC con un doble clic (`iniciar_windows.bat` o `iniciar_mac_linux.sh`), extrae los mapas directamente desde tu instalación local de WoW (sin redistribuir arte de Blizzard) y abre el mapa + código QR para tu tablet, celular o segundo monitor.

---

## Requisitos previos
- **World of Warcraft: Forever** (`1.60.x`).
- **Python 3.10 o superior** instalado en el PC donde juegas:
  - **Windows:** descárgalo desde [python.org/downloads](https://www.python.org/downloads/) y marca la casilla **"Add Python to PATH"** (o abre PowerShell y ejecuta `winget install -e --id Python.Python.3.12`).
  - **macOS / Linux:** `python3` instalado (`brew install python` o `sudo apt install python3 python3-venv`).
- *(Para tablet/celular)* El PC y tu iPad/teléfono deben estar en el **mismo Wi-Fi**.

---

## Inicio rápido (3 pasos)

### 1. Instalar el addon en WoW: Forever
- **Desde CurseForge:** busca **AzerothCompass** e instálalo.
- **Manualmente desde este repo:** ejecuta clic derecho → *Ejecutar con PowerShell* sobre `instalar_addon_windows.ps1`, o copia `addon/AzerothCompass` dentro de `World of Warcraft\_forever_\Interface\AddOns\`.

### 2. Descargar y ejecutar el puente local en tu PC
1. Descarga el proyecto desde GitHub (**Code → Download ZIP**, o `Source code (zip)` en [Releases](https://github.com/ghosthien/AzerothCompass/releases)) y **descomprime la carpeta completa** en cualquier lugar cómodo de tu PC, por ejemplo:
   - `C:\AzerothCompass\`
   - `Documentos\AzerothCompass\`
   - `Escritorio\AzerothCompass\`
   - **No** necesitas meter el puente dentro de `World of Warcraft\_forever_\Interface\AddOns\` (ahí solo va el addon instalado por CurseForge o `addon/AzerothCompass/`). El puente detecta tu instalación de WoW automáticamente.
2. **Importante:** mantén `iniciar_windows.bat` (o `iniciar_mac_linux.sh`) **siempre dentro de esa misma carpeta** junto a `bridge/` y `webapp/` — **no saques el `.bat` suelto al Escritorio**, o no encontrará los archivos del puente.
   - *Tip para Windows:* si quieres abrirlo desde el Escritorio, haz **clic derecho en `iniciar_windows.bat` → Crear acceso directo** (o *Enviar a → Escritorio*) y mueve solo el **acceso directo**.
3. Ejecuta el puente:
   - **Windows:** doble clic en **`iniciar_windows.bat`**.
   - **macOS / Linux:** abre una terminal dentro de esa carpeta y ejecuta `chmod +x iniciar_mac_linux.sh && ./iniciar_mac_linux.sh`.

La primera vez el script crea `.venv`, instala las dependencias automáticamente, extrae los mapas desde tu carpeta local de WoW y **abre automáticamente la página del código QR en tu navegador**.
*(Si el puerto `8080` está ocupado, el puente busca automáticamente un puerto libre o puedes pasar `--port 8081`.)*

### 3. Abrir en tu iPad, celular o segundo monitor
1. Escanea el **código QR** que se abrió en tu PC desde tu **iPad o celular** (o abre `http://localhost:8080` directamente en un **segundo monitor**).
2. En Safari (iPad/iPhone) toca **Compartir → Añadir a pantalla de inicio** para abrirlo como app en pantalla completa.
3. Si el Firewall de Windows pregunta al iniciar por primera vez, permite el acceso en **Redes privadas**.

---

## Comandos dentro de WoW: Forever
*(Alias disponibles: `/ac` o `/atm`)*
- `/ac connect` — Abre la guía de conexión en el juego, enlace de descarga, URL del QR y selector de puerto.
- `/ac` — Muestra tu zona, `mapID`, coordenadas, misiones y estado de tiempo real.
- `/ac sync` — Envía en vivo todas tus misiones y bolsas por Pixel Stream sin hacer `/reload`.
- `/ac r` — Guarda misiones y lista completa de objetos de bolsas y recarga la interfaz.
- `/ac minimap` — Muestra u oculta el botón del fantasma alrededor del minimapa.
- `/ac junk on|off` — Activa o desactiva la venta automática de objetos grises al hablar con mercaderes (mantén `Shift` para omitir).
- `/ac pixel on|off|calibrate|size 2|3|4|6` — Controla, oculta o ajusta la micro-línea de tiempo real (`60×1 px` por defecto).

> **Sincronización en vivo sin `/reload`:** al aceptar, avanzar, completar o entregar misiones —así como al cambiar tu espacio de bolsas u oro—, el addon transmite los cambios automáticamente por la misma micro-línea de `60×1 px` (Pixel Stream v2) en ~1–2 segundos, sin necesidad de recargar la interfaz. Usa `/ac r` (o clic derecho en el botón del minimapa) solo si deseas refrescar la lista detallada de cada objeto dentro de tus bolsas.

---

## Seguridad y cumplimiento
- **100 % solo lectura:** no lee memoria del proceso de WoW, no inyecta DLLs, no envía clics ni teclas y no captura pantalla completa.
- **Aviso visual (micro-línea de `1 px` en tiempo real):** para actualizar tu flecha 5 veces por segundo sin leer la memoria del juego ni hacer `/reload`, el addon dibuja una micro-línea prácticamente imperceptible de **`60×1 px`** (`1` solo píxel de alto) con brillo atenuado en la esquina superior izquierda (borde del monitor). Es completamente intencional y segura; puedes agrandarla si usas escalado fraccional con `/ac pixel size 3` (`90×2 px`) o `/ac pixel size 4`, u ocultarla por completo con `/ac pixel off` (en ese caso el mapa se actualiza al usar `/ac r`).

  ![Vista ampliada de la micro-línea de 60×1 px en la esquina superior izquierda](assets/pixel-strip-preview.png)
- **Respeto a WoW: Forever 1.60.2+:** blindaje completo con `issecretvalue` y `pcall`, y bloqueo estricto de coordenadas dentro de instancias/mazmorras (`IsInInstance()`).
- **Derechos de autor:** no redistribuye texturas de Blizzard; los mapas se ensamblan localmente desde tu propia carpeta `World of Warcraft\Data\`.

## Empaquetar el addon para CurseForge (solo Lua, sin `.exe`)
```powershell
.\.venv\Scripts\python.exe bridge\build_curseforge_zip.py
```
Genera `dist/AzerothCompass-v1.0.0.zip` listo para subir a CurseForge.

---

## Licencia y contacto
MIT License — Desarrollado por **Ghost** © 2026 (`ghost.swengineer@proton.me`).
