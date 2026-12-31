# AGENTS.md — Reglas del Proyecto AzerothCompass

Este documento define las reglas técnicas, restricciones de **World of Warcraft: Forever** y convenciones de arquitectura que cualquier agente (Antigravity, CLI o colaborador humano) DEBE respetar estrictamente antes de modificar código.

---

## 1. Objetivo del proyecto
Crear un mapa interactivo táctil para **iPad y celulares** (vía navegador Safari/Chrome como PWA) conectado a **World of Warcraft: Forever** sin duplicar la pantalla del juego y con **impacto prácticamente nulo en los FPS**.

Arquitectura en 3 capas desacopladas:
1. `addon/AzerothCompass/` — Addon en Lua dentro de *WoW: Forever* (productor de datos).
2. `bridge/` — Puente local en Python (lector de datos + servidor HTTP/WebSocket + QR).
3. `webapp/` — Interfaz PWA en HTML/CSS/JS con Leaflet.js (`L.CRS.Simple`) que renderiza todo usando la GPU del iPad/celular.

---

## 2. Reglas de Seguridad y Cumplimiento (INQUEBRANTABLES)
- **100 % SOLO LECTURA:** El puente de escritorio (`bridge/`) JAMÁS puede leer memoria del proceso de WoW, inyectar DLLs, enganchar funciones del cliente ni enviar clics, pulsaciones de teclado o inputs de vuelta al juego.
- **Sin duplicación de video completa:** Nunca capturar la pantalla entera ni transmitir video/imágenes del juego. Solo se transmiten datos livianos (JSON por WebSocket).
- **Respeto a derechos de autor (para publicación comunitaria):** No subir texturas o mapas extraídos del cliente de Blizzard a un repositorio público de GitHub. Los archivos en `webapp/maps/` deben ignorarse en Git (excepto `LEEME_MAPAS.txt`) y cargarse localmente por `uiMapID`.

---

## 3. Restricciones Técnicas de World of Warcraft: Forever (1.60.x)
Aunque *WoW: Forever* tiene ambientación clásica, su cliente corre sobre **arquitectura moderna de interfaz (base 12.0)**.

### 3.1 Metadatos `.toc`
- Mantener `## Interface: 16001, 16002` (actualizar cuando salga un parche nuevo de Forever).
- Mantener `## AllowLoadGameType: camelot`.

### 3.2 APIs permitidas y blindaje obligatorio
- Usar espacios de nombres modernos: `C_Map`, `C_QuestLog`, `GetPlayerFacing()`. No depender de APIs obsoletas de Classic 1.13.
- **Secret Values (Forever 1.60.x / base 12.0):**
  - Todo valor numérico o string obtenido de APIs de unidad/mapa/misión debe pasar por validación segura (`issecretvalue and issecretvalue(v)`).
  - Envolver llamadas sensibles a APIs en `pcall(...)` para garantizar cero errores de Lua y cero *taint*.
- **Restricciones en Instancias / Mazmorras (Forever 1.60.2+):**
  - Blizzard restringió posicionamiento y `C_Navigation` dentro de instancias/mazmorras.
  - Verificar siempre `local inInstance, instanceType = IsInInstance()`.
  - Cuando `inInstance == true`, NO intentar leer coordenadas del jugador ni de grupo; enviar `"inInstance": true, "x": null, "y": null` para que el iPad muestre elegantemente *"En instancia — última posición conocida"*.
- **Mapas modificados por Forever:**
  - *Forever* incluye zonas nuevas y remodeladas respecto al Classic original (ej. Isla de Zephras, Monte Hyjal, Clarofluvial). Todas las imágenes de mapas se indexan estrictamente por `uiMapID` real devuelto por `C_Map.GetBestMapForUnit("player")`.

---

## 4. Especificación Técnica de Etapas

### Etapa 1 — MVP Funcional (`SavedVariables`) [IMPLEMENTADA]
- El addon serializa el estado a JSON dentro de `AzerothCompassDB.payload`.
- `bridge/bridge.py` observa cambios en `AzerothCompass.lua` (se actualiza con `/ac r`, `/atm r` o `/logout`) y emite por WebSocket `/ws`.
- Sirve la PWA en `/` y un código QR nítido en `/qr`.

### Etapa 2 — Tiempo Real mediante Micro-Franja de Píxeles (*Pixel Bridge*) [IMPLEMENTADA]
- **Principio:** El addon pinta una tira diminuta en una esquina superior izquierda (o configurable) con celdas de color sólido de solo lectura.
- **Escala física:** En Lua usar `frame:SetIgnoreParentScale(true)` (si está disponible) o compensar con `UIParent:GetEffectiveScale()`, usando celdas de al menos `3x3` o `4x4` píxeles físicos para resistir escalado DPI de Windows (100 %, 125 %, 150 %) y suavizado.
- **Colores robustos (cuantizados):** Usar niveles RGB bien separados (ej. 8 colores con canales en `0` o `255`, 3 bits por celda; o 4 niveles por canal bien espaciados) para evitar errores por compresión/gamma/HDR.
- **Estructura del paquete binario en vivo (solo datos dinámicos, < 32 bytes):**
  - `Magic / Sync Header` (2–3 celdas de colores fijos de calibración, ej. Magenta-Cian-Amarillo) para auto-localizar y validar la tira.
  - `Version` (4 bits) + `Flags` (4 bits: `inInstance`, `inCombat`, `hasQuestUpdate`).
  - `uiMapID` (16 bits).
  - `X` normalizada `0..65535` (16 bits, precisión `0.0015 %`).
  - `Y` normalizada `0..65535` (16 bits).
  - `Facing` en radianes mapeado a `0..65535` (16 bits).
  - `CRC-8` o `Checksum` (8 bits): si no coincide, el puente descarta silenciosamente el frame (evita saltos falsos durante pantallas de carga o alt-tab).
- **Híbrido inteligente (lo mejor de ambos mundos):**
  - La **tira de píxeles** solo manda `mapId, x, y, facing, flags` a `4–5 Hz` (ultra liviano, sin texto).
  - Las **misiones, títulos y objetivos** se siguen cargando desde `SavedVariables` (y se refrescan cuando cambia el log o al recargar), combinando ambos orígenes en `bridge/bridge.py`.
- **Captura liviana en Python:** Usar `mss` capturando únicamente un rectángulo pequeño (ej. `200x20 px`) en la esquina calibrada. Nunca capturar toda la pantalla en el bucle principal.

---

## 5. Convenciones de Código y Pruebas
- **Addon (Lua):** Código modular, sin librerías externas pesadas (mantenerlo nativo y liviano). Comentarios claros en español.
- **Bridge (Python 3.10+):** Usar `.venv` local, `aiohttp` asíncrono, configuración en `bridge/config.json` (no hardcodear rutas personales en el código fuente).
- **Webapp (PWA):** Sin build step obligatorio en Etapa 1/2 (HTML/JS limpio o migración opcional a Vite solo si la UI crece mucho). Mantener compatibilidad total con **Safari en iPadOS** (`-webkit-backdrop-filter`, `viewport-fit=cover`, eventos táctiles fluidos).
- **Verificación antes de dar por cerrada una tarea:**
  1. Verificar sintaxis Python (`python -m py_compile bridge/bridge.py`).
  2. Probar que `GET /`, `GET /qr` y `GET /api/state` respondan `200 OK`.
  3. Confirmar que el WebSocket entrega el JSON esperado y no arroja errores en consola del navegador.
