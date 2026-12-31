"""
pixel_reader.py - Lector liviano de solo lectura para Etapa 2 (Pixel Bridge).

Principios de seguridad y rendimiento (AGENTS.md):
- 100 % solo lectura visual: usa mss unicamente sobre un rectangulo diminuto
  en la esquina superior izquierda (nunca captura pantalla completa en bucle).
- Auto-calibracion tolerante a DPI (100%, 125%, 150%), modo ventana con barra
  de titulo y multiples monitores.
- Inmune a Windows HDR / gamma: calcula umbrales RGB adaptativos por canal en
  cada frame a partir de las 3 celdas de calibracion (Magenta, Cian, Amarillo).
- Validacion estricta con Version=1 y CRC-8 (polinomio 0x07): descarta frames
  corruptos (pantallas de carga, Alt-Tab) sin generar saltos falsos.
"""

from dataclasses import dataclass
import math
import time
from typing import Callable, Optional

try:
    import mss
except ImportError:
    mss = None

PROTOCOL_VERSION = 1
STREAM_VERSION = 2
SYNC_CELLS = 3
DATA_CELLS = 27
TOTAL_CELLS = SYNC_CELLS + DATA_CELLS
TWO_PI = math.pi * 2.0

# Rectangulo pequeno de busqueda inicial (esquina superior izquierda de cada monitor)
SEARCH_WIDTH = 360
SEARCH_HEIGHT = 120
MIN_CONTRAST = 35


@dataclass
class PixelPacket:
    version: int
    in_instance: bool
    in_combat: bool
    has_valid_coords: bool
    has_quest_update: bool
    map_id: int
    x: Optional[float]
    y: Optional[float]
    facing: Optional[float]
    crc: int


@dataclass
class StreamChunkPacket:
    version: int
    stream_id: int
    chunk_idx: int
    total_chunks: int
    data: bytes
    crc: int


class StreamAssembler:
    """Reensambla mensajes delta UTF-8 (Version=2) con verificacion CRC-8 global y deduplicacion."""

    def __init__(self, dedup_ttl_sec: float = 20.0):
        self.dedup_ttl_sec = dedup_ttl_sec
        self.active_stream_id: Optional[int] = None
        self.active_total: int = 0
        self.chunks: dict[int, bytes] = {}
        self._completed: dict[tuple[int, int], float] = {}
        self.messages_decoded: int = 0

    def feed(self, pkt: StreamChunkPacket) -> Optional[str]:
        if pkt.total_chunks < 1 or pkt.total_chunks > 255:
            return None
        if pkt.chunk_idx < 0 or pkt.chunk_idx >= pkt.total_chunks:
            return None

        if self.active_stream_id != pkt.stream_id or self.active_total != pkt.total_chunks:
            self.active_stream_id = pkt.stream_id
            self.active_total = pkt.total_chunks
            self.chunks = {}

        self.chunks[pkt.chunk_idx] = pkt.data
        if len(self.chunks) < self.active_total:
            return None

        raw_all = b"".join(self.chunks[i] for i in range(self.active_total))
        if len(raw_all) < 3:
            self.chunks = {}
            return None

        msg_len = (raw_all[0] << 8) | raw_all[1]
        msg_crc = raw_all[2]
        if msg_len == 0 or (3 + msg_len) > len(raw_all):
            self.chunks = {}
            return None

        payload = raw_all[3:3 + msg_len]
        if crc8(payload) != msg_crc:
            # Descartar silenciosamente y esperar la segunda pasada
            self.chunks = {}
            return None

        now = time.time()
        # Limpiar historial expirado
        self._completed = {k: ts for k, ts in self._completed.items() if (now - ts) < self.dedup_ttl_sec}
        key = (pkt.stream_id, msg_crc)
        self.chunks = {}
        if key in self._completed:
            return None

        self._completed[key] = now
        self.messages_decoded += 1
        return payload.decode("utf-8", errors="replace")


def encode_stream_chunks(payload_str: str, stream_id: int = 1) -> list[bytes]:
    """Codificador de referencia para Version=2 (identico a PixelEncoder.lua) usado en pruebas."""
    raw = payload_str.encode("utf-8")
    framed = bytes([(len(raw) >> 8) & 0xFF, len(raw) & 0xFF, crc8(raw)]) + raw
    total_chunks = (len(framed) + 5) // 6
    frames = []
    for idx in range(total_chunks):
        chunk = framed[idx * 6:(idx + 1) * 6].ljust(6, b"\x00")
        body = bytes([((STREAM_VERSION & 0x0F) << 4) | (stream_id & 0x0F), idx, total_chunks]) + chunk
        frames.append(body + bytes([crc8(body)]))
    return frames


@dataclass
class CalibrationBox:
    monitor_index: int
    left: int
    top: int
    pitch: float
    capture_left: int
    capture_top: int
    capture_width: int
    capture_height: int


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def encode_packet(
    map_id: int,
    x: Optional[float],
    y: Optional[float],
    facing: Optional[float],
    in_instance: bool = False,
    in_combat: bool = False,
    has_quest_update: bool = False,
) -> bytes:
    """Codificador de referencia (identico a PixelEncoder.lua) para pruebas locales."""
    has_valid = (not in_instance) and (x is not None) and (y is not None)
    flags = 0
    if in_instance:
        flags |= 1
    if in_combat:
        flags |= 2
    if has_valid:
        flags |= 4
    if has_quest_update:
        flags |= 8

    qx = int(round(max(0.0, min(1.0, x)) * 65535)) if has_valid else 0
    qy = int(round(max(0.0, min(1.0, y)) * 65535)) if has_valid else 0
    if has_valid and facing is not None:
        norm_f = facing % TWO_PI
        if norm_f < 0:
            norm_f += TWO_PI
        qface = int(round((norm_f / TWO_PI) * 65535)) % 65536
    else:
        qface = 0

    b0 = ((PROTOCOL_VERSION & 0x0F) << 4) | (flags & 0x0F)
    body = bytes([
        b0,
        (map_id >> 8) & 0xFF, map_id & 0xFF,
        (qx >> 8) & 0xFF, qx & 0xFF,
        (qy >> 8) & 0xFF, qy & 0xFF,
        (qface >> 8) & 0xFF, qface & 0xFF,
    ])
    return body + bytes([crc8(body)])


def decode_packet(raw: bytes) -> Optional[PixelPacket | StreamChunkPacket]:
    if len(raw) != 10:
        return None
    if crc8(raw[:9]) != raw[9]:
        return None

    version = (raw[0] >> 4) & 0x0F
    if version == STREAM_VERSION:
        stream_id = raw[0] & 0x0F
        chunk_idx = raw[1]
        total_chunks = raw[2]
        if total_chunks < 1 or chunk_idx >= total_chunks:
            return None
        return StreamChunkPacket(
            version=version,
            stream_id=stream_id,
            chunk_idx=chunk_idx,
            total_chunks=total_chunks,
            data=raw[3:9],
            crc=raw[9],
        )

    if version != PROTOCOL_VERSION:
        return None

    flags = raw[0] & 0x0F
    in_instance = bool(flags & 1)
    in_combat = bool(flags & 2)
    has_valid_coords = bool(flags & 4)
    has_quest_update = bool(flags & 8)

    map_id = (raw[1] << 8) | raw[2]
    qx = (raw[3] << 8) | raw[4]
    qy = (raw[5] << 8) | raw[6]
    qface = (raw[7] << 8) | raw[8]

    if in_instance or not has_valid_coords:
        x_val, y_val, face_val = None, None, None
    else:
        x_val = round(qx / 65535.0, 4)
        y_val = round(qy / 65535.0, 4)
        face_val = round((qface / 65535.0) * TWO_PI, 4)

    return PixelPacket(
        version=version,
        in_instance=in_instance,
        in_combat=in_combat,
        has_valid_coords=has_valid_coords,
        has_quest_update=has_quest_update,
        map_id=map_id,
        x=x_val,
        y=y_val,
        facing=face_val,
        crc=raw[9],
    )


def _compute_hdr_thresholds(
    m_rgb: tuple[int, int, int],
    c_rgb: tuple[int, int, int],
    y_rgb: tuple[int, int, int],
) -> Optional[tuple[float, float, float]]:
    """
    Valida la cabecera Magenta(1,0,1) - Cian(0,1,1) - Amarillo(1,1,0)
    y calcula umbrales adaptativos (R_th, G_th, B_th) inmunes a HDR/gamma.
    """
    mr, mg, mb = m_rgb
    cr, cg, cb = c_rgb
    yr, yg, yb = y_rgb

    r_high = (mr + yr) * 0.5
    r_low = float(cr)
    g_high = (cg + yg) * 0.5
    g_low = float(mg)
    b_high = (mb + cb) * 0.5
    b_low = float(yb)

    if (r_high - r_low) < MIN_CONTRAST:
        return None
    if (g_high - g_low) < MIN_CONTRAST:
        return None
    if (b_high - b_low) < MIN_CONTRAST:
        return None

    # Los dos canales altos de cada color deben ser consistentes entre si
    if abs(mr - yr) > 55 or abs(cg - yg) > 55 or abs(mb - cb) > 55:
        return None

    return ((r_high + r_low) * 0.5, (g_high + g_low) * 0.5, (b_high + b_low) * 0.5)


def decode_strip_from_sampler(
    sample_rgb: Callable[[int, int], tuple[int, int, int]],
    x0: float,
    y_row: int,
    pitch: float,
    img_w: int,
    img_h: int,
) -> Optional[PixelPacket]:
    """Muestrea las 30 celdas a lo largo de la fila calibrada y decodifica el paquete."""
    if y_row < 0 or y_row >= img_h:
        return None
    last_x = int(round(x0 + (TOTAL_CELLS - 0.5) * pitch))
    first_x = int(round(x0 + 0.5 * pitch))
    if first_x < 0 or last_x >= img_w:
        return None

    m_rgb = sample_rgb(int(round(x0 + 0.5 * pitch)), y_row)
    c_rgb = sample_rgb(int(round(x0 + 1.5 * pitch)), y_row)
    y_rgb = sample_rgb(int(round(x0 + 2.5 * pitch)), y_row)

    thresholds = _compute_hdr_thresholds(m_rgb, c_rgb, y_rgb)
    if thresholds is None:
        return None

    r_th, g_th, b_th = thresholds

    bits = []
    for cell_idx in range(SYNC_CELLS, TOTAL_CELLS):
        sx = int(round(x0 + (cell_idx + 0.5) * pitch))
        r, g, b = sample_rgb(sx, y_row)
        bits.append(1 if r >= r_th else 0)
        bits.append(1 if g >= g_th else 0)
        bits.append(1 if b >= b_th else 0)

    # Empaquetar los primeros 80 bits en 10 bytes (MSB primero)
    out = bytearray(10)
    for byte_idx in range(10):
        val = 0
        base = byte_idx * 8
        for bit_off in range(8):
            val = (val << 1) | bits[base + bit_off]
        out[byte_idx] = val

    return decode_packet(bytes(out))


def _classify_sync_pixel(r: int, g: int, b: int) -> int:
    """
    Clasificador rapido y tolerante a HDR para buscar transiciones M -> C -> Y.
    Retorna: 1=Magenta, 2=Cian, 3=Amarillo, 0=otro.
    """
    hi = max(r, g, b)
    lo = min(r, g, b)
    if hi - lo < MIN_CONTRAST:
        return 0
    mid = (hi + lo) * 0.5
    rb = 1 if r >= mid else 0
    gb = 1 if g >= mid else 0
    bb = 1 if b >= mid else 0
    if rb == 1 and gb == 0 and bb == 1:
        return 1  # Magenta
    if rb == 0 and gb == 1 and bb == 1:
        return 2  # Cian
    if rb == 1 and gb == 1 and bb == 0:
        return 3  # Amarillo
    return 0


def find_strip_in_bgra(
    bgra: bytes,
    width: int,
    height: int,
) -> Optional[tuple[float, int, float, PixelPacket]]:
    """
    Busca la tira Magenta-Cian-Amarillo en un buffer BGRA pequeno (esquina superior izquierda).
    Retorna (x0_rel, y_rel, pitch, packet) si encuentra un paquete con CRC-8 valido.
    """
    stride = width * 4

    def sample_rgb(x: int, y: int) -> tuple[int, int, int]:
        idx = y * stride + x * 4
        return (bgra[idx + 2], bgra[idx + 1], bgra[idx])

    for y in range(height):
        row_off = y * stride
        x = 0
        # Buscar corridas consecutivas de Magenta(1) -> Cian(2) -> Amarillo(3)
        while x < width - 20:
            idx = row_off + x * 4
            cls = _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx])
            if cls != 1:
                x += 1
                continue

            m_start = x
            while x < width:
                idx = row_off + x * 4
                if _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx]) != 1:
                    break
                x += 1
            m_len = x - m_start
            if m_len < 2 or m_len > 24:
                continue

            # Tolerar 1 px de transicion/suavizado entre celdas
            c_start = x
            if c_start < width:
                idx = row_off + c_start * 4
                if _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx]) != 2:
                    if c_start + 1 < width:
                        idx2 = row_off + (c_start + 1) * 4
                        if _classify_sync_pixel(bgra[idx2 + 2], bgra[idx2 + 1], bgra[idx2]) == 2:
                            c_start += 1
            x = c_start
            while x < width:
                idx = row_off + x * 4
                if _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx]) != 2:
                    break
                x += 1
            c_len = x - c_start
            if c_len < 2 or c_len > 24 or abs(c_len - m_len) > max(2, m_len * 0.45):
                continue

            y_start = x
            if y_start < width:
                idx = row_off + y_start * 4
                if _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx]) != 3:
                    if y_start + 1 < width:
                        idx2 = row_off + (y_start + 1) * 4
                        if _classify_sync_pixel(bgra[idx2 + 2], bgra[idx2 + 1], bgra[idx2]) == 3:
                            y_start += 1
            x = y_start
            while x < width:
                idx = row_off + x * 4
                if _classify_sync_pixel(bgra[idx + 2], bgra[idx + 1], bgra[idx]) != 3:
                    break
                x += 1
            y_len = x - y_start
            if y_len < 2 or y_len > 24 or abs(y_len - c_len) > max(2, c_len * 0.45):
                continue

            # Calcular candidatos de pitch inmunes a suavizado en el borde con celda 3
            m_end = m_start + m_len
            c_end = c_start + c_len
            y_end = y_start + y_len
            p_raw = (y_end - m_start) / 3.0
            p_mc = ((c_start + c_end) - (m_start + m_end)) * 0.5
            p_cy = ((y_start + y_end) - (c_start + c_end)) * 0.5
            p_avg = (p_mc + p_cy) * 0.5
            pitch_candidates = []
            for p_cand in (round(p_avg), p_avg, p_mc, p_raw, round(p_raw)):
                if p_cand >= 2.0 and all(abs(p_cand - prev) > 0.05 for prev in pitch_candidates):
                    pitch_candidates.append(float(p_cand))

            # Buscar el centro vertical real de la tira (usualmente 4..8 px de alto)
            y_bot = y
            mid_m_x = (m_start + m_end) // 2
            while y_bot + 1 < height:
                r, g, b = sample_rgb(mid_m_x, y_bot + 1)
                if _classify_sync_pixel(r, g, b) != 1:
                    break
                y_bot += 1
            y_center = (y + y_bot) // 2

            for pitch in pitch_candidates:
                if m_start + TOTAL_CELLS * pitch > width + 2:
                    continue
                pkt = decode_strip_from_sampler(sample_rgb, float(m_start), y_center, pitch, width, height)
                if pkt is not None:
                    return (float(m_start), y_center, pitch, pkt)

    return None


class PixelBridgeReader:
    """Gestiona auto-calibracion y lectura continua de la micro-franja con mss."""

    def __init__(self, search_w: int = SEARCH_WIDTH, search_h: int = SEARCH_HEIGHT):
        self.search_w = search_w
        self.search_h = search_h
        self._sct = None
        self.calibration: Optional[CalibrationBox] = None
        self.locked: bool = False
        self.consecutive_misses: int = 0
        self.valid_frames: int = 0
        self.crc_or_miss_frames: int = 0
        self.last_valid_ts: float = 0.0
        self.last_search_ts: float = 0.0
        self.last_packet: Optional[PixelPacket] = None

    @property
    def available(self) -> bool:
        return mss is not None

    def _ensure_sct(self):
        if self._sct is None and mss is not None:
            self._sct = mss.mss()
        return self._sct

    def close(self):
        if self._sct is not None:
            try:
                self._sct.close()
            except Exception:
                pass
            self._sct = None

    def calibrate(self) -> Optional[PixelPacket]:
        sct = self._ensure_sct()
        if sct is None:
            return None

        self.last_search_ts = time.time()
        monitors = sct.monitors[1:] if len(sct.monitors) > 1 else sct.monitors

        for idx, mon in enumerate(monitors, start=1):
            w = min(self.search_w, mon["width"])
            h = min(self.search_h, mon["height"])
            region = {"left": mon["left"], "top": mon["top"], "width": w, "height": h}
            try:
                shot = sct.grab(region)
            except Exception:
                continue

            found = find_strip_in_bgra(shot.raw, shot.width, shot.height)
            if found is not None:
                x0_rel, y_rel, pitch, pkt = found
                abs_x0 = mon["left"] + int(round(x0_rel))
                abs_y = mon["top"] + y_rel
                cap_left = max(mon["left"], abs_x0 - 2)
                cap_top = max(mon["top"], abs_y - 2)
                cap_w = min(mon["left"] + mon["width"] - cap_left, int(math.ceil(TOTAL_CELLS * pitch)) + 8)
                cap_h = min(mon["top"] + mon["height"] - cap_top, 5)

                self.calibration = CalibrationBox(
                    monitor_index=idx,
                    left=abs_x0,
                    top=abs_y,
                    pitch=pitch,
                    capture_left=cap_left,
                    capture_top=cap_top,
                    capture_width=cap_w,
                    capture_height=cap_h,
                )
                self.locked = True
                self.consecutive_misses = 0
                self.valid_frames += 1
                self.last_valid_ts = time.time()
                if isinstance(pkt, PixelPacket):
                    self.last_packet = pkt
                return pkt

        return None

    def poll_once(self, search_cooldown_sec: float = 1.5, max_misses: int = 10) -> tuple[Optional[PixelPacket], bool]:
        """
        Ejecuta un ciclo liviano de lectura.
        Retorna (packet_or_none, lock_state_changed).
        """
        if not self.available:
            return None, False

        prev_locked = self.locked

        if self.calibration is None:
            if (time.time() - self.last_search_ts) >= search_cooldown_sec:
                pkt = self.calibrate()
                return pkt, (self.locked != prev_locked)
            return None, False

        sct = self._ensure_sct()
        cal = self.calibration
        region = {
            "left": cal.capture_left,
            "top": cal.capture_top,
            "width": cal.capture_width,
            "height": cal.capture_height,
        }

        try:
            shot = sct.grab(region)
        except Exception:
            self.calibration = None
            self.locked = False
            return None, (self.locked != prev_locked)

        stride = shot.width * 4
        raw = shot.raw

        def sample_rgb(x: int, y: int) -> tuple[int, int, int]:
            idx = y * stride + x * 4
            return (raw[idx + 2], raw[idx + 1], raw[idx])

        x0_rel = float(cal.left - cal.capture_left)
        y_rel = cal.top - cal.capture_top

        pkt = decode_strip_from_sampler(sample_rgb, x0_rel, y_rel, cal.pitch, shot.width, shot.height)
        if pkt is not None:
            self.locked = True
            self.consecutive_misses = 0
            self.valid_frames += 1
            self.last_valid_ts = time.time()
            if isinstance(pkt, PixelPacket):
                self.last_packet = pkt
            return pkt, (self.locked != prev_locked)

        self.consecutive_misses += 1
        self.crc_or_miss_frames += 1
        if self.consecutive_misses >= max_misses:
            self.locked = False
            self.calibration = None
            self.last_search_ts = 0.0  # Permitir recalibrar pronto
            return None, (self.locked != prev_locked)

        return None, False

    def get_status(self) -> dict:
        cal = self.calibration
        return {
            "available": self.available,
            "locked": self.locked,
            "validFrames": self.valid_frames,
            "missedFrames": self.crc_or_miss_frames,
            "consecutiveMisses": self.consecutive_misses,
            "lastValidTs": self.last_valid_ts,
            "calibration": None if not cal else {
                "monitor": cal.monitor_index,
                "left": cal.left,
                "top": cal.top,
                "pitch": round(cal.pitch, 2),
                "captureBox": [cal.capture_left, cal.capture_top, cal.capture_width, cal.capture_height],
            },
        }
