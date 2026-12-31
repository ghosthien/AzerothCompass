# PLAN.md — Hoja de Ruta de AzerothCompass (WoW: Forever · v1.0.0)

Plan paso a paso diseñado para ejecutarse de forma iterativa en **Antigravity**.

---

## Fase 0 — Configuración del Entorno Local (10 min)
**Objetivo:** Conectar este repositorio con tu instalación real de *WoW: Forever* sin copias manuales.

- [ ] Localizar `World of Warcraft\_forever_\Interface\AddOns` y `WTF\Account\<TU_CUENTA>\SavedVariables`.
- [x] Crear enlace simbólico (*symlink* o *junction* en Windows) desde `addon/AzerothCompass` hacia `Interface\AddOns\AzerothCompass` para que cada cambio en Antigravity se refleje en WoW tras `/reload`.
- [x] Configurar `bridge/config.json` con autodetección automática de `AzerothCompass.lua`.
- [ ] Crear `.venv`, instalar `bridge/requirements.txt` y abrir el puerto TCP `8080` en el Firewall de Windows (perfil Privado).

**Criterio de éxito:** `http://localhost:8080/qr` abre sin errores y el iPad carga el Modo Demo con el botón **"Simular ruta"**.

---

## Fase 1 — Validación Real con WoW: Forever (Etapa 1: SavedVariables)
**Objetivo:** Confirmar que las APIs `1.60.x` de *WoW: Forever* devuelven datos limpios sin errores de Lua.

- [ ] Entrar a *WoW: Forever* en mundo abierto con el addon activado.
- [ ] Ejecutar `/atm` y verificar en el chat: zona, `mapID`, coordenadas `(X, Y)` y número de misiones.
- [ ] Ejecutar `/atm r` y confirmar que el iPad recibe automáticamente los datos reales.
- [ ] Revisar si `C_QuestLog.GetNextWaypointForMap` devuelve pines con coordenadas en *Forever* o si debemos sumar un fallback (ej. `C_QuestLog.GetQuestsOnMap(mapID)` o POI APIs de 12.0).
- [ ] Probar entrar a una mazmorra/instancia para confirmar que el addon no lanza errores de Lua y el iPad muestra *"En instancia"*.

**Criterio de éxito:** Tu personaje real, su orientación y sus misiones aparecen en el iPad con zoom táctil fluido y cero errores de Lua.

---

## Fase 1.5 — Mapas Visuales de WoW: Forever + Mejoras de UX
**Objetivo:** Reemplazar la grilla de respaldo por los mapas ilustrados reales de *Forever* y pulir la experiencia táctil.

- [ ] Documentar y/o crear un script auxiliar local para convertir y nombrar mapas de zona por `uiMapID` (`webapp/maps/<mapId>.webp`).
- [ ] Validar alineación exacta entre coordenadas `(0..100)` del juego y bordes de imagen en 2–3 zonas (incluyendo una zona propia o modificada de *Forever*).
- [ ] Agregar a la PWA:
  - Filtros de capas (Misiones activas / Listas para entregar / Grupo / Notas propias).
  - Pines táctiles propios (mantener presionado en el mapa del iPad para dejar una marca temporal con distancia a tu personaje).
  - Modo Cine (ocultar toda la interfaz con un toque para ver solo el mapa).
  - Rastro suave (*breadcrumb trail*) de los últimos puntos recorridos.

**Criterio de éxito:** Al moverte entre zonas, el iPad cambia automáticamente al mapa ilustrado correspondiente y las coordenadas calzan con exactitud.

---

## Fase 2 — Movimiento en Tiempo Real (Etapa 2: Pixel Bridge)
**Objetivo:** Que tu flecha azul se mueva y gire en vivo en el iPad (4–5 veces por segundo) sin afectar FPS y sin hacer `/reload`.

- [x] **En Lua (`addon/AzerothCompass/PixelEncoder.lua`):**
  - Crear un frame diminuto en esquina superior izquierda (`TOOLTIP` strata, `SetIgnoreParentScale(true)`).
  - Codificar paquete binario compacto: `Sync Header + Flags + mapId + X + Y + Facing + CRC8`.
  - Actualizar a `5 Hz` (`0.2 s`) solo si cambió posición/ángulo/mapa (o heartbeat cada `1 s`).
  - Comando `/ac pixel on|off|calibrate` (alias `/atm`) para activar, ocultar o calibrar fácilmente.
- [ ] **En Python (`bridge/pixel_reader.py`):**
  - Agregar `mss` a `requirements.txt`.
  - Implementar auto-calibración inicial: buscar el patrón de color `Sync Header` en la esquina superior izquierda (tolerando DPI 100 % / 125 % / 150 % y barra de título en modo ventana).
  - Leer únicamente el rectángulo mínimo detectado a `5 Hz`, verificar `CRC8` y emitir solo cambios por WebSocket.
  - Fusionar coordenadas en vivo (Pixel Bridge) con lista de misiones/objetivos (`SavedVariables`).
- [ ] **En la PWA (`webapp/index.html`):**
  - Interpolación suave (*lerp*) de posición y ángulo de la flecha entre actualizaciones de `200 ms` para que el movimiento en el iPad se vea a `60 FPS`.
  - Indicador de estado en la píldora superior: `En vivo (Pixel)` / `Sincronizado (Reload)` / `En instancia`.

**Criterio de éxito:** Caminas, giras la cámara o vuelas en *WoW: Forever* y tu flecha en el iPad te sigue en tiempo real, con impacto en FPS < 1 % en el PC.

---

## Fase 3 — Empaquetado para la Comunidad (GitHub / CurseForge)
**Objetivo:** Que cualquier jugador de *WoW: Forever* pueda instalarlo y usarlo en 2 minutos sin tocar consola ni instalar Python.

- [x] Empaquetar addon limpio para CurseForge (`dist/AzerothCompass-v1.0.0.zip`, solo Lua + `.toc` + `LICENSE`, sin `.exe` ni arte de Blizzard) y extractor automático local CASC (`bridge/casc_extractor.py`).
- [ ] Crear ícono de bandeja del sistema (*system tray* con `pystray`) en el PC que muestre el código QR en un clic, estado de conexión y botón de pausa.
- [ ] Diseñar una interfaz extensible opcional (`customPins` en el JSON) para que hermandades o addons sociales puedan inyectar sus propios pines/alertas en el futuro sin modificar el núcleo.
- [ ] Publicar el proyecto en CurseForge y GitHub.
