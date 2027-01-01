local ADDON_NAME, NS = ...
NS = NS or {}
NS.hasQuestUpdate = false
local lastSavedQuestSig = nil
local lastStreamQuests = nil
local lastStreamBagSig = nil
local lastStreamCorpseSig = nil
local liveDeltaPending = false
local f = CreateFrame("Frame")

local function SafeNum(v)
    if type(v) ~= "number" then return nil end
    if issecretvalue and issecretvalue(v) then return nil end
    if v ~= v or math.abs(v) == math.huge then return nil end
    return v
end

local function SafeStr(v)
    if type(v) ~= "string" then return "" end
    if issecretvalue and issecretvalue(v) then return "" end
    return v
end

local function SafeBool(v)
    if issecretvalue and issecretvalue(v) then return false end
    return v and true or false
end

local function JsonEscape(str)
    str = SafeStr(str)
    str = str:gsub("\\", "\\\\")
             :gsub('"', '\\"')
             :gsub("\n", "\\n")
             :gsub("\r", "\\r")
             :gsub("\t", "\\t")
    return '"' .. str .. '"'
end

local function FormatNum(n)
    if not n then return "null" end
    return string.format("%.4f", n)
end

local function FormatInt(n)
    if not n then return "null" end
    return tostring(math.floor(n))
end

local function GetQuestDifficultyTier(questLevel, questID)
    if not questLevel or questLevel <= 0 then
        return "yellow"
    end
    -- 1) API oficial de WoW: Forever (12.0): color exacto que muestra el registro de misiones del juego
    if questID and questID > 0 and C_PlayerInfo and C_PlayerInfo.GetContentDifficultyQuestForPlayer then
        local hasData = (not HaveQuestData) or (select(2, pcall(HaveQuestData, questID)) == true)
        if hasData then
            local okD, diffEnum = pcall(C_PlayerInfo.GetContentDifficultyQuestForPlayer, questID)
            local d = okD and SafeNum(diffEnum) or nil
            if d ~= nil then
                local e = Enum and Enum.RelativeContentDifficulty
                if (e and d == e.Trivial) or d == 0 then return "gray" end
                if (e and d == e.Easy) or d == 1 then return "green" end
                if (e and d == e.Fair) or d == 2 then return "yellow" end
                if (e and d == e.Difficult) or d == 3 then return "orange" end
                if (e and d == e.Impossible) or d == 4 then return "red" end
            end
        end
    end
    -- 2) Respaldo exacto con rango trivial nativo de Forever/Classic
    local okPL, pLvlRaw = pcall(UnitLevel, "player")
    local pLvl = okPL and SafeNum(pLvlRaw) or nil
    if pLvl and pLvl > 0 then
        local greenRange = nil
        if C_QuestLog and C_QuestLog.GetTrivialRange then
            local okTR, tr = pcall(C_QuestLog.GetTrivialRange)
            if okTR then greenRange = SafeNum(tr) end
        elseif GetQuestGreenRange then
            local okGR, gr = pcall(GetQuestGreenRange)
            if okGR then greenRange = SafeNum(gr) end
        end
        if not greenRange then
            if pLvl <= 9 then greenRange = 5
            elseif pLvl <= 49 then greenRange = math.floor(pLvl / 10) + 5
            elseif pLvl <= 59 then greenRange = 11
            else greenRange = 12 end
        end
        local diff = questLevel - pLvl
        if diff >= 5 then return "red" end
        if diff >= 3 then return "orange" end
        if diff >= -2 then return "yellow" end
        if (-diff) < greenRange then return "green" end
        return "gray"
    end
    -- 3) Ultimo respaldo: GetQuestDifficultyColor
    if GetQuestDifficultyColor then
        local ok, color = pcall(GetQuestDifficultyColor, questLevel)
        if ok and type(color) == "table" then
            local font = SafeStr(color.font):lower()
            if font:find("_impossible", 1, true) then return "red" end
            if font:find("_verydifficult", 1, true) then return "orange" end
            if font:find("_difficult", 1, true) then return "yellow" end
            if font:find("_standard", 1, true) then return "green" end
            if font:find("_trivial", 1, true) then return "gray" end
        end
    end
    return ""
end

local function IndexQuestsOnMap(mapID, cache)
    if not mapID then return {} end
    if cache[mapID] then return cache[mapID] end

    local indexed = {}
    if C_QuestLog and C_QuestLog.GetQuestsOnMap then
        local ok, list = pcall(C_QuestLog.GetQuestsOnMap, mapID)
        if ok and type(list) == "table" then
            for _, entry in ipairs(list) do
                if type(entry) == "table" then
                    local eqid = SafeNum(entry.questID)
                    local ex = SafeNum(entry.x)
                    local ey = SafeNum(entry.y)
                    if eqid and eqid > 0 and ex and ey then
                        indexed[math.floor(eqid)] = { x = ex, y = ey }
                    end
                end
            end
        end
    end
    cache[mapID] = indexed
    return indexed
end

local function GetMapNameCached(mapID, nameCache)
    if not mapID then return "" end
    local key = math.floor(mapID)
    if nameCache[key] ~= nil then return nameCache[key] end

    local name = ""
    if C_Map and C_Map.GetMapInfo then
        local ok, minfo = pcall(C_Map.GetMapInfo, key)
        if ok and type(minfo) == "table" and minfo.name then
            name = SafeStr(minfo.name)
        end
    end
    nameCache[key] = name
    return name
end

local cachedWorldZoneIDs = nil

local function GetWorldZoneIDs()
    if cachedWorldZoneIDs then return cachedWorldZoneIDs end
    local ids = {}
    local seen = {}
    local function addZone(id)
        local sid = SafeNum(id)
        if sid and sid > 0 then
            sid = math.floor(sid)
            if not seen[sid] then
                seen[sid] = true
                table.insert(ids, sid)
            end
        end
    end

    -- Recorrer zonas y ciudades de Kalimdor (1414), Reinos del Este (1415) y Azeroth (947)
    if C_Map and C_Map.GetMapChildrenInfo then
        for _, rootID in ipairs({ 1414, 1415, 947 }) do
            local okCh, children = pcall(C_Map.GetMapChildrenInfo, rootID, nil, true)
            if okCh and type(children) == "table" then
                for _, ch in ipairs(children) do
                    if type(ch) == "table" then
                        local mtype = SafeNum(ch.mapType)
                        -- mapType 3=Zone, 4=Dungeon/City, 5=Micro (evitar World/Continent)
                        if not mtype or mtype >= 3 then
                            addZone(ch.mapID)
                        end
                    end
                end
            end
        end
    end

    -- Respaldo de zonas clasicas y capitales
    for z = 1411, 1458 do
        if z ~= 1414 and z ~= 1415 then
            addZone(z)
        end
    end

    cachedWorldZoneIDs = ids
    return ids
end

local function IsInteriorPin(x, y)
    return x and y and x >= 0.04 and x <= 0.96 and y >= 0.04 and y <= 0.96
end

local function FindQuestPinAcrossZones(qid, preferredZoneName, currentMapID, mapPinsCache, mapNamesCache)
    local zoneIds = GetWorldZoneIDs()
    local prefLower = (preferredZoneName or ""):lower()
    local bestEdgeMap, bestEdgePin = nil, nil

    -- 1) Probar primero si alguna zona coincide por nombre con la categoria de la mision
    if prefLower ~= "" then
        for _, zid in ipairs(zoneIds) do
            local zname = GetMapNameCached(zid, mapNamesCache):lower()
            if zname == prefLower then
                local pins = IndexQuestsOnMap(zid, mapPinsCache)
                local p = pins[qid]
                if p then
                    return zid, p.x, p.y
                end
            end
        end
    end

    -- 2) Buscar en todas las zonas del mundo (prefiriendo pines interiores sobre bordes de zona vecina)
    for _, zid in ipairs(zoneIds) do
        local pins = IndexQuestsOnMap(zid, mapPinsCache)
        local p = pins[qid]
        if p then
            if IsInteriorPin(p.x, p.y) then
                return zid, p.x, p.y
            elseif not bestEdgePin or (currentMapID and zid == currentMapID) then
                bestEdgeMap, bestEdgePin = zid, p
            end
        end
    end

    if bestEdgeMap and bestEdgePin then
        return bestEdgeMap, bestEdgePin.x, bestEdgePin.y
    end
    return nil, nil, nil
end

local function FindQuestPinFromQuestie(qid, isComplete)
    local loader = _G and _G.QuestieLoader
    if not loader then return nil, nil, nil end

    -- Leer _modules sin crear tablas vacias si Questie aun no termino de cargar
    local mods = type(loader._modules) == "table" and loader._modules or nil
    local qMap = mods and mods["QuestieMap"] or nil

    -- 1) Pines ya dibujados por Questie en el mapa del mundo (O(1) por questID)
    if type(qMap) == "table" and type(qMap.questIdFrames) == "table" then
        local frames = qMap.questIdFrames[qid]
        if type(frames) == "table" then
            local bestMap, bestX, bestY = nil, nil, nil
            for _, frameName in pairs(frames) do
                local fr = (type(frameName) == "string") and _G[frameName] or nil
                if type(fr) == "table" and not fr.miniMapIcon then
                    local um = SafeNum(fr.UiMapID)
                    local fx = SafeNum(fr.x)
                    local fy = SafeNum(fr.y)
                    if um and um > 0 and fx and fy then
                        local nx = (fx > 1) and (fx / 100.0) or fx
                        local ny = (fy > 1) and (fy / 100.0) or fy
                        if nx >= 0 and nx <= 1 and ny >= 0 and ny <= 1 then
                            local fType = (type(fr.data) == "table") and SafeStr(fr.data.Type) or ""
                            if isComplete and fType == "complete" then
                                return math.floor(um), nx, ny
                            end
                            if not bestMap then
                                bestMap, bestX, bestY = math.floor(um), nx, ny
                            end
                        end
                    end
                end
            end
            if bestMap then
                return bestMap, bestX, bestY
            end
        end
    end

    -- 2) Respaldo directo contra QuestieDB + ZoneDB (cubre cadenas nuevas / zonas remotas
    --    aunque Questie aun no haya dibujado el frame en el mapa)
    local qDB = mods and mods["QuestieDB"] or nil
    local zDB = mods and mods["ZoneDB"] or nil
    if type(qDB) ~= "table" or not qDB.GetQuest or type(zDB) ~= "table" or not zDB.GetUiMapIdByAreaId then
        return nil, nil, nil
    end

    local okQ, qObj = pcall(qDB.GetQuest, qid)
    if not okQ or type(qObj) ~= "table" then return nil, nil, nil end

    local function pickFromSpawns(spawns)
        if type(spawns) ~= "table" then return nil, nil, nil end
        for areaId, coordsList in pairs(spawns) do
            if type(areaId) == "number" and type(coordsList) == "table" then
                local okMap, um = pcall(zDB.GetUiMapIdByAreaId, zDB, areaId)
                local sm = okMap and SafeNum(um) or nil
                if sm and sm > 0 then
                    for _, pt in ipairs(coordsList) do
                        if type(pt) == "table" then
                            local fx = SafeNum(pt[1])
                            local fy = SafeNum(pt[2])
                            if fx and fy then
                                local nx = (fx > 1) and (fx / 100.0) or fx
                                local ny = (fy > 1) and (fy / 100.0) or fy
                                if nx >= 0 and nx <= 1 and ny >= 0 and ny <= 1 and (nx > 0 or ny > 0) then
                                    return math.floor(sm), nx, ny
                                end
                            end
                        end
                    end
                end
            end
        end
        return nil, nil, nil
    end

    local function pickFromNpcList(idList)
        if type(idList) ~= "table" or not qDB.GetNPC then return nil, nil, nil end
        for _, npcId in ipairs(idList) do
            local okN, npc = pcall(qDB.GetNPC, qDB, npcId)
            if okN and type(npc) == "table" and npc.spawns then
                local m, x, y = pickFromSpawns(npc.spawns)
                if m then return m, x, y end
            end
        end
        return nil, nil, nil
    end

    local function pickFromObjList(idList)
        if type(idList) ~= "table" or not qDB.GetObject then return nil, nil, nil end
        for _, objId in ipairs(idList) do
            local okO, obj = pcall(qDB.GetObject, qDB, objId)
            if okO and type(obj) == "table" and obj.spawns then
                local m, x, y = pickFromSpawns(obj.spawns)
                if m then return m, x, y end
            end
        end
        return nil, nil, nil
    end

    local function pickFromItem(itemId, depth)
        if not itemId or not qDB.GetItem or (depth or 0) > 1 then return nil, nil, nil end
        local okI, item = pcall(qDB.GetItem, qDB, itemId)
        if not okI or type(item) ~= "table" then return nil, nil, nil end
        if type(item.Sources) == "table" then
            for _, src in ipairs(item.Sources) do
                if type(src) == "table" and src.Id then
                    if src.Type == "monster" then
                        local m, x, y = pickFromNpcList({ src.Id })
                        if m then return m, x, y end
                    elseif src.Type == "object" then
                        local m, x, y = pickFromObjList({ src.Id })
                        if m then return m, x, y end
                    end
                end
            end
        end
        if type(item.npcDrops) == "table" then
            local m, x, y = pickFromNpcList(item.npcDrops)
            if m then return m, x, y end
        end
        if type(item.objectDrops) == "table" then
            local m, x, y = pickFromObjList(item.objectDrops)
            if m then return m, x, y end
        end
        if (depth or 0) == 0 and type(item.itemDrops) == "table" then
            for _, subId in ipairs(item.itemDrops) do
                if subId ~= itemId then
                    local m, x, y = pickFromItem(subId, 1)
                    if m then return m, x, y end
                end
            end
        end
        return nil, nil, nil
    end

    if isComplete and type(qObj.Finisher) == "table" then
        local m, x, y = pickFromNpcList(qObj.Finisher.NPC)
        if m then return m, x, y end
        m, x, y = pickFromObjList(qObj.Finisher.GameObject)
        if m then return m, x, y end
    end

    if not isComplete then
        if type(qObj.triggerEnd) == "table" and type(qObj.triggerEnd[2]) == "table" then
            local m, x, y = pickFromSpawns(qObj.triggerEnd[2])
            if m then return m, x, y end
        end
        if type(qObj.ObjectiveData) == "table" then
            for _, od in ipairs(qObj.ObjectiveData) do
                if type(od) == "table" then
                    if od.Type == "monster" and od.Id then
                        local m, x, y = pickFromNpcList({ od.Id })
                        if m then return m, x, y end
                    elseif od.Type == "killcredit" then
                        if type(od.IdList) == "table" then
                            local m, x, y = pickFromNpcList(od.IdList)
                            if m then return m, x, y end
                        end
                        if od.RootId then
                            local m, x, y = pickFromNpcList({ od.RootId })
                            if m then return m, x, y end
                        end
                    elseif od.Type == "object" and od.Id then
                        local m, x, y = pickFromObjList({ od.Id })
                        if m then return m, x, y end
                    elseif od.Type == "item" and od.Id then
                        local m, x, y = pickFromItem(od.Id, 0)
                        if m then return m, x, y end
                    elseif od.Type == "event" and type(od.Coordinates) == "table" then
                        local m, x, y = pickFromSpawns(od.Coordinates)
                        if m then return m, x, y end
                    elseif od.Type == "spell" and od.ItemSourceId then
                        local m, x, y = pickFromItem(od.ItemSourceId, 0)
                        if m then return m, x, y end
                    end
                end
            end
        end
        if type(qObj.SpecialObjectives) == "table" then
            for _, so in pairs(qObj.SpecialObjectives) do
                if type(so) == "table" then
                    if type(so.spawnList) == "table" then
                        for _, spEntry in pairs(so.spawnList) do
                            if type(spEntry) == "table" and type(spEntry.Spawns) == "table" then
                                local m, x, y = pickFromSpawns(spEntry.Spawns)
                                if m then return m, x, y end
                            end
                        end
                    end
                    if so.Type == "item" and so.Id then
                        local m, x, y = pickFromItem(so.Id, 0)
                        if m then return m, x, y end
                    end
                end
            end
        end
    end

    return nil, nil, nil
end

-- Envolvente convexa 2D (Monotone Chain) para dibujar zonas irregulares reales de spawns
local function ComputeConvexHull(pts)
    local n = #pts
    if n < 3 then return pts end
    local sorted = {}
    for i = 1, n do sorted[i] = pts[i] end
    table.sort(sorted, function(a, b)
        if a.x == b.x then return a.y < b.y end
        return a.x < b.x
    end)

    local function cross(o, a, b)
        return (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x)
    end

    local lower = {}
    for i = 1, n do
        local p = sorted[i]
        while #lower >= 2 and cross(lower[#lower - 1], lower[#lower], p) <= 0 do
            table.remove(lower)
        end
        table.insert(lower, p)
    end

    local upper = {}
    for i = n, 1, -1 do
        local p = sorted[i]
        while #upper >= 2 and cross(upper[#upper - 1], upper[#upper], p) <= 0 do
            table.remove(upper)
        end
        table.insert(upper, p)
    end

    table.remove(lower)
    table.remove(upper)
    for i = 1, #upper do table.insert(lower, upper[i]) end
    return lower
end

-- Recolecta TODAS las zonas reales de spawn + tipo exacto de accion desde Questie (cubre las 6,152 misiones de Forever)
-- Retorna: areas (hasta 10 poligonos/focos con su accion 'k'), exactKind ('kill'|'slay_loot'|'loot'|'interact'|nil)
local function CollectQuestIntelFromQuestie(qid, targetMapId)
    if not qid then return nil, nil end
    local loader = _G and _G.QuestieLoader
    if type(loader) ~= "table" or type(loader._modules) ~= "table" then return nil, nil end

    local pts = {}
    local seen = {}
    local qHasKill, qHasSlayLoot, qHasLoot, qHasInteract = false, false, false, false

    local function addPt(fx, fy, pKind)
        local sx, sy = SafeNum(fx), SafeNum(fy)
        if not sx or not sy then return end
        local nx = (sx > 1) and (sx / 100.0) or sx
        local ny = (sy > 1) and (sy / 100.0) or sy
        if nx <= 0 or nx >= 1 or ny <= 0 or ny >= 1 then return end
        local key = math.floor(nx * 200) * 1000 + math.floor(ny * 200)
        if not seen[key] and #pts < 140 then
            seen[key] = true
            table.insert(pts, { x = nx, y = ny, k = pKind or "" })
        end
    end

    -- 1) Leer TODOS los tipos de objetivos desde QuestieDB (monster, killcredit, object, item.Sources/npcDrops/objectDrops/itemDrops/vendors, event/triggerEnd, spell, SpecialObjectives)
    local qDB = loader._modules["QuestieDB"]
    local zDB = loader._modules["ZoneDB"]
    if type(qDB) == "table" and type(zDB) == "table" and qDB.GetQuest and zDB.GetUiMapIdByAreaId then
        local okQ, qObj = pcall(qDB.GetQuest, qid)
        if okQ and type(qObj) == "table" then
            local function collectSpawns(spawns, pKind)
                if not targetMapId or type(spawns) ~= "table" then return end
                for areaId, coordsList in pairs(spawns) do
                    if type(areaId) == "number" and type(coordsList) == "table" then
                        local okM, um = pcall(zDB.GetUiMapIdByAreaId, zDB, areaId)
                        local sm = okM and SafeNum(um) or nil
                        if sm and math.floor(sm) == targetMapId then
                            for _, pt in ipairs(coordsList) do
                                if type(pt) == "table" then addPt(pt[1], pt[2], pKind) end
                            end
                        end
                    end
                end
            end
            local function collectFromNpcs(idList, pKind)
                if type(idList) ~= "table" or not qDB.GetNPC then return end
                for _, nid in ipairs(idList) do
                    local okN, npc = pcall(qDB.GetNPC, qDB, nid)
                    if okN and type(npc) == "table" and npc.spawns then collectSpawns(npc.spawns, pKind) end
                end
            end
            local function collectFromObjs(idList, pKind)
                if type(idList) ~= "table" or not qDB.GetObject then return end
                for _, oid in ipairs(idList) do
                    local okO, obj = pcall(qDB.GetObject, qDB, oid)
                    if okO and type(obj) == "table" and obj.spawns then collectSpawns(obj.spawns, pKind) end
                end
            end
            local function collectFromItem(itemId, depth)
                if not itemId or not qDB.GetItem or (depth or 0) > 1 then return end
                local okI, item = pcall(qDB.GetItem, qDB, itemId)
                if not okI or type(item) ~= "table" then return end
                local foundMob, foundObj, foundVend = false, false, false
                if type(item.Sources) == "table" then
                    for _, src in ipairs(item.Sources) do
                        if type(src) == "table" and src.Id then
                            if src.Vendor then
                                foundVend = true
                                collectFromNpcs({ src.Id }, "interact")
                            elseif src.Type == "monster" then
                                foundMob = true
                                collectFromNpcs({ src.Id }, "slay_loot")
                            elseif src.Type == "object" then
                                foundObj = true
                                collectFromObjs({ src.Id }, "loot")
                            end
                        end
                    end
                end
                if not foundMob and type(item.npcDrops) == "table" and #item.npcDrops > 0 then
                    foundMob = true
                    collectFromNpcs(item.npcDrops, "slay_loot")
                end
                if not foundObj and type(item.objectDrops) == "table" and #item.objectDrops > 0 then
                    foundObj = true
                    collectFromObjs(item.objectDrops, "loot")
                end
                if (depth or 0) == 0 and type(item.itemDrops) == "table" then
                    for _, subId in ipairs(item.itemDrops) do
                        if subId ~= itemId then collectFromItem(subId, 1) end
                    end
                end
                if foundMob then qHasSlayLoot = true
                elseif foundObj then qHasLoot = true
                elseif foundVend then qHasInteract = true end
            end

            if type(qObj.triggerEnd) == "table" and type(qObj.triggerEnd[2]) == "table" then
                qHasInteract = true
                collectSpawns(qObj.triggerEnd[2], "interact")
            end
            if type(qObj.ObjectiveData) == "table" then
                for _, od in ipairs(qObj.ObjectiveData) do
                    if type(od) == "table" then
                        if od.Type == "monster" and od.Id then
                            qHasKill = true
                            collectFromNpcs({ od.Id }, "kill")
                        elseif od.Type == "killcredit" then
                            qHasKill = true
                            if type(od.IdList) == "table" then collectFromNpcs(od.IdList, "kill") end
                            if od.RootId then collectFromNpcs({ od.RootId }, "kill") end
                        elseif od.Type == "object" and od.Id then
                            qHasInteract = true
                            collectFromObjs({ od.Id }, "interact")
                        elseif od.Type == "item" and od.Id then
                            collectFromItem(od.Id, 0)
                        elseif od.Type == "event" and type(od.Coordinates) == "table" then
                            qHasInteract = true
                            collectSpawns(od.Coordinates, "interact")
                        elseif od.Type == "spell" then
                            qHasInteract = true
                            if od.ItemSourceId then collectFromItem(od.ItemSourceId, 0) end
                        elseif od.Type == "reputation" then
                            qHasInteract = true
                        end
                    end
                end
            end
            if type(qObj.SpecialObjectives) == "table" then
                for _, so in pairs(qObj.SpecialObjectives) do
                    if type(so) == "table" then
                        if type(so.spawnList) == "table" then
                            for _, spEntry in pairs(so.spawnList) do
                                if type(spEntry) == "table" and type(spEntry.Spawns) == "table" then
                                    collectSpawns(spEntry.Spawns, "interact")
                                end
                            end
                        end
                        if so.Type == "item" and so.Id then
                            collectFromItem(so.Id, 0)
                        end
                    end
                end
            end
        end
    end

    -- 2) Complementar con pines dibujados en QuestieMap.questIdFrames
    local qMap = loader._modules["QuestieMap"]
    if targetMapId and type(qMap) == "table" and type(qMap.questIdFrames) == "table" then
        local frames = qMap.questIdFrames[qid]
        if type(frames) == "table" then
            for _, frameName in pairs(frames) do
                local f = (type(frameName) == "string") and _G[frameName] or frameName
                if type(f) == "table" and type(f.data) == "table" then
                    local d = f.data
                    if d.Type ~= "complete" and d.Type ~= "available" then
                        local uiMap = SafeNum(d.UiMapID) or SafeNum(f.AreaID)
                        if uiMap and math.floor(uiMap) == targetMapId then
                            local fk = ""
                            if d.Type == "monster" then fk = "kill"
                            elseif d.Type == "object" or d.Type == "event" then fk = "interact"
                            elseif d.Type == "item" then fk = qHasSlayLoot and "slay_loot" or "loot" end
                            addPt(f.x or d.x, f.y or d.y, fk)
                        end
                    end
                end
            end
        end
    end

    local exactKind = nil
    if qHasSlayLoot or (qHasKill and qHasLoot) then exactKind = "slay_loot"
    elseif qHasKill then exactKind = "kill"
    elseif qHasLoot then exactKind = "loot"
    elseif qHasInteract then exactKind = "interact" end

    if #pts == 0 then return nil, exactKind end

    -- Agrupar puntos cercanos (<= 0.085) en hasta 10 zonas independientes con su accion predominante
    local clusters = {}
    for _, p in ipairs(pts) do
        local placed = false
        for _, cl in ipairs(clusters) do
            for _, existing in ipairs(cl.pts) do
                local dx = existing.x - p.x
                local dy = existing.y - p.y
                if (dx * dx + dy * dy) <= (0.085 * 0.085) then
                    table.insert(cl.pts, p)
                    cl.sx = cl.sx + p.x
                    cl.sy = cl.sy + p.y
                    cl.cx = cl.sx / #cl.pts
                    cl.cy = cl.sy / #cl.pts
                    if p.k ~= "" then cl.kinds[p.k] = (cl.kinds[p.k] or 0) + 1 end
                    placed = true
                    break
                end
            end
            if placed then break end
        end
        if not placed and #clusters < 10 then
            local ks = {}
            if p.k ~= "" then ks[p.k] = 1 end
            table.insert(clusters, { cx = p.x, cy = p.y, sx = p.x, sy = p.y, pts = { p }, kinds = ks })
        end
    end

    local function pickClusterKind(kinds)
        if kinds.slay_loot then return "slay_loot" end
        if kinds.kill and kinds.loot then return "slay_loot" end
        if kinds.kill then return "kill" end
        if kinds.loot then return "loot" end
        if kinds.interact then return "interact" end
        return exactKind or ""
    end

    local out = {}
    for _, cl in ipairs(clusters) do
        local ck = pickClusterKind(cl.kinds)
        if #cl.pts >= 3 then
            local hull = ComputeConvexHull(cl.pts)
            if #hull >= 3 then
                local poly = {}
                for _, v in ipairs(hull) do
                    local dx = v.x - cl.cx
                    local dy = v.y - cl.cy
                    local len = math.sqrt(dx * dx + dy * dy)
                    local pad = 0.011
                    local px = v.x + (len > 0.0001 and (dx / len) * pad or 0)
                    local py = v.y + (len > 0.0001 and (dy / len) * pad or 0)
                    px = math.max(0.005, math.min(0.995, px))
                    py = math.max(0.005, math.min(0.995, py))
                    table.insert(poly, { x = px, y = py })
                end
                table.insert(out, { poly = poly, k = ck })
            else
                table.insert(out, { x = cl.cx, y = cl.cy, r = 0.018, k = ck })
            end
        else
            local maxD = 0.016
            for _, p in ipairs(cl.pts) do
                local d = math.sqrt((p.x - cl.cx) * (p.x - cl.cx) + (p.y - cl.cy) * (p.y - cl.cy))
                if d + 0.011 > maxD then maxD = d + 0.011 end
            end
            if maxD > 0.032 then maxD = 0.032 end
            table.insert(out, { x = cl.cx, y = cl.cy, r = maxD, k = ck })
        end
    end
    return out, exactKind
end

local function GetQuestLiveXP(qid)
    if not qid then return 0 end
    if GetQuestLogRewardXP then
        local ok, xpRaw = pcall(GetQuestLogRewardXP, qid)
        local xp = ok and SafeNum(xpRaw) or nil
        if xp and xp > 0 then return math.floor(xp) end
    end
    -- Respaldo opcional con QuestieXP (100 % solo lectura)
    local loader = _G and _G.QuestieLoader
    if type(loader) == "table" and type(loader._modules) == "table" then
        local qXP = loader._modules["QuestieXP"]
        if type(qXP) == "table" and qXP.GetQuestLogRewardXP then
            local okQ, xpRaw = pcall(qXP.GetQuestLogRewardXP, qXP, qid, true)
            local xp = okQ and SafeNum(xpRaw) or nil
            if xp and xp > 0 then return math.floor(xp) end
        end
    end
    return 0
end

local function GetQuestTagKey(qid)
    if not qid or not C_QuestLog or not C_QuestLog.GetQuestTagInfo then return "" end
    local ok, tagInfo = pcall(C_QuestLog.GetQuestTagInfo, qid)
    if not ok or type(tagInfo) ~= "table" then return "" end
    local tid = SafeNum(tagInfo.tagID)
    if tid == 81 or tid == 85 then return "dungeon" end
    if tid == 62 then return "raid" end
    if tid == 1 then return "group" end
    if tid == 41 then return "pvp" end
    return ""
end

local function CollectQuests(currentMapID, inInstance)
    local quests = {}
    if not C_QuestLog or not C_QuestLog.GetNumQuestLogEntries then
        return quests
    end

    if not inInstance and QuestPOIUpdateIcons then
        pcall(QuestPOIUpdateIcons)
    end

    local okCount, numEntriesRaw = pcall(C_QuestLog.GetNumQuestLogEntries)
    local numEntries = okCount and SafeNum(numEntriesRaw) or nil
    if not numEntries or numEntries <= 0 then
        return quests
    end

    local mapPinsCache = {}
    local mapNamesCache = {}
    local onCurrentMap = (not inInstance and currentMapID) and IndexQuestsOnMap(currentMapID, mapPinsCache) or {}
    local currentHeader = ""

    for i = 1, math.floor(numEntries) do
        local okInfo, info = pcall(C_QuestLog.GetInfo, i)
        if okInfo and type(info) == "table" then
            local isHeader = SafeBool(info.isHeader)
            local isHidden = SafeBool(info.isHidden)
            if isHeader then
                currentHeader = SafeStr(info.title)
            elseif not isHidden then
                local qid = SafeNum(info.questID)
                if qid and qid > 0 then
                    qid = math.floor(qid)
                    local isComplete = false
                    if C_QuestLog.IsComplete then
                        local okComp, comp = pcall(C_QuestLog.IsComplete, qid)
                        if okComp then isComplete = SafeBool(comp) end
                    end

                    local objectives = {}
                    if C_QuestLog.GetQuestObjectives then
                        local okObj, rawObjs = pcall(C_QuestLog.GetQuestObjectives, qid)
                        if okObj and type(rawObjs) == "table" then
                            for _, obj in ipairs(rawObjs) do
                                if type(obj) == "table" then
                                    local objText = SafeStr(obj.text)
                                    if objText ~= "" then
                                        table.insert(objectives, {
                                            text = objText,
                                            type = SafeStr(obj.type),
                                            finished = SafeBool(obj.finished)
                                        })
                                    end
                                end
                            end
                        end
                    end

                    local qx, qy = nil, nil
                    local targetMapId, targetX, targetY = nil, nil, nil

                    -- En instancias no consultamos coordenadas/waypoints por restricciones de Forever 1.60.2+
                    if not inInstance then
                        -- 1) Determinar SIEMPRE primero la zona real de la mision (GetQuestUiMapID)
                        --    Evita que misiones de zonas vecinas (ej. Los Baldios en el borde de Durotar)
                        --    queden mal etiquetadas como pertenecientes al mapa actual.
                        if GetQuestUiMapID then
                            local okQMap, qm = pcall(GetQuestUiMapID, qid)
                            local sm = okQMap and SafeNum(qm) or nil
                            if sm and sm > 0 then
                                targetMapId = math.floor(sm)
                            end
                        end

                        -- 2) Waypoint global (permite completar targetMapId / targetX / targetY)
                        if C_QuestLog.GetNextWaypoint then
                            local okGlobal, gMap, gx, gy = pcall(C_QuestLog.GetNextWaypoint, qid)
                            if okGlobal then
                                local sm = SafeNum(gMap)
                                local sx, sy = SafeNum(gx), SafeNum(gy)
                                if sm and sm > 0 then
                                    sm = math.floor(sm)
                                    targetMapId = targetMapId or sm
                                    if sx and sy and targetMapId == sm then
                                        targetX, targetY = sx, sy
                                    end
                                end
                            end
                        end

                        -- 3) Pines nativos en la zona real de la mision (targetMapId)
                        if targetMapId and not (targetX and targetY) then
                            local targetPins = IndexQuestsOnMap(targetMapId, mapPinsCache)
                            local tpin = targetPins[qid]
                            if tpin then
                                targetX, targetY = tpin.x, tpin.y
                            end
                        end

                        -- 3.5) Respaldo multi-zona: si la mision (ej. entrega de WoW Forever en otra zona
                        --      como Tesoros rocosos en Sierra Espolon) no tiene pin en targetMapId,
                        --      buscamos su pin nativo en las demas zonas del continente/mundo.
                        if not (targetX and targetY) then
                            local foundMap, foundX, foundY = FindQuestPinAcrossZones(
                                qid, currentHeader, currentMapID, mapPinsCache, mapNamesCache
                            )
                            if foundMap and foundX and foundY then
                                targetMapId = foundMap
                                targetX, targetY = foundX, foundY
                            end
                        end

                        -- 3.6) Respaldo opcional con QuestPOIGetIconInfo y QuestieMap (100 % solo lectura)
                        --      Cubre misiones sin pin nativo de Blizzard (ej. Perdida en la batalla /
                        --      misiones de pistas de WoW: Forever si Questie las dibuja en el mapa).
                        if not (targetX and targetY) and QuestPOIGetIconInfo and currentMapID then
                            local okPoi, _, pxPoi, pyPoi = pcall(QuestPOIGetIconInfo, qid)
                            local sx, sy = okPoi and SafeNum(pxPoi) or nil, okPoi and SafeNum(pyPoi) or nil
                            if sx and sy and (sx > 0 or sy > 0) and sx <= 1 and sy <= 1 then
                                targetMapId = math.floor(currentMapID)
                                targetX, targetY = sx, sy
                            end
                        end

                        if not (targetX and targetY) then
                            local qMapId, qxQ, qyQ = FindQuestPinFromQuestie(qid, isComplete)
                            if qMapId and qxQ and qyQ then
                                targetMapId = qMapId
                                targetX, targetY = qxQ, qyQ
                            end
                        end

                        -- 4) Coordenadas en el mapa actual SOLO si la mision pertenece a este mapa
                        --    (o si el juego no reporto targetMapId)
                        local curInt = currentMapID and math.floor(currentMapID) or nil
                        if curInt and (not targetMapId or targetMapId == curInt) then
                            if targetMapId == curInt and targetX and targetY then
                                qx, qy = targetX, targetY
                            else
                                local pin = onCurrentMap[qid]
                                if pin then
                                    qx, qy = pin.x, pin.y
                                    targetMapId = targetMapId or curInt
                                    targetX, targetY = targetX or pin.x, targetY or pin.y
                                elseif C_QuestLog.GetNextWaypointForMap then
                                    local okWp, wx, wy = pcall(C_QuestLog.GetNextWaypointForMap, qid, curInt)
                                    if okWp then
                                        local sx, sy = SafeNum(wx), SafeNum(wy)
                                        if sx and sy then
                                            qx, qy = sx, sy
                                            targetMapId = targetMapId or curInt
                                            targetX, targetY = targetX or sx, targetY or sy
                                        end
                                    end
                                end
                            end
                        end
                    end

                    local level = math.floor(SafeNum(info.level) or 0)
                    local targetZone = targetMapId and GetMapNameCached(targetMapId, mapNamesCache) or ""
                    local qXp = GetQuestLiveXP(qid)
                    local qTag = GetQuestTagKey(qid)
                    local qAreas = nil
                    local qKind = nil
                    if not inInstance and not isComplete then
                        local okA, resA, resKind = pcall(CollectQuestIntelFromQuestie, qid, targetMapId)
                        if okA then
                            if type(resA) == "table" and #resA > 0 then qAreas = resA end
                            if type(resKind) == "string" and resKind ~= "" then qKind = resKind end
                        end
                    end

                    table.insert(quests, {
                        id = qid,
                        title = SafeStr(info.title),
                        level = level,
                        xp = qXp,
                        tag = qTag,
                        kind = qKind or "",
                        difficulty = GetQuestDifficultyTier(level, qid),
                        category = currentHeader,
                        complete = isComplete,
                        x = qx,
                        y = qy,
                        targetMapId = targetMapId,
                        targetZone = targetZone,
                        targetX = targetX,
                        targetY = targetY,
                        areas = qAreas,
                        objectives = objectives
                    })
                end
            end
        end
    end

    return quests
end

local function CollectParty(currentMapID, inInstance)
    local members = {}
    if inInstance or not currentMapID or not C_Map or not C_Map.GetPlayerMapPosition then
        return members
    end

    local okGroup, inGroup = pcall(IsInGroup)
    if not okGroup or not SafeBool(inGroup) then
        return members
    end

    local okRaid, isRaid = pcall(IsInRaid)
    local okCount, countRaw = pcall(GetNumGroupMembers)
    local count = (okCount and SafeNum(countRaw)) or 0
    local prefix = (okRaid and SafeBool(isRaid)) and "raid" or "party"

    for i = 1, math.floor(count) do
        local unit = prefix .. i
        local okExists, exists = pcall(UnitExists, unit)
        local okIsPlayer, isPlayer = pcall(UnitIsUnit, unit, "player")
        if okExists and SafeBool(exists) and not (okIsPlayer and SafeBool(isPlayer)) then
            local okPos, pos = pcall(C_Map.GetPlayerMapPosition, currentMapID, unit)
            if okPos and pos and pos.GetXY then
                local okXY, x, y = pcall(pos.GetXY, pos)
                local ux, uy = SafeNum(x), SafeNum(y)
                if okXY and ux and uy and (ux > 0 or uy > 0) then
                    local okClass, _, classFile = pcall(UnitClass, unit)
                    local okName, uName = pcall(UnitName, unit)
                    table.insert(members, {
                        name = okName and SafeStr(uName) or "",
                        class = okClass and SafeStr(classFile) or "",
                        x = ux,
                        y = uy
                    })
                end
            end
        end
    end
    return members
end

local function CollectCorpse(currentMapID, inInstance)
    if inInstance or not C_DeathInfo or not C_DeathInfo.GetCorpseMapPosition then
        return nil
    end

    local function readOn(mid)
        if not mid then return nil end
        local okPos, pos = pcall(C_DeathInfo.GetCorpseMapPosition, mid)
        if okPos and pos and pos.GetXY then
            local okXY, x, y = pcall(pos.GetXY, pos)
            local cx, cy = okXY and SafeNum(x) or nil, okXY and SafeNum(y) or nil
            if cx and cy and (cx > 0 or cy > 0) and cx <= 1 and cy <= 1 then
                return { mapId = math.floor(mid), x = cx, y = cy }
            end
        end
        return nil
    end

    -- 1) Probar primero el mapa actual (rapido)
    local cur = readOn(currentMapID)
    if cur then return cur end

    -- 2) Si el jugador esta muerto/fantasma en una zona vecina (ej. resucito en otro cementerio),
    --    buscar su cadaver en las demas zonas del mundo.
    local okDead, isDead = pcall(UnitIsDeadOrGhost, "player")
    if okDead and SafeBool(isDead) then
        local edgeFallback = nil
        for _, zid in ipairs(GetWorldZoneIDs()) do
            if not currentMapID or zid ~= math.floor(currentMapID) then
                local found = readOn(zid)
                if found then
                    if IsInteriorPin(found.x, found.y) then
                        return found
                    elseif not edgeFallback then
                        edgeFallback = found
                    end
                end
            end
        end
        return edgeFallback
    end

    return nil
end

local function CollectBags()
    local totalSlots = 0
    local freeSlots = 0
    local junkCount = 0
    local junkCopper = 0
    local items = {}

    if C_Container and C_Container.GetContainerNumSlots then
        for bag = 0, 4 do
            local okSlots, numSlotsRaw = pcall(C_Container.GetContainerNumSlots, bag)
            local numSlots = okSlots and SafeNum(numSlotsRaw) or nil
            if numSlots and numSlots > 0 then
                numSlots = math.floor(numSlots)
                totalSlots = totalSlots + numSlots
                for slot = 1, numSlots do
                    local okInfo, info = pcall(C_Container.GetContainerItemInfo, bag, slot)
                    if okInfo and type(info) == "table" and SafeNum(info.itemID) then
                        local itemID = math.floor(SafeNum(info.itemID))
                        local count = math.floor(SafeNum(info.stackCount) or 1)
                        local quality = SafeNum(info.quality)
                        local itemName = SafeStr(info.itemName)
                        local sellPrice = 0

                        if C_Item and C_Item.GetItemInfo then
                            local okI, n, _, q, _, _, _, _, _, _, _, sp = pcall(C_Item.GetItemInfo, itemID)
                            if okI then
                                if itemName == "" then itemName = SafeStr(n) end
                                if not quality then quality = SafeNum(q) end
                                sellPrice = math.floor(SafeNum(sp) or 0)
                            end
                        elseif GetItemInfo then
                            local okI, n, _, q, _, _, _, _, _, _, _, sp = pcall(GetItemInfo, itemID)
                            if okI then
                                if itemName == "" then itemName = SafeStr(n) end
                                if not quality then quality = SafeNum(q) end
                                sellPrice = math.floor(SafeNum(sp) or 0)
                            end
                        end

                        quality = quality and math.floor(quality) or 1
                        local hasNoValue = SafeBool(info.hasNoValue)
                        if quality == 0 and not hasNoValue and sellPrice > 0 then
                            junkCount = junkCount + count
                            junkCopper = junkCopper + (sellPrice * count)
                        end

                        table.insert(items, {
                            bag = bag,
                            slot = slot,
                            id = itemID,
                            name = itemName ~= "" and itemName or ("Objeto #" .. itemID),
                            count = count,
                            quality = quality,
                            sellPrice = sellPrice
                        })
                    else
                        freeSlots = freeSlots + 1
                    end
                end
            end
        end
    end

    local okMoney, moneyRaw = pcall(GetMoney)
    local money = (okMoney and SafeNum(moneyRaw)) or 0

    return {
        free = freeSlots,
        total = totalSlots,
        junkCount = junkCount,
        junkCopper = junkCopper,
        money = math.floor(money),
        items = items
    }
end

local function FormatCopper(copper)
    copper = math.floor(copper or 0)
    local g = math.floor(copper / 10000)
    local s = math.floor((copper % 10000) / 100)
    local c = copper % 100
    local parts = {}
    if g > 0 then table.insert(parts, g .. "o") end
    if s > 0 or g > 0 then table.insert(parts, s .. "p") end
    table.insert(parts, c .. "c")
    return table.concat(parts, " ")
end

local function AutoSellJunkItems()
    AzerothCompassDB = AzerothCompassDB or {}
    if AzerothCompassDB.autoSellJunk == false then return end
    if IsShiftKeyDown and IsShiftKeyDown() then return end
    if not C_Container or not C_Container.GetContainerNumSlots or not C_Container.UseContainerItem then return end

    local soldStacks = 0
    local soldItems = 0
    local totalCopper = 0

    for bag = 0, 4 do
        local okSlots, numSlotsRaw = pcall(C_Container.GetContainerNumSlots, bag)
        local numSlots = okSlots and SafeNum(numSlotsRaw) or nil
        if numSlots and numSlots > 0 then
            for slot = 1, math.floor(numSlots) do
                local okInfo, info = pcall(C_Container.GetContainerItemInfo, bag, slot)
                if okInfo and type(info) == "table" then
                    local itemID = SafeNum(info.itemID)
                    local quality = SafeNum(info.quality)
                    local hasNoValue = SafeBool(info.hasNoValue)
                    local isLocked = SafeBool(info.isLocked)
                    if itemID and quality == 0 and not hasNoValue and not isLocked then
                        local sellPrice = 0
                        if C_Item and C_Item.GetItemInfo then
                            local okI, _, _, _, _, _, _, _, _, _, _, sp = pcall(C_Item.GetItemInfo, math.floor(itemID))
                            if okI then sellPrice = math.floor(SafeNum(sp) or 0) end
                        elseif GetItemInfo then
                            local okI, _, _, _, _, _, _, _, _, _, _, sp = pcall(GetItemInfo, math.floor(itemID))
                            if okI then sellPrice = math.floor(SafeNum(sp) or 0) end
                        end

                        if sellPrice > 0 then
                            local count = math.floor(SafeNum(info.stackCount) or 1)
                            local okSell = pcall(C_Container.UseContainerItem, bag, slot)
                            if okSell then
                                soldStacks = soldStacks + 1
                                soldItems = soldItems + count
                                totalCopper = totalCopper + (sellPrice * count)
                            end
                        end
                    end
                end
            end
        end
    end

    if soldStacks > 0 then
        print(string.format(
            "|cffc8a45d[AzerothCompass]|r Vendidos %d objeto(s) gris(es) por |cfff3d796%s|r. (Mantén Shift al abrir mercader para omitir)",
            soldItems, FormatCopper(totalCopper)
        ))
    end
end

local function BuildPayload(event)
    local okInst, inInstRaw, instTypeRaw = pcall(IsInInstance)
    local inInstance = okInst and SafeBool(inInstRaw) or false
    local instanceType = okInst and SafeStr(instTypeRaw) or "none"
    if instanceType == "" then instanceType = "none" end

    local mapID = nil
    local okRZ, rz = pcall(GetRealZoneText)
    local okZ, z = pcall(GetZoneText)
    local okSZ, sz = pcall(GetSubZoneText)
    local zoneName = SafeStr((okRZ and rz) or (okZ and z) or "Desconocido")
    if zoneName == "" then zoneName = "Desconocido" end
    local subZone = okSZ and SafeStr(sz) or ""
    local px, py, facing = nil, nil, nil

    if C_Map and C_Map.GetBestMapForUnit then
        local okMap, m = pcall(C_Map.GetBestMapForUnit, "player")
        if okMap then mapID = SafeNum(m) end
    end

    -- Al cerrar sesion o en pantallas de carga, C_Map puede devolver nil: no pisar el ultimo estado valido
    if not mapID and not inInstance and AzerothCompassDB and type(AzerothCompassDB.payload) == "string" and AzerothCompassDB.payload ~= "" then
        if event == "PLAYER_LOGOUT" or event == "PLAYER_ENTERING_WORLD" then
            return nil, zoneName, nil, nil, 0
        end
    end

    if mapID and C_Map.GetMapInfo then
        local okInfo, minfo = pcall(C_Map.GetMapInfo, mapID)
        if okInfo and type(minfo) == "table" and minfo.name then
            local mname = SafeStr(minfo.name)
            if mname ~= "" then zoneName = mname end
        end
    end

    -- En instancias bloqueamos lectura de coordenadas por restricciones de Forever 1.60.2+
    if not inInstance and mapID and C_Map.GetPlayerMapPosition then
        local okPos, pos = pcall(C_Map.GetPlayerMapPosition, mapID, "player")
        if okPos and pos and pos.GetXY then
            local okXY, x, y = pcall(pos.GetXY, pos)
            if okXY then
                px, py = SafeNum(x), SafeNum(y)
            end
        end
        local okFace, face = pcall(GetPlayerFacing)
        if okFace then facing = SafeNum(face) end
    end

    local quests = CollectQuests(mapID, inInstance)
    local party = CollectParty(mapID, inInstance)
    local bags = CollectBags()
    local corpse = CollectCorpse(mapID, inInstance)

    local qParts = {}
    local sigParts = {}
    for _, q in ipairs(quests) do
        local objParts = {}
        local doneCount = 0
        for _, o in ipairs(q.objectives) do
            if o.finished then doneCount = doneCount + 1 end
            table.insert(objParts, string.format(
                '{"text":%s,"type":%s,"finished":%s}',
                JsonEscape(o.text),
                JsonEscape(o.type or ""),
                o.finished and "true" or "false"
            ))
        end
        local areaParts = {}
        if type(q.areas) == "table" then
            for _, a in ipairs(q.areas) do
                if type(a) == "table" and type(a.poly) == "table" and #a.poly >= 3 then
                    local vParts = {}
                    for _, v in ipairs(a.poly) do
                        table.insert(vParts, string.format('[%s,%s]', FormatNum(v.x), FormatNum(v.y)))
                    end
                    table.insert(areaParts, string.format('{"poly":[%s],"k":%s}', table.concat(vParts, ","), JsonEscape(a.k or "")))
                elseif type(a) == "table" and a.x and a.y and a.r then
                    table.insert(areaParts, string.format('{"c":[%s,%s,%s],"k":%s}', FormatNum(a.x), FormatNum(a.y), FormatNum(a.r), JsonEscape(a.k or "")))
                end
            end
        end
        table.insert(sigParts, string.format("%d:%d:%d:%s", q.id, q.complete and 1 or 0, doneCount, #q.objectives))
        table.insert(qParts, string.format(
            '{"id":%d,"title":%s,"level":%d,"xp":%d,"tag":%s,"kind":%s,"difficulty":%s,"category":%s,"complete":%s,"x":%s,"y":%s,"targetMapId":%s,"targetZone":%s,"targetX":%s,"targetY":%s,"areas":[%s],"objectives":[%s]}',
            q.id,
            JsonEscape(q.title),
            q.level,
            q.xp or 0,
            JsonEscape(q.tag or ""),
            JsonEscape(q.kind or ""),
            JsonEscape(q.difficulty or ""),
            JsonEscape(q.category or ""),
            q.complete and "true" or "false",
            FormatNum(q.x),
            FormatNum(q.y),
            FormatInt(q.targetMapId),
            JsonEscape(q.targetZone or ""),
            FormatNum(q.targetX),
            FormatNum(q.targetY),
            table.concat(areaParts, ","),
            table.concat(objParts, ",")
        ))
    end
    local currentQuestSig = table.concat(sigParts, ";")

    local pParts = {}
    for _, m in ipairs(party) do
        table.insert(pParts, string.format(
            '{"name":%s,"class":%s,"x":%s,"y":%s}',
            JsonEscape(m.name),
            JsonEscape(m.class),
            FormatNum(m.x),
            FormatNum(m.y)
        ))
    end

    local bItemParts = {}
    for _, it in ipairs(bags.items) do
        table.insert(bItemParts, string.format(
            '{"bag":%d,"slot":%d,"id":%d,"name":%s,"count":%d,"quality":%d,"sellPrice":%d}',
            it.bag, it.slot, it.id, JsonEscape(it.name), it.count, it.quality, it.sellPrice
        ))
    end
    local bagsJson = string.format(
        '{"free":%d,"total":%d,"junkCount":%d,"junkCopper":%d,"money":%d,"items":[%s]}',
        bags.free, bags.total, bags.junkCount, bags.junkCopper, bags.money, table.concat(bItemParts, ",")
    )

    local okPName, pNameRaw = pcall(UnitName, "player")
    local okPClass, _, playerClassRaw = pcall(UnitClass, "player")
    local okPFac, playerFacRaw = pcall(UnitFactionGroup, "player")
    local okPLevel, pLevelRaw = pcall(UnitLevel, "player")
    local playerName = (okPName and SafeStr(pNameRaw)) or "Jugador"
    if playerName == "" then playerName = "Jugador" end
    local playerClass = (okPClass and SafeStr(playerClassRaw)) or ""
    local playerFaction = (okPFac and SafeStr(playerFacRaw)) or ""
    local playerLevel = (okPLevel and SafeNum(pLevelRaw)) or 0

    local corpseJson = corpse and string.format(
        '{"mapId":%d,"x":%s,"y":%s}',
        corpse.mapId, FormatNum(corpse.x), FormatNum(corpse.y)
    ) or "null"

    local json = string.format(
        '{"player":%s,"class":%s,"faction":%s,"level":%d,"mapId":%s,"zone":%s,"subZone":%s,"inInstance":%s,"instanceType":%s,"x":%s,"y":%s,"facing":%s,"timestamp":%d,"corpse":%s,"bags":%s,"quests":[%s],"party":[%s]}',
        JsonEscape(playerName),
        JsonEscape(playerClass),
        JsonEscape(playerFaction),
        math.floor(playerLevel),
        FormatInt(mapID),
        JsonEscape(zoneName),
        JsonEscape(subZone),
        inInstance and "true" or "false",
        JsonEscape(instanceType),
        FormatNum(px),
        FormatNum(py),
        FormatNum(facing),
        time(),
        corpseJson,
        bagsJson,
        table.concat(qParts, ","),
        table.concat(pParts, ",")
    )

    AzerothCompassDB = AzerothCompassDB or {}
    AzerothCompassDB.version = "1.0.0"
    AzerothCompassDB.payload = json
    if event == "MANUAL_SYNC" or event == "PLAYER_LOGOUT" or lastSavedQuestSig == nil then
        lastSavedQuestSig = currentQuestSig
        NS.hasQuestUpdate = false
    elseif event == "QUEST_LOG_UPDATE" then
        NS.hasQuestUpdate = (currentQuestSig ~= lastSavedQuestSig)
    end
    return mapID, zoneName, px, py, #quests, quests, bags
end

local DIFF_SHORT = { gray = "g", green = "v", yellow = "y", orange = "o", red = "r" }

local function CleanField(s)
    s = SafeStr(s)
    s = s:gsub("[\t\r\n\031]", " ")
    return s
end

local function EncodeCoord1000(v)
    if type(v) ~= "number" then return "" end
    local n = math.floor(v * 1000 + 0.5)
    if n < 0 then n = 0 elseif n > 1000 then n = 1000 end
    return tostring(n)
end

local function BuildQuestStreamMeta(q)
    local objParts = {}
    for _, o in ipairs(q.objectives or {}) do
        table.insert(objParts, (o.finished and "1" or "0") .. CleanField(o.text))
    end
    local objJoined = table.concat(objParts, "\031")
    local tm = q.targetMapId and tostring(math.floor(q.targetMapId)) or ""
    local tx = EncodeCoord1000(q.targetX)
    local ty = EncodeCoord1000(q.targetY)
    local comp = q.complete and "1" or "0"
    local diff = DIFF_SHORT[q.difficulty or ""] or "y"
    local sig = table.concat({ comp, tm, tx, ty, objJoined }, "|")
    return {
        id = q.id,
        level = q.level or 0,
        diff = diff,
        comp = comp,
        tm = tm,
        tx = tx,
        ty = ty,
        title = CleanField(q.title),
        cat = CleanField(q.category),
        tz = CleanField(q.targetZone),
        objJoined = objJoined,
        sig = sig,
    }
end

local function FlushStreamLines(lines)
    if not NS.Pixel or not NS.Pixel.QueueStream or not NS.Pixel.IsEnabled() then return end
    if #lines == 0 then return end
    local batch = {}
    local batchLen = 0
    for _, line in ipairs(lines) do
        local addLen = #line + (batchLen > 0 and 1 or 0)
        if batchLen > 0 and (batchLen + addLen) > 900 then
            NS.Pixel.QueueStream(table.concat(batch, "\n"))
            batch = { line }
            batchLen = #line
        else
            table.insert(batch, line)
            batchLen = batchLen + addLen
        end
    end
    if #batch > 0 then
        NS.Pixel.QueueStream(table.concat(batch, "\n"))
    end
end

local questieRetryScheduled = false

local function SyncLiveDelta(forceFullQuests, allowFollowup)
    liveDeltaPending = false
    if not NS.Pixel or not NS.Pixel.QueueStream or not NS.Pixel.IsEnabled() then return end

    local okInst, inInstRaw = pcall(IsInInstance)
    local inInstance = okInst and SafeBool(inInstRaw) or false
    local mapID = nil
    if C_Map and C_Map.GetBestMapForUnit then
        local okMap, m = pcall(C_Map.GetBestMapForUnit, "player")
        if okMap then mapID = SafeNum(m) end
    end

    local quests = CollectQuests(mapID, inInstance)
    local bags = CollectBags()
    local corpse = CollectCorpse(mapID, inInstance)

    local curMap = {}
    local anyMissingCoords = false
    for _, q in ipairs(quests) do
        local meta = BuildQuestStreamMeta(q)
        curMap[q.id] = meta
        if meta.tx == "" or meta.ty == "" then
            anyMissingCoords = true
        end
    end

    local bagSig = string.format("%d\t%d\t%d\t%d\t%d",
        bags.free or 0, bags.total or 0, bags.money or 0, bags.junkCount or 0, bags.junkCopper or 0)
    local corpseSig = corpse and string.format("%d\t%s\t%s",
        corpse.mapId, EncodeCoord1000(corpse.x), EncodeCoord1000(corpse.y)) or ""

    -- Primera inicializacion en sesion: establecemos linea base sin saturar al entrar
    if lastStreamQuests == nil and not forceFullQuests then
        lastStreamQuests = curMap
        lastStreamBagSig = bagSig
        lastStreamCorpseSig = corpseSig
        return
    end
    lastStreamQuests = lastStreamQuests or {}

    local lines = {}
    -- 1) Misiones nuevas o modificadas
    for qid, meta in pairs(curMap) do
        local prev = lastStreamQuests[qid]
        if forceFullQuests or not prev then
            table.insert(lines, table.concat({
                "Q", tostring(meta.id), tostring(meta.level), meta.diff, meta.comp,
                meta.tm, meta.tx, meta.ty, meta.title, meta.cat, meta.tz, meta.objJoined
            }, "\t"))
        elseif prev.sig ~= meta.sig then
            table.insert(lines, table.concat({
                "U", tostring(meta.id), meta.comp, meta.tm, meta.tx, meta.ty, meta.objJoined
            }, "\t"))
        end
    end

    -- 2) Misiones entregadas o abandonadas
    for qid, _ in pairs(lastStreamQuests) do
        if not curMap[qid] then
            table.insert(lines, "D\t" .. tostring(qid))
        end
    end

    -- 3) Resumen en vivo de bolsas y oro
    if forceFullQuests or bagSig ~= lastStreamBagSig then
        table.insert(lines, "B\t" .. bagSig)
    end

    -- 4) Posicion del cadaver en vivo (aparece al morir y desaparece al revivir)
    if forceFullQuests or corpseSig ~= lastStreamCorpseSig then
        if corpseSig ~= "" then
            table.insert(lines, "C\t" .. corpseSig)
        else
            table.insert(lines, "C")
        end
    end

    lastStreamQuests = curMap
    lastStreamBagSig = bagSig
    lastStreamCorpseSig = corpseSig

    if #lines > 0 then
        FlushStreamLines(lines)
        NS.hasQuestUpdate = false
    end

    -- Si alguna mision nueva aun no tenia coordenadas (ej. Questie aun dibujando su pin),
    -- reintentamos una vez 2.5 s despues para transmitir el pin automaticamente sin /reload.
    if allowFollowup and anyMissingCoords and not questieRetryScheduled and C_Timer and C_Timer.After then
        questieRetryScheduled = true
        C_Timer.After(2.5, function()
            questieRetryScheduled = false
            pcall(BuildPayload, "QUESTIE_FOLLOWUP")
            pcall(SyncLiveDelta, false, false)
        end)
    end
end

local function ScheduleLiveDelta()
    if liveDeltaPending then return end
    liveDeltaPending = true
    if C_Timer and C_Timer.After then
        C_Timer.After(0.75, function()
            pcall(SyncLiveDelta, false, true)
        end)
    else
        pcall(SyncLiveDelta, false, false)
    end
end

local function PrintDebugInfo()
    local okInst, inInstRaw, instTypeRaw = pcall(IsInInstance)
    local inInstance = okInst and SafeBool(inInstRaw) or false
    local instType = okInst and SafeStr(instTypeRaw) or "none"
    local mapID = nil
    if C_Map and C_Map.GetBestMapForUnit then
        local okMap, m = pcall(C_Map.GetBestMapForUnit, "player")
        if okMap then mapID = SafeNum(m) end
    end

    local onMapCount, wpMapCount, wpGlobalCount, uiMapCount, poiCount = 0, 0, 0, 0, 0
    if not inInstance and mapID then
        if C_QuestLog and C_QuestLog.GetQuestsOnMap then
            local ok, list = pcall(C_QuestLog.GetQuestsOnMap, mapID)
            if ok and type(list) == "table" then onMapCount = #list end
        end
        if C_AreaPoiInfo and C_AreaPoiInfo.GetAreaPOIForMap then
            local ok, pois = pcall(C_AreaPoiInfo.GetAreaPOIForMap, mapID)
            if ok and type(pois) == "table" then poiCount = #pois end
        end
    end

    if not inInstance and C_QuestLog and C_QuestLog.GetNumQuestLogEntries then
        local okN, nRaw = pcall(C_QuestLog.GetNumQuestLogEntries)
        local n = okN and SafeNum(nRaw) or 0
        for i = 1, math.floor(n or 0) do
            local okI, info = pcall(C_QuestLog.GetInfo, i)
            if okI and type(info) == "table" and not SafeBool(info.isHeader) and not SafeBool(info.isHidden) then
                local qid = SafeNum(info.questID)
                if qid and qid > 0 then
                    if mapID and C_QuestLog.GetNextWaypointForMap then
                        local ok, x, y = pcall(C_QuestLog.GetNextWaypointForMap, qid, mapID)
                        if ok and SafeNum(x) and SafeNum(y) then wpMapCount = wpMapCount + 1 end
                    end
                    if C_QuestLog.GetNextWaypoint then
                        local ok, gm, gx, gy = pcall(C_QuestLog.GetNextWaypoint, qid)
                        if ok and SafeNum(gm) and SafeNum(gx) and SafeNum(gy) then wpGlobalCount = wpGlobalCount + 1 end
                    end
                    if GetQuestUiMapID then
                        local ok, qm = pcall(GetQuestUiMapID, qid)
                        local sm = ok and SafeNum(qm) or nil
                        if sm and sm > 0 then uiMapCount = uiMapCount + 1 end
                    end
                end
            end
        end
    end

    print(string.format(
        "|cffc8a45d[AzerothCompass Debug]|r mapID=%s | inInstance=%s (%s) | GetQuestsOnMap=%d | WpForMap=%d | WpGlobal=%d | QuestUiMapID=%d | AreaPOIs=%d",
        tostring(mapID and math.floor(mapID) or "nil"),
        tostring(inInstance),
        instType,
        onMapCount,
        wpMapCount,
        wpGlobalCount,
        uiMapCount,
        poiCount
    ))
end

local function PrintMapArtInfo()
    local mapID = nil
    if C_Map and C_Map.GetBestMapForUnit then
        local okMap, m = pcall(C_Map.GetBestMapForUnit, "player")
        if okMap then mapID = SafeNum(m) end
    end
    if not mapID then
        print("|cffc8a45d[AzerothCompass MapArt]|r No se pudo leer mapID actual.")
        return
    end
    mapID = math.floor(mapID)
    local artID = nil
    if C_Map.GetMapArtID then
        local okA, a = pcall(C_Map.GetMapArtID, mapID)
        if okA then artID = SafeNum(a) end
    end
    local layerDesc = "sin capas"
    if C_Map.GetMapArtLayers then
        local okL, layers = pcall(C_Map.GetMapArtLayers, mapID)
        if okL and type(layers) == "table" and layers[1] then
            local l = layers[1]
            layerDesc = string.format("%sx%s (tile %sx%s)",
                tostring(SafeNum(l.layerWidth) or "?"),
                tostring(SafeNum(l.layerHeight) or "?"),
                tostring(SafeNum(l.tileWidth) or "?"),
                tostring(SafeNum(l.tileHeight) or "?"))
        end
    end
    local texDesc = "sin texturas"
    if C_Map.GetMapArtLayerTextures then
        local okT, texs = pcall(C_Map.GetMapArtLayerTextures, mapID, 1)
        if okT and type(texs) == "table" then
            local ids = {}
            for i = 1, #texs do
                table.insert(ids, tostring(SafeNum(texs[i]) or "?"))
            end
            texDesc = string.format("%d tiles: %s", #texs, table.concat(ids, ", "))
        end
    end
    print(string.format("|cffc8a45d[AzerothCompass MapArt]|r mapID=%d | artID=%s | capa=%s | %s",
        mapID, tostring(artID and math.floor(artID) or "?"), layerDesc, texDesc))
end

local function DumpMapCatalog()
    if not C_Map or not C_Map.GetMapArtLayers or not C_Map.GetMapArtLayerTextures then
        print("|cffc8a45d[AzerothCompass]|r APIs de MapArt no disponibles.")
        return
    end

    local mapIDs = {}
    local seen = {}
    local function addID(id)
        local sid = SafeNum(id)
        if sid and sid > 0 then
            sid = math.floor(sid)
            if not seen[sid] then
                seen[sid] = true
                table.insert(mapIDs, sid)
            end
        end
    end

    -- 1) Recorrer arbol de mapas desde Azeroth (947) y Continentes (1414 Kalimdor, 1415 Reinos del Este)
    if C_Map.GetMapChildrenInfo then
        for _, rootID in ipairs({ 947, 1414, 1415 }) do
            addID(rootID)
            local okCh, children = pcall(C_Map.GetMapChildrenInfo, rootID, nil, true)
            if okCh and type(children) == "table" then
                for _, ch in ipairs(children) do
                    if type(ch) == "table" then
                        addID(ch.mapID)
                    end
                end
            end
        end
    end

    -- 2) Asegurar mapa actual y rango clasico 1411..1460
    if C_Map.GetBestMapForUnit then
        local okCur, cur = pcall(C_Map.GetBestMapForUnit, "player")
        if okCur then addID(cur) end
    end
    for id = 1411, 1460 do
        addID(id)
    end

    table.sort(mapIDs)

    local entries = {}
    for _, mid in ipairs(mapIDs) do
        local okL, layers = pcall(C_Map.GetMapArtLayers, mid)
        local okT, texs = pcall(C_Map.GetMapArtLayerTextures, mid, 1)
        if okL and type(layers) == "table" and layers[1] and okT and type(texs) == "table" and #texs > 0 then
            local l = layers[1]
            local lw = SafeNum(l.layerWidth)
            local lh = SafeNum(l.layerHeight)
            local tw = SafeNum(l.tileWidth)
            local th = SafeNum(l.tileHeight)
            if lw and lh and tw and th and lw > 0 and lh > 0 and tw > 0 and th > 0 then
                local name = ""
                if C_Map.GetMapInfo then
                    local okI, minfo = pcall(C_Map.GetMapInfo, mid)
                    if okI and type(minfo) == "table" then name = SafeStr(minfo.name) end
                end
                local artID = 0
                if C_Map.GetMapArtID then
                    local okA, a = pcall(C_Map.GetMapArtID, mid)
                    if okA then artID = math.floor(SafeNum(a) or 0) end
                end
                local texParts = {}
                local valid = true
                for _, tid in ipairs(texs) do
                    local st = SafeNum(tid)
                    if st and st > 0 then
                        table.insert(texParts, tostring(math.floor(st)))
                    else
                        valid = false
                        break
                    end
                end
                if valid then
                    table.insert(entries, string.format(
                        '{"mapId":%d,"name":%s,"artId":%d,"w":%d,"h":%d,"tw":%d,"th":%d,"textures":[%s]}',
                        mid,
                        JsonEscape(name),
                        artID,
                        math.floor(lw),
                        math.floor(lh),
                        math.floor(tw),
                        math.floor(th),
                        table.concat(texParts, ",")
                    ))
                end
            end
        end
    end

    AzerothCompassDB = AzerothCompassDB or {}
    AzerothCompassDB.mapCatalog = "[" .. table.concat(entries, ",") .. "]"
    print(string.format(
        "|cffc8a45d[AzerothCompass]|r Catalogo guardado: %d mapas de WoW Forever con sus FileDataIDs exactos. Usa |cfff3d796/ac r|r para guardarlo en disco.",
        #entries
    ))
end

local ADDON_ICON_PATH = "Interface\\AddOns\\AzerothCompass\\icon.png"
local connectModal = nil
local minimapBtn = nil
local welcomeChecked = false

local MODAL_STRINGS = {
    es = {
        sub = "Mapa interactivo para |cff5ec2ffiPad, celular y 2.° monitor|r (100 % solo lectura)",
        steps =
            "|cfff3d7961.|r Descarga |cffffffffAzerothCompass-Companion.exe|r en GitHub Releases (|cff55ff88sin instalar Python|r). En macOS/Linux o scripts .bat/.sh, usa el código fuente (requiere Python 3.10+).\n" ..
            "|cfff3d7962.|r Haz doble clic en la app: el fantasma aparece junto al reloj y abre tu |cff5ec2ffcódigo QR|r. Por defecto NO se inicia con Windows (opcional en 1 clic desde su menú).\n" ..
            "|cfff3d7963.|r Posición, misiones, bolsas y cadáver se actualizan en vivo (sin /reload) vía una micro-línea de |cffffffff60×1 px|r (ocultable con |cfff3d796/ac pixel off|r).",
        ghLbl = "Descargar Companion App en GitHub Releases (clic + Ctrl+C para copiar):",
        portLbl = "Puerto local (si 8080 está ocupado, la app elige uno libre):",
        urlLbl = "URL del código QR (se abre sola al ejecutar la app; o cópiala en tu navegador):",
        cmdLbl = "App recomendada en Windows (o con puerto personalizado):",
        calBtn = "Calibrar Píxel",
        calHint = "Calibrar Píxel: resalta 6 s la línea de 60×1 px (debe quedar destapada, sin overlays).",
        calTipTitle = "Calibrar Pixel Bridge",
        calTipBody = "Muestra durante 6 s una etiqueta junto a la micro-línea de 60×1 px en la esquina superior izquierda para comprobar que está visible y sin otro addon encima (útil si el puente no enlaza el tiempo real).",
        okBtn = "Entendido",
        langBtn = "EN",
        footer = "Desarrollado por Ghost · © 2026 · ghost.swengineer@proton.me · /ac connect",
        ttQr = "QR local: ",
        ttPixel = "Tiempo real (Píxel): ",
        ttLeft = "|cfff3d796Clic izquierdo:|r Abrir guía de conexión y QR",
        ttRight = "|cfff3d796Clic derecho:|r Sincronizar misiones/bolsas (/ac r)",
        ttShift = "|cfff3d796Shift + Clic derecho:|r Activar/ocultar línea Píxel",
        ttDrag = "|cff9eb0c7Arrastra para mover alrededor del minimapa|r",
    },
    en = {
        sub = "Live companion map for |cff5ec2ffiPad, mobile & 2nd monitor|r (100% read-only)",
        steps =
            "|cfff3d7961.|r Download |cffffffffAzerothCompass-Companion.exe|r from GitHub Releases (|cff55ff88no Python required|r). For macOS/Linux or .bat/.sh scripts, use the source ZIP (requires Python 3.10+).\n" ..
            "|cfff3d7962.|r Double-click the app: the Ghost icon runs in your System Tray and opens your |cff5ec2ffQR code|r. Does NOT auto-start with Windows by default (optional 1-click toggle).\n" ..
            "|cfff3d7963.|r Position, quests, bags & corpse sync live (no /reload needed) via a tiny |cffffffff60x1 px|r strip at top-left (hide anytime with |cfff3d796/ac pixel off|r).",
        ghLbl = "Download Companion App on GitHub Releases (click + Ctrl+C):",
        portLbl = "Local port (if 8080 is busy, the app picks a free port):",
        urlLbl = "QR Code URL (opens automatically on launch, or copy into your browser):",
        cmdLbl = "Recommended Windows app (or with custom port):",
        calBtn = "Calibrate Pixel",
        calHint = "Calibrate Pixel: highlights the 60x1 px strip for 6s (keep it uncovered, no overlays).",
        calTipTitle = "Calibrate Pixel Bridge",
        calTipBody = "Shows a 6-second marker next to the 60x1 px strip at the top-left corner so you can confirm it is visible and uncovered (useful if live tracking does not lock).",
        okBtn = "Got it",
        langBtn = "ES",
        footer = "Developed by Ghost · © 2026 · ghost.swengineer@proton.me · /ac connect",
        ttQr = "Local QR: ",
        ttPixel = "Real-time (Pixel): ",
        ttLeft = "|cfff3d796Left-click:|r Open setup guide & QR link",
        ttRight = "|cfff3d796Right-click:|r Sync quests/bags & reload (/ac r)",
        ttShift = "|cfff3d796Shift + Right-click:|r Toggle live Pixel strip",
        ttDrag = "|cff9eb0c7Drag to move around the minimap|r",
    },
}

local function GetModalLang()
    AzerothCompassDB = AzerothCompassDB or {}
    if AzerothCompassDB.lang == "es" or AzerothCompassDB.lang == "en" then
        return AzerothCompassDB.lang
    end
    local okLoc, loc = pcall(GetLocale)
    loc = okLoc and SafeStr(loc) or ""
    if loc == "esES" or loc == "esMX" then
        return "es"
    end
    return "en"
end

local function GetConfiguredPort()
    AzerothCompassDB = AzerothCompassDB or {}
    local p = SafeNum(AzerothCompassDB.preferredPort)
    if p and p >= 1024 and p <= 65535 then
        return math.floor(p)
    end
    return 8080
end

local function CreateCleanEditBox(name, parent, width, height, numeric)
    local eb = CreateFrame("EditBox", name, parent, BackdropTemplateMixin and "BackdropTemplate" or nil)
    eb:SetSize(width, height)
    eb:SetAutoFocus(false)
    eb:SetFontObject(ChatFontNormal or GameFontHighlight)
    eb:SetTextInsets(8, 8, 0, 0)
    if numeric then eb:SetNumeric(true) end
    if eb.SetBackdrop then
        eb:SetBackdrop({
            bgFile = "Interface\\ChatFrame\\ChatFrameBackground",
            edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
            tile = true, tileSize = 16, edgeSize = 12,
            insets = { left = 3, right = 3, top = 3, bottom = 3 }
        })
        eb:SetBackdropColor(0.05, 0.07, 0.11, 0.92)
        eb:SetBackdropBorderColor(0.78, 0.64, 0.36, 0.75)
    else
        local bg = eb:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints(eb)
        bg:SetColorTexture(0.05, 0.07, 0.11, 0.92)
    end
    eb:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    eb:SetScript("OnEditFocusGained", function(self) self:HighlightText() end)
    return eb
end

local function ShowConnectModal(toggle)
    if connectModal then
        if toggle and connectModal:IsShown() then
            connectModal:Hide()
            return
        end
        if connectModal.applyLang then connectModal.applyLang(GetModalLang()) end
        local port = GetConfiguredPort()
        if connectModal.portBox then connectModal.portBox:SetText(tostring(port)) end
        if connectModal.urlBox then connectModal.urlBox:SetText("http://localhost:" .. port .. "/qr") end
        if connectModal.cmdBox then
            connectModal.cmdBox:SetText(port == 8080 and "AzerothCompass-Companion.exe" or ("AzerothCompass-Companion.exe --port " .. port))
        end
        connectModal:Show()
        return
    end

    local m = CreateFrame("Frame", "AzerothCompassConnectModal", UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)
    m:SetSize(500, 520)
    m:SetPoint("CENTER", UIParent, "CENTER", 0, 20)
    m:SetFrameStrata("DIALOG")
    m:SetMovable(true)
    m:EnableMouse(true)
    m:RegisterForDrag("LeftButton")
    m:SetScript("OnDragStart", m.StartMoving)
    m:SetScript("OnDragStop", m.StopMovingOrSizing)
    m:SetClampedToScreen(true)

    if m.SetBackdrop then
        m:SetBackdrop({
            bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background",
            edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border",
            tile = true, tileSize = 32, edgeSize = 24,
            insets = { left = 6, right = 6, top = 6, bottom = 6 }
        })
        m:SetBackdropColor(0.06, 0.08, 0.12, 0.96)
    else
        local bg = m:CreateTexture(nil, "BACKGROUND")
        bg:SetAllPoints(m)
        bg:SetColorTexture(0.06, 0.08, 0.12, 0.96)
    end

    if UISpecialFrames then
        table.insert(UISpecialFrames, "AzerothCompassConnectModal")
    end

    local CONTENT_W = 452

    local closeBtn = CreateFrame("Button", "AzerothCompassModalCloseBtn", m, "UIPanelCloseButton")
    closeBtn:SetPoint("TOPRIGHT", m, "TOPRIGHT", -6, -6)

    local langBtn = CreateFrame("Button", "AzerothCompassModalLangBtn", m, "UIPanelButtonTemplate")
    langBtn:SetSize(42, 22)
    langBtn:SetPoint("RIGHT", closeBtn, "LEFT", -4, 0)

    local logo = m:CreateTexture(nil, "ARTWORK")
    logo:SetSize(36, 36)
    logo:SetPoint("TOPLEFT", m, "TOPLEFT", 24, -18)
    logo:SetTexture(ADDON_ICON_PATH)

    local title = m:CreateFontString(nil, "OVERLAY", "GameFontNormalLarge")
    title:SetPoint("LEFT", logo, "RIGHT", 10, 7)
    title:SetText("|cfff3d796AzerothCompass|r  |cff9eb0c7v1.0.0 · WoW: Forever|r")

    local sub = m:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    sub:SetPoint("TOPLEFT", title, "BOTTOMLEFT", 0, -2)
    sub:SetWidth(355)
    sub:SetJustifyH("LEFT")

    local sepTop = m:CreateTexture(nil, "ARTWORK")
    sepTop:SetHeight(1)
    sepTop:SetWidth(CONTENT_W)
    sepTop:SetPoint("TOPLEFT", m, "TOPLEFT", 24, -62)
    sepTop:SetColorTexture(0.78, 0.64, 0.36, 0.35)

    local steps = m:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall")
    steps:SetPoint("TOPLEFT", sepTop, "BOTTOMLEFT", 0, -10)
    steps:SetWidth(CONTENT_W)
    steps:SetJustifyH("LEFT")
    steps:SetSpacing(5)
    if steps.SetWordWrap then steps:SetWordWrap(true) end

    local sepMid = m:CreateTexture(nil, "ARTWORK")
    sepMid:SetHeight(1)
    sepMid:SetWidth(CONTENT_W)
    sepMid:SetPoint("TOPLEFT", steps, "BOTTOMLEFT", 0, -12)
    sepMid:SetColorTexture(0.78, 0.64, 0.36, 0.28)

    local function MakeFieldLabel(anchor)
        local lbl = m:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall")
        lbl:SetPoint("TOPLEFT", anchor, "BOTTOMLEFT", 0, -10)
        lbl:SetWidth(CONTENT_W)
        lbl:SetJustifyH("LEFT")
        if lbl.SetWordWrap then lbl:SetWordWrap(true) end
        return lbl
    end

    -- URL oficial del Companion App en GitHub Releases
    local ghLbl = MakeFieldLabel(sepMid)
    local ghBox = CreateCleanEditBox("AzerothCompassModalGitHubBox", m, CONTENT_W, 24, false)
    ghBox:SetPoint("TOPLEFT", ghLbl, "BOTTOMLEFT", 0, -4)
    ghBox:SetText("https://github.com/ghosthien/AzerothCompass/releases/latest")

    -- Selector de puerto configurable
    local portLbl = MakeFieldLabel(ghBox)
    local portBox = CreateCleanEditBox("AzerothCompassModalPortBox", m, 74, 24, true)
    portBox:SetPoint("TOPLEFT", portLbl, "BOTTOMLEFT", 0, -5)
    portBox:SetMaxLetters(5)

    local urlLbl = MakeFieldLabel(portBox)
    local urlBox = CreateCleanEditBox("AzerothCompassModalUrlBox", m, CONTENT_W, 24, false)
    urlBox:SetPoint("TOPLEFT", urlLbl, "BOTTOMLEFT", 0, -4)

    local cmdLbl = MakeFieldLabel(urlBox)
    local cmdBox = CreateCleanEditBox("AzerothCompassModalCmdBox", m, CONTENT_W, 24, false)
    cmdBox:SetPoint("TOPLEFT", cmdLbl, "BOTTOMLEFT", 0, -4)

    local function applyPort(newPort)
        local p = tonumber(newPort)
        if not p or p < 1024 or p > 65535 then p = 8080 end
        p = math.floor(p)
        AzerothCompassDB = AzerothCompassDB or {}
        AzerothCompassDB.preferredPort = p
        portBox:SetText(tostring(p))
        urlBox:SetText("http://localhost:" .. p .. "/qr")
        cmdBox:SetText(p == 8080 and "AzerothCompass-Companion.exe" or ("AzerothCompass-Companion.exe --port " .. p))
    end

    portBox:SetScript("OnEnterPressed", function(self)
        applyPort(self:GetText())
        self:ClearFocus()
    end)
    portBox:SetScript("OnEditFocusLost", function(self)
        applyPort(self:GetText())
    end)

    -- Botones rapidos de puertos alternativos
    local presets = { 8080, 8081, 8888, 9090 }
    for idx, pVal in ipairs(presets) do
        local pb = CreateFrame("Button", "AzerothCompassModalPreset" .. idx, m, "UIPanelButtonTemplate")
        pb:SetSize(56, 22)
        pb:SetPoint("LEFT", portBox, "RIGHT", 10 + (idx - 1) * 62, 0)
        pb:SetText(tostring(pVal))
        pb:SetScript("OnClick", function() applyPort(pVal) end)
    end

    local sepBot = m:CreateTexture(nil, "ARTWORK")
    sepBot:SetHeight(1)
    sepBot:SetWidth(CONTENT_W)
    sepBot:SetPoint("BOTTOMLEFT", m, "BOTTOMLEFT", 24, 92)
    sepBot:SetColorTexture(0.78, 0.64, 0.36, 0.28)

    local calBtn = CreateFrame("Button", "AzerothCompassModalCalBtn", m, "UIPanelButtonTemplate")
    calBtn:SetSize(134, 24)
    calBtn:SetPoint("BOTTOMLEFT", m, "BOTTOMLEFT", 24, 58)
    calBtn:SetScript("OnClick", function()
        if NS.Pixel and NS.Pixel.Calibrate then NS.Pixel.Calibrate() end
    end)
    calBtn:SetScript("OnEnter", function(self)
        if not GameTooltip then return end
        local t = MODAL_STRINGS[GetModalLang()] or MODAL_STRINGS.en
        GameTooltip:SetOwner(self, "ANCHOR_TOP")
        GameTooltip:AddLine("|cfff3d796" .. t.calTipTitle .. "|r")
        GameTooltip:AddLine(t.calTipBody, 0.9, 0.93, 0.98, true)
        GameTooltip:Show()
    end)
    calBtn:SetScript("OnLeave", function()
        if GameTooltip then GameTooltip:Hide() end
    end)

    local okBtn = CreateFrame("Button", "AzerothCompassModalOkBtn", m, "UIPanelButtonTemplate")
    okBtn:SetSize(124, 24)
    okBtn:SetPoint("BOTTOMRIGHT", m, "BOTTOMRIGHT", -24, 58)
    okBtn:SetScript("OnClick", function()
        AzerothCompassDB = AzerothCompassDB or {}
        AzerothCompassDB.seenWelcome = true
        m:Hide()
    end)

    local calHint = m:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    calHint:SetPoint("TOPLEFT", calBtn, "BOTTOMLEFT", 0, -7)
    calHint:SetWidth(CONTENT_W)
    calHint:SetJustifyH("CENTER")
    if calHint.SetWordWrap then calHint:SetWordWrap(true) end

    local footer = m:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall")
    footer:SetPoint("BOTTOM", m, "BOTTOM", 0, 14)
    footer:SetWidth(CONTENT_W)
    footer:SetJustifyH("CENTER")

    local function applyLang(lang)
        local t = MODAL_STRINGS[lang] or MODAL_STRINGS.en
        sub:SetText(t.sub)
        steps:SetText(t.steps)
        ghLbl:SetText(t.ghLbl)
        portLbl:SetText(t.portLbl)
        urlLbl:SetText(t.urlLbl)
        cmdLbl:SetText(t.cmdLbl)
        calBtn:SetText(t.calBtn)
        calHint:SetText(t.calHint)
        okBtn:SetText(t.okBtn)
        langBtn:SetText(t.langBtn)
        footer:SetText(t.footer)
    end

    langBtn:SetScript("OnClick", function()
        AzerothCompassDB = AzerothCompassDB or {}
        local nextLang = (GetModalLang() == "es") and "en" or "es"
        AzerothCompassDB.lang = nextLang
        applyLang(nextLang)
    end)

    m.portBox = portBox
    m.urlBox = urlBox
    m.cmdBox = cmdBox
    m.applyLang = applyLang
    connectModal = m

    applyLang(GetModalLang())
    applyPort(GetConfiguredPort())
    m:Show()
end

local function UpdateMinimapButtonPosition(angleDeg)
    if not minimapBtn or not Minimap then return end
    local rad = math.rad(angleDeg or 215)
    local radius = ((Minimap:GetWidth() or 140) / 2) + 8
    local x = math.cos(rad) * radius
    local y = math.sin(rad) * radius
    minimapBtn:ClearAllPoints()
    minimapBtn:SetPoint("CENTER", Minimap, "CENTER", x, y)
end

local function CreateMinimapButton()
    if minimapBtn or not Minimap then return end

    AzerothCompassDB = AzerothCompassDB or {}
    local angle = SafeNum(AzerothCompassDB.minimapAngle) or 215

    local btn = CreateFrame("Button", "AzerothCompassMinimapButton", Minimap)
    btn:SetSize(31, 31)
    btn:SetFrameStrata("MEDIUM")
    btn:SetFrameLevel(8)
    btn:RegisterForClicks("LeftButtonUp", "RightButtonUp")
    btn:RegisterForDrag("LeftButton")

    local bg = btn:CreateTexture(nil, "BACKGROUND")
    bg:SetSize(24, 24)
    bg:SetPoint("CENTER", btn, "CENTER", 0, 0)
    bg:SetTexture(136467) -- Interface\Minimap\UI-Minimap-Background

    local icon = btn:CreateTexture(nil, "ARTWORK")
    icon:SetSize(20, 20)
    icon:SetPoint("CENTER", btn, "CENTER", 0, 0)
    icon:SetTexture(ADDON_ICON_PATH)

    local border = btn:CreateTexture(nil, "OVERLAY")
    border:SetSize(50, 50)
    border:SetPoint("TOPLEFT", btn, "TOPLEFT", 0, 0)
    border:SetTexture(136430) -- Interface\Minimap\MiniMap-TrackingBorder

    btn:SetHighlightTexture(136477, "ADD") -- Interface\Minimap\UI-Minimap-ZoomButton-Highlight

    btn:SetScript("OnDragStart", function(self)
        self.isDragging = true
        self:SetScript("OnUpdate", function()
            local mx, my = Minimap:GetCenter()
            local cx, cy = GetCursorPosition()
            local scale = Minimap:GetEffectiveScale() or 1
            if mx and my and cx and cy and scale > 0 then
                cx, cy = cx / scale, cy / scale
                local newAngle = math.deg(math.atan2(cy - my, cx - mx))
                AzerothCompassDB = AzerothCompassDB or {}
                AzerothCompassDB.minimapAngle = newAngle
                UpdateMinimapButtonPosition(newAngle)
            end
        end)
    end)

    btn:SetScript("OnDragStop", function(self)
        self.isDragging = false
        self:SetScript("OnUpdate", nil)
    end)

    btn:SetScript("OnClick", function(_, button)
        if button == "LeftButton" then
            pcall(ShowConnectModal, true)
        elseif button == "RightButton" then
            if IsShiftKeyDown and IsShiftKeyDown() and NS.Pixel then
                NS.Pixel.SetEnabled(not NS.Pixel.IsEnabled())
            else
                BuildPayload("MANUAL_SYNC")
                ReloadUI()
            end
        end
    end)

    btn:SetScript("OnEnter", function(self)
        if not GameTooltip then return end
        local t = MODAL_STRINGS[GetModalLang()] or MODAL_STRINGS.en
        GameTooltip:SetOwner(self, "ANCHOR_LEFT")
        GameTooltip:AddLine("|cfff3d796AzerothCompass|r |cff9eb0c7v1.0.0|r")
        local port = GetConfiguredPort()
        local pxState = (NS.Pixel and NS.Pixel.IsEnabled()) and "|cff3dd68cON (60x1 px)|r" or "|cffff6b6bOFF|r"
        GameTooltip:AddLine(t.ttQr .. "|cff5ec2ffhttp://localhost:" .. port .. "/qr|r", 0.85, 0.9, 0.96)
        GameTooltip:AddLine(t.ttPixel .. pxState, 0.85, 0.9, 0.96)
        GameTooltip:AddLine(" ")
        GameTooltip:AddLine(t.ttLeft, 1, 1, 1)
        GameTooltip:AddLine(t.ttRight, 1, 1, 1)
        GameTooltip:AddLine(t.ttShift, 1, 1, 1)
        GameTooltip:AddLine(t.ttDrag)
        GameTooltip:Show()
    end)

    btn:SetScript("OnLeave", function()
        if GameTooltip then GameTooltip:Hide() end
    end)

    minimapBtn = btn
    UpdateMinimapButtonPosition(angle)

    if AzerothCompassDB.minimapHidden then
        btn:Hide()
    else
        btn:Show()
    end
end

f:RegisterEvent("PLAYER_ENTERING_WORLD")
f:RegisterEvent("PLAYER_LOGIN")
f:RegisterEvent("ZONE_CHANGED_NEW_AREA")
f:RegisterEvent("ZONE_CHANGED")
f:RegisterEvent("QUEST_LOG_UPDATE")
pcall(f.RegisterEvent, f, "QUEST_ACCEPTED")
pcall(f.RegisterEvent, f, "QUEST_REMOVED")
pcall(f.RegisterEvent, f, "QUEST_TURNED_IN")
f:RegisterEvent("GROUP_ROSTER_UPDATE")
f:RegisterEvent("BAG_UPDATE_DELAYED")
pcall(f.RegisterEvent, f, "PLAYER_MONEY")
pcall(f.RegisterEvent, f, "PLAYER_LEVEL_UP")
pcall(f.RegisterEvent, f, "PLAYER_DEAD")
pcall(f.RegisterEvent, f, "PLAYER_ALIVE")
pcall(f.RegisterEvent, f, "PLAYER_UNGHOST")
f:RegisterEvent("MERCHANT_SHOW")
f:RegisterEvent("PLAYER_LOGOUT")

f:SetScript("OnEvent", function(_, event)
    if event == "MERCHANT_SHOW" then
        AutoSellJunkItems()
    end
    BuildPayload(event)
    if NS.Pixel and NS.Pixel.ForceUpdate then
        NS.Pixel.ForceUpdate()
    end
    if event == "PLAYER_LOGIN" or event == "PLAYER_ENTERING_WORLD" then
        pcall(CreateMinimapButton)
        if lastStreamQuests == nil then
            pcall(SyncLiveDelta, false, false)
            -- Re-sincronizar 4.5 s despues de entrar (cuando Questie termina su carga asincrona)
            if C_Timer and C_Timer.After then
                C_Timer.After(4.5, function()
                    pcall(BuildPayload, "QUESTIE_READY")
                    pcall(SyncLiveDelta, false, false)
                end)
            end
        end
        if not welcomeChecked then
            welcomeChecked = true
            AzerothCompassDB = AzerothCompassDB or {}
            if not AzerothCompassDB.seenWelcome then
                if C_Timer and C_Timer.After then
                    C_Timer.After(1.5, function()
                        if not AzerothCompassDB.seenWelcome then
                            pcall(ShowConnectModal, false)
                        end
                    end)
                else
                    pcall(ShowConnectModal, false)
                end
            end
        end
    elseif event == "ZONE_CHANGED_NEW_AREA" or event == "QUEST_LOG_UPDATE" or event == "QUEST_ACCEPTED"
        or event == "QUEST_REMOVED" or event == "QUEST_TURNED_IN" or event == "BAG_UPDATE_DELAYED"
        or event == "PLAYER_MONEY" or event == "PLAYER_LEVEL_UP" or event == "PLAYER_DEAD" or event == "PLAYER_ALIVE" or event == "PLAYER_UNGHOST" then
        ScheduleLiveDelta()
    end
end)

SLASH_AZEROTHCOMPASS1 = "/ac"
SLASH_AZEROTHCOMPASS2 = "/atm"
SlashCmdList["AZEROTHCOMPASS"] = function(msg)
    msg = (msg or ""):lower():match("^%s*(.-)%s*$")
    if msg == "help" or msg == "ayuda" then
        print("|cffc8a45d[AzerothCompass v1.0.0]|r Comandos disponibles (alias: /ac o /atm):")
        print("  |cfff3d796/ac|r                   - Muestra tu zona, mapID, coordenadas y misiones.")
        print("  |cfff3d796/ac connect|r           - Abre la guía de conexión, URL de QR y selector de puerto.")
        print("  |cfff3d796/ac minimap|r           - Muestra u oculta el botón del minimapa.")
        print("  |cfff3d796/ac sync|r              - Envía todas tus misiones en vivo sin hacer /reload.")
        print("  |cfff3d796/ac r|r                 - Guarda misiones/bolsas completas y recarga la interfaz.")
        print("  |cfff3d796/ac junk on|off|r       - Activa o desactiva venta automática de objetos grises.")
        print("  |cfff3d796/ac pixel on|off|r      - Activa u oculta la tira en tiempo real (Pixel Bridge).")
        print("  |cfff3d796/ac pixel calibrate|r   - Muestra la tira con marcador durante 6 s.")
        print("  |cfff3d796/ac pixel size 2|3|4|6|r  - Ajusta el tamaño de la micro-línea (defecto: 2 = 60×1 px).")
        print("  |cfff3d796/ac debug|r             - Muestra qué APIs de pines/POIs devuelven datos.")
        return
    end

    if msg == "connect" or msg == "qr" or msg == "guia" or msg == "guide" or msg == "setup" then
        pcall(ShowConnectModal, false)
        return
    end

    if msg == "sync" then
        pcall(SyncLiveDelta, true)
        print("|cffc8a45d[AzerothCompass]|r Enviando misiones y bolsas en vivo por Pixel Stream (sin /reload)...")
        return
    end

    if msg == "minimap" then
        CreateMinimapButton()
        if minimapBtn then
            AzerothCompassDB = AzerothCompassDB or {}
            local hide = minimapBtn:IsShown()
            AzerothCompassDB.minimapHidden = hide
            if hide then
                minimapBtn:Hide()
                print("|cffc8a45d[AzerothCompass]|r Boton del minimapa ocultado. Usa |cfff3d796/ac minimap|r para mostrarlo de nuevo.")
            else
                minimapBtn:Show()
                print("|cffc8a45d[AzerothCompass]|r Boton del minimapa visible.")
            end
        end
        return
    end

    if msg == "junk" or msg:match("^junk%s+") then
        local arg = msg:match("^junk%s+(.+)$") or ""
        AzerothCompassDB = AzerothCompassDB or {}
        if arg == "on" or arg == "1" then
            AzerothCompassDB.autoSellJunk = true
            print("|cffc8a45d[AzerothCompass]|r Venta automatica de objetos grises: |cff3dd68cACTIVADA|r.")
        elseif arg == "off" or arg == "0" then
            AzerothCompassDB.autoSellJunk = false
            print("|cffc8a45d[AzerothCompass]|r Venta automatica de objetos grises: |cffff6b6bDESACTIVADA|r.")
        else
            local st = (AzerothCompassDB.autoSellJunk ~= false) and "ACTIVADA" or "DESACTIVADA"
            print("|cffc8a45d[AzerothCompass]|r Venta automatica de grises: " .. st .. " | Uso: /ac junk on | off")
        end
        return
    end

    if msg == "debug" then
        PrintDebugInfo()
        return
    end

    if msg == "mapart" then
        PrintMapArtInfo()
        return
    end

    if msg == "dump-maps" or msg == "dumpmaps" then
        DumpMapCatalog()
        return
    end

    if msg == "pixel" or msg:match("^pixel%s+") then
        local arg = msg:match("^pixel%s+(.+)$") or ""
        if not NS.Pixel then
            print("|cffc8a45d[AzerothCompass Pixel]|r Modulo PixelEncoder no cargado.")
            return
        end
        if arg == "on" or arg == "1" then
            NS.Pixel.SetEnabled(true)
        elseif arg == "off" or arg == "0" then
            NS.Pixel.SetEnabled(false)
        elseif arg == "calibrate" or arg == "cal" then
            NS.Pixel.Calibrate()
        elseif arg:match("^size%s+%d+$") then
            local sz = tonumber(arg:match("^size%s+(%d+)$"))
            NS.Pixel.SetCellSize(sz)
        else
            print("|cffc8a45d[AzerothCompass Pixel]|r Estado: " .. (NS.Pixel.IsEnabled() and "ACTIVO" or "OCULTO") ..
                  " | Uso: /ac pixel on | off | calibrate | size 2|3|4|6")
        end
        return
    end

    local mapID, zone, px, py, qCount = BuildPayload("MANUAL_SYNC")
    if msg == "reload" or msg == "r" then
        ReloadUI()
        return
    end

    local coords = (px and py) and string.format("(%.1f, %.1f)", px * 100, py * 100) or "sin coordenadas"
    print(string.format("|cffc8a45d[AzerothCompass]|r %s [ID:%s] %s | Misiones: %d | Pixel: %s | Usa |cfff3d796/ac r|r",
        zone, tostring(mapID and math.floor(mapID) or "?"), coords, qCount,
        (NS.Pixel and NS.Pixel.IsEnabled()) and "ON" or "OFF"))
end
