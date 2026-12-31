local ADDON_NAME, NS = ...

-- =========================================================================
-- PixelEncoder.lua - Etapa 2+ (Pixel Bridge dual de solo lectura: Pose + Stream)
-- =========================================================================
-- Protocolo v1 (Pose en vivo, 10 bytes = 80 bits -> 27 celdas de 3 bits):
--   Celdas 1..3  : Sync Header fijo -> Magenta, Cian, Amarillo (inmune a HDR/DPI)
--   Byte 0       : (1 << 4) | Flags (inInstance, inCombat, hasValidCoords, hasQuestUpdate)
--   Bytes 1..2   : uiMapID (uint16 big-endian)
--   Bytes 3..4   : X normalizada 0..65535
--   Bytes 5..6   : Y normalizada 0..65535
--   Bytes 7..8   : Facing en [0, 2*pi) mapeado a 0..65535
--   Byte 9       : CRC-8 (polinomio 0x07) sobre bytes 0..8
--
-- Protocolo v2 (Stream delta en vivo de misiones y bolsas sin /reload, 10 bytes):
--   Byte 0       : (2 << 4) | (streamId & 0x0F)
--   Byte 1       : chunkIdx (0..254)
--   Byte 2       : totalChunks (1..255)
--   Bytes 3..8   : 6 bytes de payload ([lenHi, lenLo, payloadCRC8, utf8...])
--   Byte 9       : CRC-8 (polinomio 0x07) sobre bytes 0..8
--
-- Total: 30 celdas (3 sync + 27 datos). Minimo fisico: 2x1 px sin borde = 60x1 px
-- con luminancia atenuada (0.55 sRGB = ~27 % brillo percibido, 100 % inmune a HDR).

local SYNC_CELLS = 3
local DATA_CELLS = 27
local TOTAL_CELLS = SYNC_CELLS + DATA_CELLS
local PROTOCOL_VERSION = 1
local STREAM_VERSION = 2
local UPDATE_INTERVAL = 0.20 -- 5 Hz en reposo
local STREAM_INTERVAL = 0.12 -- ~8.3 Hz solo durante rafagas cortas de delta
local STREAM_REPEATS = 2     -- 2 pasadas por mensaje para 99.9% recepcion sin ACK
local HEARTBEAT_INTERVAL = 1.00
local TWO_PI = math.pi * 2

local DEFAULT_CELL_SIZE = 2
local BORDER_PX = 0
local SIGNAL_HIGH = 0.55

local pixelFrame = CreateFrame("Frame", "AzerothCompassPixelFrame", UIParent)
pixelFrame:SetFrameStrata("TOOLTIP")
pixelFrame:SetFrameLevel(1000)
pixelFrame:EnableMouse(false)
pixelFrame:SetClampedToScreen(true)
if pixelFrame.SetIgnoreParentScale then
    pixelFrame:SetIgnoreParentScale(true)
end

-- Fondo negro de 1 px alrededor para maximo contraste en cualquier escena
local bgTex = pixelFrame:CreateTexture(nil, "BACKGROUND")
bgTex:SetAllPoints(pixelFrame)
bgTex:SetColorTexture(0, 0, 0, 1)

-- Etiqueta temporal visible solo durante /ac pixel calibrate
local calLabel = pixelFrame:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
calLabel:SetPoint("TOPLEFT", pixelFrame, "BOTTOMLEFT", 0, -4)
calLabel:SetTextColor(1, 0.85, 0.35, 1)
calLabel:Hide()

-- Pre-asignamos las 30 texturas y el buffer de 10 bytes (cero GC en OnUpdate)
local cells = {}
for i = 1, TOTAL_CELLS do
    local tex = pixelFrame:CreateTexture(nil, "OVERLAY")
    tex:SetColorTexture(0, 0, 0, 1)
    if tex.SetSnapToPixelGrid then
        tex:SetSnapToPixelGrid(true)
    end
    if tex.SetTexelSnappingBias then
        tex:SetTexelSnappingBias(0)
    end
    cells[i] = tex
end

local bytesBuf = { 0, 0, 0, 0, 0, 0, 0, 0, 0, 0 }

-- Estado interno
local enabled = true
local cellSize = DEFAULT_CELL_SIZE
local elapsedAccum = 0
local heartbeatAccum = 0
local calibrateRemaining = 0

local lastFlags = -1
local lastMapID = -1
local lastQX = -1
local lastQY = -1
local lastQFace = -1

-- Cola de stream v2 (misiones y bolsas en tiempo real sin /reload)
local streamQueue = {}
local activeStream = nil
local nextStreamId = 0
local streamTickCounter = 0

local function SafeNum(v)
    if type(v) ~= "number" then return nil end
    if issecretvalue and issecretvalue(v) then return nil end
    if v ~= v or math.abs(v) == math.huge then return nil end
    return v
end

local function SafeBool(v)
    if issecretvalue and issecretvalue(v) then return false end
    return v and true or false
end

local function ComputeCRC8(buf, len)
    local crc = 0
    for i = 1, len do
        crc = bit.bxor(crc, buf[i])
        for _ = 1, 8 do
            if bit.band(crc, 0x80) ~= 0 then
                crc = bit.band(bit.bxor(bit.lshift(crc, 1), 0x07), 0xFF)
            else
                crc = bit.band(bit.lshift(crc, 1), 0xFF)
            end
        end
    end
    return crc
end

local function GetPixelScale()
    if GetPhysicalScreenSize then
        local ok, _, physH = pcall(GetPhysicalScreenSize)
        physH = ok and SafeNum(physH) or nil
        if physH and physH > 0 then
            return 768.0 / physH
        end
    end
    local okS, eff = pcall(UIParent.GetEffectiveScale, UIParent)
    eff = okS and SafeNum(eff) or 1
    if eff and eff > 0 then
        return 1.0 / eff
    end
    return 1.0
end

local function GetCellHeight(sz)
    if sz <= 2 then return 1 end
    if sz == 3 then return 2 end
    return sz
end

local function ApplyLayout()
    local scale = GetPixelScale()
    if pixelFrame.SetIgnoreParentScale then
        pixelFrame:SetScale(scale)
    else
        local okS, eff = pcall(UIParent.GetEffectiveScale, UIParent)
        eff = (okS and SafeNum(eff)) or 1
        pixelFrame:SetScale(eff > 0 and (scale / eff) or 1)
    end

    local cellH = GetCellHeight(cellSize)
    local totalW = TOTAL_CELLS * cellSize + BORDER_PX * 2
    local totalH = cellH + BORDER_PX * 2
    pixelFrame:ClearAllPoints()
    pixelFrame:SetPoint("TOPLEFT", UIParent, "TOPLEFT", 0, 0)
    pixelFrame:SetSize(totalW, totalH)

    for i = 1, TOTAL_CELLS do
        local tex = cells[i]
        tex:ClearAllPoints()
        tex:SetSize(cellSize, cellH)
        tex:SetPoint("TOPLEFT", pixelFrame, "TOPLEFT", BORDER_PX + (i - 1) * cellSize, -BORDER_PX)
    end

    -- Cabecera fija de sincronizacion y calibracion HDR (brillo discreto SIGNAL_HIGH):
    -- Celda 1: Magenta | Celda 2: Cian | Celda 3: Amarillo
    cells[1]:SetColorTexture(SIGNAL_HIGH, 0, SIGNAL_HIGH, 1)
    cells[2]:SetColorTexture(0, SIGNAL_HIGH, SIGNAL_HIGH, 1)
    cells[3]:SetColorTexture(SIGNAL_HIGH, SIGNAL_HIGH, 0, 1)
end

local function GetBit(buf, bitIndex)
    -- bitIndex: 0..79 (MSB primero dentro de cada byte)
    if bitIndex >= 80 then
        return 0
    end
    local byteIdx = math.floor(bitIndex / 8) + 1
    local shift = 7 - (bitIndex % 8)
    return bit.band(bit.rshift(buf[byteIdx], shift), 1)
end

local function EncodeAndRender(force)
    local okInst, inInstRaw = pcall(IsInInstance)
    local inInstance = okInst and SafeBool(inInstRaw) or false

    local okCombat, inCombatRaw = pcall(InCombatLockdown)
    local inCombat = okCombat and SafeBool(inCombatRaw) or false

    local mapID = 0
    if C_Map and C_Map.GetBestMapForUnit then
        local okMap, m = pcall(C_Map.GetBestMapForUnit, "player")
        local sm = okMap and SafeNum(m) or nil
        if sm and sm > 0 and sm <= 65535 then
            mapID = math.floor(sm)
        end
    end

    local qx, qy, qface = 0, 0, 0
    local hasValidCoords = false

    -- Regla inquebrantable de WoW Forever 1.60.2+: NO leer coordenadas dentro de instancias
    if not inInstance and mapID > 0 and C_Map and C_Map.GetPlayerMapPosition then
        local okPos, pos = pcall(C_Map.GetPlayerMapPosition, mapID, "player")
        if okPos and pos and pos.GetXY then
            local okXY, x, y = pcall(pos.GetXY, pos)
            local sx, sy = okXY and SafeNum(x) or nil, okXY and SafeNum(y) or nil
            if sx and sy then
                if sx < 0 then sx = 0 elseif sx > 1 then sx = 1 end
                if sy < 0 then sy = 0 elseif sy > 1 then sy = 1 end
                qx = math.floor(sx * 65535 + 0.5)
                qy = math.floor(sy * 65535 + 0.5)
                hasValidCoords = true
            end
        end

        local okFace, faceRaw = pcall(GetPlayerFacing)
        local sf = okFace and SafeNum(faceRaw) or nil
        if sf then
            -- Normalizar a [0, 2*pi) porque Forever puede devolver radianes negativos
            sf = sf % TWO_PI
            if sf < 0 then sf = sf + TWO_PI end
            qface = math.floor((sf / TWO_PI) * 65535 + 0.5) % 65536
        end
    end

    local hasQuestUpdate = (NS and NS.hasQuestUpdate) and true or false
    local flags = 0
    if inInstance then flags = flags + 1 end
    if inCombat then flags = flags + 2 end
    if hasValidCoords then flags = flags + 4 end
    if hasQuestUpdate then flags = flags + 8 end

    if not force and flags == lastFlags and mapID == lastMapID and qx == lastQX and qy == lastQY and qface == lastQFace then
        return false
    end

    lastFlags = flags
    lastMapID = mapID
    lastQX = qx
    lastQY = qy
    lastQFace = qface

    bytesBuf[1] = bit.bor(bit.lshift(PROTOCOL_VERSION, 4), bit.band(flags, 0x0F))
    bytesBuf[2] = bit.band(bit.rshift(mapID, 8), 0xFF)
    bytesBuf[3] = bit.band(mapID, 0xFF)
    bytesBuf[4] = bit.band(bit.rshift(qx, 8), 0xFF)
    bytesBuf[5] = bit.band(qx, 0xFF)
    bytesBuf[6] = bit.band(bit.rshift(qy, 8), 0xFF)
    bytesBuf[7] = bit.band(qy, 0xFF)
    bytesBuf[8] = bit.band(bit.rshift(qface, 8), 0xFF)
    bytesBuf[9] = bit.band(qface, 0xFF)
    bytesBuf[10] = ComputeCRC8(bytesBuf, 9)

    -- Pintar 27 celdas de datos (3 bits por celda -> R, G, B en 0 o SIGNAL_HIGH)
    for c = 0, DATA_CELLS - 1 do
        local baseBit = c * 3
        local r = GetBit(bytesBuf, baseBit) * SIGNAL_HIGH
        local g = GetBit(bytesBuf, baseBit + 1) * SIGNAL_HIGH
        local b = GetBit(bytesBuf, baseBit + 2) * SIGNAL_HIGH
        cells[SYNC_CELLS + 1 + c]:SetColorTexture(r, g, b, 1)
    end

    return true
end

local function RenderBytesBuf()
    for c = 0, DATA_CELLS - 1 do
        local baseBit = c * 3
        local r = GetBit(bytesBuf, baseBit) * SIGNAL_HIGH
        local g = GetBit(bytesBuf, baseBit + 1) * SIGNAL_HIGH
        local b = GetBit(bytesBuf, baseBit + 2) * SIGNAL_HIGH
        cells[SYNC_CELLS + 1 + c]:SetColorTexture(r, g, b, 1)
    end
end

local function QueueStream(payloadStr)
    if type(payloadStr) ~= "string" or #payloadStr == 0 then return false end
    local len = #payloadStr
    if len > 1400 then return false end

    local rawBytes = {}
    for i = 1, len do
        rawBytes[i] = string.byte(payloadStr, i)
    end
    local msgCrc = ComputeCRC8(rawBytes, len)

    local framed = {}
    framed[1] = math.floor(len / 256)
    framed[2] = len % 256
    framed[3] = msgCrc
    for i = 1, len do
        framed[3 + i] = rawBytes[i]
    end

    local totalLen = len + 3
    local totalChunks = math.ceil(totalLen / 6)
    if totalChunks < 1 or totalChunks > 255 then return false end

    nextStreamId = (nextStreamId + 1) % 16
    local msgObj = {
        id = nextStreamId,
        data = framed,
        totalLen = totalLen,
        totalChunks = totalChunks,
        chunkIdx = 0,
        pass = 1,
    }

    -- Evitar acumular cola vieja si hay demasiados cambios rapidos
    if #streamQueue >= 6 then
        table.remove(streamQueue, 1)
    end
    table.insert(streamQueue, msgObj)
    return true
end

local function RenderNextStreamChunk()
    if not activeStream then
        if #streamQueue == 0 then return false end
        activeStream = table.remove(streamQueue, 1)
        streamTickCounter = 0
    end

    local st = activeStream
    local cIdx = st.chunkIdx
    local baseOff = cIdx * 6

    bytesBuf[1] = bit.bor(bit.lshift(STREAM_VERSION, 4), bit.band(st.id, 0x0F))
    bytesBuf[2] = cIdx
    bytesBuf[3] = st.totalChunks
    for j = 1, 6 do
        bytesBuf[3 + j] = st.data[baseOff + j] or 0
    end
    bytesBuf[10] = ComputeCRC8(bytesBuf, 9)
    RenderBytesBuf()

    st.chunkIdx = cIdx + 1
    if st.chunkIdx >= st.totalChunks then
        st.chunkIdx = 0
        st.pass = st.pass + 1
        if st.pass > STREAM_REPEATS then
            activeStream = nil
        end
    end
    return true
end

local function OnUpdate(_self, elapsed)
    if not enabled then return end

    if calibrateRemaining > 0 then
        calibrateRemaining = calibrateRemaining - elapsed
        if calibrateRemaining <= 0 then
            calLabel:Hide()
        end
    end

    elapsedAccum = elapsedAccum + elapsed
    heartbeatAccum = heartbeatAccum + elapsed

    local hasStream = (activeStream ~= nil) or (#streamQueue > 0)
    local step = hasStream and STREAM_INTERVAL or UPDATE_INTERVAL

    if elapsedAccum >= step then
        elapsedAccum = 0
        if hasStream then
            streamTickCounter = streamTickCounter + 1
            -- Intercalar 1 frame de Pose cada 3 ticks para mantener movimiento fluido
            if (streamTickCounter % 3) == 0 then
                EncodeAndRender(true)
            else
                if not RenderNextStreamChunk() then
                    EncodeAndRender(true)
                end
            end
        else
            local force = heartbeatAccum >= HEARTBEAT_INTERVAL
            if force then
                heartbeatAccum = 0
            end
            EncodeAndRender(force)
        end
    end
end

local function SetEnabled(state, silent)
    enabled = state and true or false
    AzerothCompassDB = AzerothCompassDB or {}
    AzerothCompassDB.pixelEnabled = enabled

    if enabled then
        ApplyLayout()
        pixelFrame:Show()
        EncodeAndRender(true)
        pixelFrame:SetScript("OnUpdate", OnUpdate)
        if not silent then
            local cellH = GetCellHeight(cellSize)
            print(string.format("|cffc8a45d[AzerothCompass Pixel]|r Activado (%dx%d px ultra-discretos en esquina superior izquierda).",
                TOTAL_CELLS * cellSize, cellH))
        end
    else
        pixelFrame:SetScript("OnUpdate", nil)
        calLabel:Hide()
        pixelFrame:Hide()
        if not silent then
            print("|cffc8a45d[AzerothCompass Pixel]|r Desactivado (tira oculta).")
        end
    end
end

local function SetCellSize(newSize)
    if newSize ~= 2 and newSize ~= 3 and newSize ~= 4 and newSize ~= 6 then
        print("|cffc8a45d[AzerothCompass Pixel]|r Tamano valido: 2 (60x1 px), 3 (90x2 px), 4 (120x4 px) o 6 (180x6 px). Por defecto: 2.")
        return
    end
    cellSize = newSize
    AzerothCompassDB = AzerothCompassDB or {}
    AzerothCompassDB.pixelSize = cellSize
    ApplyLayout()
    if enabled then
        EncodeAndRender(true)
    end
    local cellH = GetCellHeight(cellSize)
    print(string.format("|cffc8a45d[AzerothCompass Pixel]|r Tamano de celda ajustado a %dx%d px (tira total: %dx%d px).",
        cellSize, cellH, TOTAL_CELLS * cellSize + BORDER_PX * 2, cellH + BORDER_PX * 2))
end

local function TriggerCalibrate()
    if not enabled then
        SetEnabled(true, true)
    end
    ApplyLayout()
    EncodeAndRender(true)
    calibrateRemaining = 6.0
    calLabel:SetText(string.format("▲ AzerothCompass (%dx%d px) | map=%d", cellSize, cellSize, lastMapID))
    calLabel:Show()
    print(string.format(
        "|cffc8a45d[AzerothCompass Pixel]|r Calibracion activa (6 s): esquina superior izquierda | celda=%dx%d px | mapID=%d | X=%.1f Y=%.1f | CRC=0x%02X",
        cellSize, cellSize, lastMapID, (lastQX / 65535) * 100, (lastQY / 65535) * 100, bytesBuf[10]
    ))
end

-- Inicializacion segura cuando cargan SavedVariables o cambia resolucion/escala
local initFrame = CreateFrame("Frame")
initFrame:RegisterEvent("PLAYER_LOGIN")
initFrame:RegisterEvent("UI_SCALE_CHANGED")
initFrame:RegisterEvent("DISPLAY_SIZE_CHANGED")
initFrame:SetScript("OnEvent", function(_, event)
    if event == "PLAYER_LOGIN" then
        AzerothCompassDB = AzerothCompassDB or {}
        if AzerothCompassDB.pixelEnabled == false then
            enabled = false
        else
            enabled = true
        end
        local savedSize = SafeNum(AzerothCompassDB.pixelSize)
        if savedSize == 2 or savedSize == 3 or savedSize == 4 or savedSize == 6 then
            cellSize = savedSize
        end
        SetEnabled(enabled, true)
    else
        if enabled then
            ApplyLayout()
            EncodeAndRender(true)
        end
    end
end)

-- Exponer API interna al espacio de nombres compartido del addon
NS.Pixel = {
    SetEnabled = SetEnabled,
    SetCellSize = SetCellSize,
    Calibrate = TriggerCalibrate,
    QueueStream = QueueStream,
    IsStreaming = function() return (activeStream ~= nil) or (#streamQueue > 0) end,
    ForceUpdate = function()
        if enabled and not activeStream and #streamQueue == 0 then
            EncodeAndRender(true)
        end
    end,
    IsEnabled = function() return enabled end,
}
