# -*- coding: utf-8 -*-

import mod.server.extraServerApi as serverApi


ServerSystem = serverApi.GetServerSystemCls()
NAMESPACE = "emomchshkzh"
SOLID = NAMESPACE + ":solid_redstone_wire"
EIGHT_BIT_LEVER = NAMESPACE + ":eight_bit_lever"
POWER_STATE = NAMESPACE + ":power"
WIRES = frozenset((SOLID,))
LEVER_BIT_NAMES = tuple(NAMESPACE + ":bit{}".format(i) for i in range(8))
# These blocks are redstone endpoints rather than cable nodes.  They do not
# become part of the cable network, but the cable still renders/collides with
# a short arm up to their block face so the connection is not visually hollow.
REDSTONE_ENDPOINTS = frozenset((
    "minecraft:redstone_block",
    "minecraft:redstone_lamp",
    "minecraft:lit_redstone_lamp",
    "minecraft:redstone_torch",
    "minecraft:unlit_redstone_torch",
    "minecraft:repeater",
    "minecraft:comparator",
    "minecraft:observer",
    "minecraft:lever",
))
# GetStrength reports the signal currently present at a block position.  A
# lamp is a consumer, so reading it as an external source would feed the wire
# output back into the same network and keep the lamp permanently lit.
REDSTONE_CONSUMERS = frozenset((
    "minecraft:redstone_lamp",
    "minecraft:lit_redstone_lamp",
))
AIR_BLOCKS = frozenset(("minecraft:air", "minecraft:cave_air", "minecraft:void_air"))
FACE_OFFSETS = (
    (0, -1, 0),
    (0, 1, 0),
    (0, 0, -1),
    (0, 0, 1),
    (-1, 0, 0),
    (1, 0, 0),
)
OPPOSITE_FACE = (1, 0, 3, 2, 5, 4)
CONNECTIONS = (
    (NAMESPACE + ":connect_down", FACE_OFFSETS[0]),
    (NAMESPACE + ":connect_up", FACE_OFFSETS[1]),
    (NAMESPACE + ":connect_north", FACE_OFFSETS[2]),
    (NAMESPACE + ":connect_south", FACE_OFFSETS[3]),
    (NAMESPACE + ":connect_west", FACE_OFFSETS[4]),
    (NAMESPACE + ":connect_east", FACE_OFFSETS[5]),
)
CONNECTION_STATE_NAMES = tuple(item[0] for item in CONNECTIONS)
STATE_NAMES = (POWER_STATE,) + CONNECTION_STATE_NAMES


def _add(pos, offset):
    if not isinstance(pos, (tuple, list)) or len(pos) < 3:
        return None
    if not isinstance(offset, (tuple, list)) or len(offset) < 3:
        return None
    return pos[0] + offset[0], pos[1] + offset[1], pos[2] + offset[2]


class AutomatedRedstoneServerSystem(ServerSystem):

    def __init__(self, namespace, system_name):
        ServerSystem.__init__(self, namespace, system_name)
        self._level_id = serverApi.GetLevelId()
        factory = serverApi.GetEngineCompFactory()
        self._block_info = factory.CreateBlockInfo(self._level_id)
        self._block_state = factory.CreateBlockState(self._level_id)
        self._redstone = factory.CreateRedStone(self._level_id)
        self._queued = {}
        self._known_wires = set()
        self._powered_wires = set()
        self._recent_uses = {}
        self._manual_disconnect = set()
        self._pending_removals = {}
        self._tick = 0
        self._refreshing = False

        engine_namespace = serverApi.GetEngineNamespace()
        engine_system = serverApi.GetEngineSystemName()
        for event_name, handler in (
            ("EntityPlaceBlockAfterServerEvent", self._on_place),
            ("ServerBlockUseEvent", self._on_block_use),
            ("ServerPlayerTryDestroyBlockEvent", self._on_destroy),
            ("BlockRemoveServerEvent", self._on_remove),
            ("DestroyBlockEvent", self._on_destroy),
            ("BlockNeighborChangedServerEvent", self._on_neighbor_changed),
            ("BlockStrengthChangedServerEvent", self._on_strength_changed),
            ("OnScriptTickServer", self._on_tick),
        ):
            self.ListenForEvent(engine_namespace, engine_system, event_name, self, handler)
        print("[AutomatedRedstone] solid redstone wire system loaded")

    def Destroy(self):
        self.UnListenAllEvents()

    def _event_dimension(self, args):
        if not isinstance(args, dict):
            return 0
        value = args.get("dimensionId", args.get("dimension_id", args.get("dimension", 0)))
        try:
            return int(value)
        except Exception:
            return 0

    def _position_value(self, value):
        if isinstance(value, dict):
            nested = value.get("pos", value.get("position", value.get("blockPos")))
            if nested is not None:
                parsed = self._position_value(nested)
                if parsed is not None:
                    return parsed
            x = value.get("x", value.get("posX", value.get("blockX")))
            y = value.get("y", value.get("posY", value.get("blockY")))
            z = value.get("z", value.get("posZ", value.get("blockZ")))
            if x is not None and y is not None and z is not None:
                try:
                    return int(x), int(y), int(z)
                except Exception:
                    return None
        elif isinstance(value, (tuple, list)) and len(value) >= 3:
            try:
                return int(value[0]), int(value[1]), int(value[2])
            except Exception:
                return None
        return None

    def _event_pos(self, args):
        if not isinstance(args, dict):
            return None
        for key in ("pos", "blockPos", "block_position", "position", "block"):
            parsed = self._position_value(args.get(key))
            if parsed is not None:
                return parsed
        x = args.get("x", args.get("posX", args.get("blockX")))
        y = args.get("y", args.get("posY", args.get("blockY")))
        z = args.get("z", args.get("posZ", args.get("blockZ")))
        if x is None or y is None or z is None:
            return None
        try:
            return int(x), int(y), int(z)
        except Exception:
            return None

    def _event_neighbor_pos(self, args):
        if not isinstance(args, dict):
            return None
        for key in ("neighborPos", "neighbor_position", "neighbor"):
            parsed = self._position_value(args.get(key))
            if parsed is not None:
                return parsed
        values = (
            args.get("neighborPosX", args.get("neighborX")),
            args.get("neighborPosY", args.get("neighborY")),
            args.get("neighborPosZ", args.get("neighborZ")),
        )
        if any(value is None for value in values):
            return None
        try:
            return int(values[0]), int(values[1]), int(values[2])
        except Exception:
            return None

    def _event_block_name(self, args):
        if not isinstance(args, dict):
            return None
        for key in ("blockName", "block_name", "blockIdentifier", "identifier"):
            value = args.get(key)
            if isinstance(value, str) and value:
                if ":" not in value and value in ("solid_redstone_wire", "eight_bit_lever"):
                    return NAMESPACE + ":" + value
                return value
        return None

    def _event_hit(self, args):
        if not isinstance(args, dict):
            return None
        for key in ("clickPos", "click_position", "hitPos", "hit_position", "hit", "click"):
            value = args.get(key)
            if isinstance(value, dict):
                x = value.get("x", value.get("clickX", value.get("hitX")))
                y = value.get("y", value.get("clickY", value.get("hitY")))
                z = value.get("z", value.get("clickZ", value.get("hitZ")))
                if x is not None and y is not None and z is not None:
                    try:
                        return float(x), float(y), float(z)
                    except Exception:
                        pass
            elif isinstance(value, (tuple, list)) and len(value) >= 3:
                try:
                    return float(value[0]), float(value[1]), float(value[2])
                except Exception:
                    pass
        values = (
            args.get("clickX", args.get("hitX")),
            args.get("clickY", args.get("hitY")),
            args.get("clickZ", args.get("hitZ")),
        )
        if any(value is None for value in values):
            return None
        try:
            return float(values[0]), float(values[1]), float(values[2])
        except Exception:
            return None

    def _lever_hit_bit(self, args, pos):
        hit = self._event_hit(args)
        if hit is None or pos is None:
            return None
        local = []
        for value, block_coord in zip(hit, pos):
            # Event builds differ: some report 0..1, some 0..16, and some
            # return a world-space hit position. Normalize all three forms.
            if -0.01 <= value <= 1.01:
                part = value
            elif -0.1 <= value <= 16.1:
                part = value / 16.0
            elif abs(value - block_coord) <= 1.1:
                part = value - block_coord
            else:
                return None
            local.append(max(0.0, min(0.9999, part)))
        column = min(3, int(local[0] * 4.0))
        row = 0 if local[1] >= 0.5 else 1
        return row * 4 + column

    def _lever_states(self, pos, dimension_id):
        if self._block_name(pos, dimension_id) != EIGHT_BIT_LEVER:
            return {}
        try:
            states = self._block_state.GetBlockStates(pos, dimension_id)
        except Exception:
            return {}
        if not isinstance(states, dict):
            return {}
        normalized = {}
        for name in LEVER_BIT_NAMES:
            try:
                normalized[name] = 1 if int(states.get(name, 0)) else 0
            except Exception:
                normalized[name] = 0
        return normalized

    def _set_lever_states(self, pos, dimension_id, states):
        if not isinstance(states, dict) or self._block_name(pos, dimension_id) != EIGHT_BIT_LEVER:
            return
        normalized = {name: 1 if int(states.get(name, 0)) else 0 for name in LEVER_BIT_NAMES}
        try:
            aux = int(self._block_state.GetBlockAuxValueFromStates(EIGHT_BIT_LEVER, normalized))
            self._set_block_new(pos, {"name": EIGHT_BIT_LEVER, "aux": aux}, dimension_id)
            self._block_state.SetBlockStates(pos, normalized, dimension_id)
        except Exception as exc:
            try:
                self._block_state.SetBlockStates(pos, normalized, dimension_id)
            except Exception:
                pass
            print("[AutomatedRedstone] 8-bit lever update failed: {}".format(exc))

    def _mark_pending_removal(self, pos, dimension_id):
        if pos is None:
            return
        key = (pos[0], pos[1], pos[2], dimension_id)
        self._pending_removals[key] = self._tick + 20

    def _pending_removal(self, pos, dimension_id):
        if pos is None:
            return False
        return (pos[0], pos[1], pos[2], dimension_id) in self._pending_removals

    def _on_place(self, args):
        if not self._refreshing:
            self._queue_neighborhood(self._event_pos(args), self._event_dimension(args))

    def _on_block_use(self, args):
        if self._refreshing or not isinstance(args, dict):
            return
        block_name = self._event_block_name(args)
        if block_name == EIGHT_BIT_LEVER:
            self._on_eight_bit_lever_use(args)
            return
        if block_name != SOLID:
            return
        player_id = args.get("playerId")
        sneaking = bool(args.get("isSneaking", args.get("sneaking", False)))
        if not sneaking and player_id:
            try:
                sneaking = bool(serverApi.GetEngineCompFactory().CreatePlayer(player_id).isSneaking())
            except Exception:
                pass
        item = args.get("itemDict")
        item_name = None
        if isinstance(item, dict):
            item_name = item.get("newItemName") or item.get("itemName") or item.get("name")
        holding_item = bool(item_name and item_name != "minecraft:air")
        if holding_item and not sneaking:
            return
        args["cancel"] = True
        if not sneaking:
            return
        try:
            face = int(args.get("face"))
        except Exception:
            return
        if face not in range(6):
            return
        pos = self._event_pos(args)
        dimension_id = self._event_dimension(args)
        if pos is None:
            return
        use_key = (player_id or "", pos[0], pos[1], pos[2], dimension_id, face)
        last_use = self._recent_uses.get(use_key)
        if last_use is not None and self._tick - last_use < 6:
            return
        self._recent_uses[use_key] = self._tick
        neighbor = _add(pos, FACE_OFFSETS[face])
        states = self._states(pos, dimension_id)
        if not states:
            return
        current = int(states.get(CONNECTION_STATE_NAMES[face], 0))
        connect = 0 if current else 1
        self._toggle_connection(pos, dimension_id, face, connect)
        if self._is_wire(neighbor, dimension_id):
            self._toggle_connection(neighbor, dimension_id, OPPOSITE_FACE[face], connect)
        self._queue_neighborhood(pos, dimension_id)
        if self._is_wire(neighbor, dimension_id):
            self._queue_neighborhood(neighbor, dimension_id)

    def _on_eight_bit_lever_use(self, args):
        player_id = args.get("playerId")
        sneaking = bool(args.get("isSneaking", args.get("sneaking", False)))
        item = args.get("itemDict")
        item_name = None
        if isinstance(item, dict):
            item_name = item.get("newItemName") or item.get("itemName") or item.get("name")
        holding_item = bool(item_name and item_name != "minecraft:air")
        # Keep normal item use/placement when the player is holding an item.
        if holding_item and not sneaking:
            return
        try:
            face = int(args.get("face"))
        except Exception:
            return
        # The panel is visible on both horizontal faces; allow either face to
        # be clicked so the control works from either side of the block.
        if face not in (2, 3):
            return
        pos = self._event_pos(args)
        dimension_id = self._event_dimension(args)
        if pos is None:
            return
        bit = self._lever_hit_bit(args, pos)
        if bit is None or bit not in range(8):
            return
        use_key = ("lever", player_id or "", pos[0], pos[1], pos[2], dimension_id, bit)
        last_use = self._recent_uses.get(use_key)
        if last_use is not None and self._tick - last_use < 6:
            return
        states = self._lever_states(pos, dimension_id)
        if not states:
            return
        self._recent_uses[use_key] = self._tick
        state_name = LEVER_BIT_NAMES[bit]
        states[state_name] = 0 if states.get(state_name, 0) else 1
        self._set_lever_states(pos, dimension_id, states)
        args["cancel"] = True

    def _toggle_connection(self, pos, dimension_id, face, connect):
        states = self._states(pos, dimension_id)
        if not states:
            return
        state_name = CONNECTION_STATE_NAMES[face]
        key = (pos[0], pos[1], pos[2], dimension_id, face)
        if connect:
            self._manual_disconnect.discard(key)
        else:
            self._manual_disconnect.add(key)
        states[state_name] = 1 if connect else 0
        self._set_states(pos, dimension_id, states)

    def _on_destroy(self, args):
        if self._refreshing:
            return
        pos = self._event_pos(args)
        dimension_id = self._event_dimension(args)
        self._mark_pending_removal(pos, dimension_id)
        self._queue_neighborhood(pos, dimension_id)

    def _on_remove(self, args):
        if self._refreshing:
            return
        pos = self._event_pos(args)
        dimension_id = self._event_dimension(args)
        self._mark_pending_removal(pos, dimension_id)
        self._queue_neighborhood(pos, dimension_id)

    def _on_neighbor_changed(self, args):
        if self._refreshing:
            return
        dimension_id = self._event_dimension(args)
        self._queue_neighborhood(self._event_pos(args), dimension_id)
        neighbor = self._event_neighbor_pos(args)
        self._queue_neighborhood(neighbor, dimension_id)

    def _on_strength_changed(self, args):
        if not self._refreshing:
            self._queue_neighborhood(self._event_pos(args), self._event_dimension(args))

    def _queue_neighborhood(self, pos, dimension_id):
        if pos is None:
            return
        self._queue(pos, dimension_id)
        for offset in FACE_OFFSETS:
            self._queue(_add(pos, offset), dimension_id)

    def _queue(self, pos, dimension_id):
        if not isinstance(pos, (tuple, list)) or len(pos) < 3:
            return
        key = (pos[0], pos[1], pos[2], dimension_id)
        current = self._queued.get(key)
        if current is None:
            self._queued[key] = [self._tick + 1, 20]
        else:
            current[0] = min(current[0], self._tick + 1)
            current[1] = 20

    def _on_tick(self, args=None):
        self._tick += 1
        for key, tick in list(self._recent_uses.items()):
            if self._tick - tick >= 6:
                self._recent_uses.pop(key, None)
        for key, expiry in list(self._pending_removals.items()):
            pos = (key[0], key[1], key[2])
            if self._tick >= expiry or self._block_name(pos, key[3]) in AIR_BLOCKS:
                self._pending_removals.pop(key, None)
        for key in list(self._pending_removals):
            self._queue_neighborhood((key[0], key[1], key[2]), key[3])
        if self._tick % 2 == 0:
            for key in list(self._known_wires)[:512]:
                self._queue((key[0], key[1], key[2]), key[3])
        for key in list(self._queued):
            queued = self._queued.get(key)
            if queued is None or queued[0] > self._tick:
                continue
            self._refreshing = True
            try:
                self._recompute_at((key[0], key[1], key[2]), key[3])
            except Exception as exc:
                print("[AutomatedRedstone] update failed: {}".format(exc))
            finally:
                self._refreshing = False
            queued[1] -= 1
            if queued[1] <= 0:
                self._queued.pop(key, None)
            else:
                queued[0] = self._tick + 1

    def _block_name(self, pos, dimension_id):
        if pos is None:
            return None
        try:
            block = self._block_info.GetBlockNew(pos, dimension_id)
        except Exception:
            return None
        if not isinstance(block, dict):
            return None
        name = block.get("name") or block.get("fullName") or block.get("identifier")
        if not name:
            return None
        if ":" not in name:
            name = (block.get("namespace") or "minecraft") + ":" + name
        return name

    def _states(self, pos, dimension_id):
        try:
            states = self._block_state.GetBlockStates(pos, dimension_id)
        except Exception:
            return {}
        if not isinstance(states, dict):
            return {}
        normalized = {}
        for name in STATE_NAMES:
            value = states.get(name, 0)
            try:
                value = int(value)
            except Exception:
                value = 0
            if name == POWER_STATE:
                value = max(0, min(15, value))
            else:
                value = 1 if value else 0
            normalized[name] = value
        return normalized

    def _set_block_new(self, pos, block_dict, dimension_id):
        try:
            return self._block_info.SetBlockNew(pos, block_dict, 0, dimension_id, True, True)
        except TypeError:
            try:
                return self._block_info.SetBlockNew(pos, block_dict, 0, dimension_id, True)
            except TypeError:
                return self._block_info.SetBlockNew(pos, block_dict, 0, dimension_id)

    def _set_states(self, pos, dimension_id, states, force_rebuild=False):
        if self._block_name(pos, dimension_id) != SOLID or not isinstance(states, dict):
            return
        try:
            aux = int(self._block_state.GetBlockAuxValueFromStates(SOLID, states))
            if aux < 0:
                if force_rebuild:
                    self._set_block_new(pos, {"name": "minecraft:air"}, dimension_id)
                    self._set_block_new(pos, {"name": SOLID}, dimension_id)
                self._block_state.SetBlockStates(pos, states, dimension_id)
                return
            block_dict = {"name": SOLID, "aux": aux}
            if force_rebuild:
                self._set_block_new(pos, {"name": "minecraft:air"}, dimension_id)
            self._set_block_new(pos, block_dict, dimension_id)
            self._block_state.SetBlockStates(pos, states, dimension_id)
        except Exception as exc:
            try:
                self._block_state.SetBlockStates(pos, states, dimension_id)
            except Exception:
                pass
            print("[AutomatedRedstone] state update failed: {}".format(exc))

    def _is_wire(self, pos, dimension_id):
        return self._block_name(pos, dimension_id) in WIRES

    def _is_endpoint(self, pos, dimension_id):
        return self._block_name(pos, dimension_id) in REDSTONE_ENDPOINTS

    def _connected(self, pos, face, dimension_id):
        neighbor = _add(pos, FACE_OFFSETS[face])
        if not self._is_wire(neighbor, dimension_id):
            return False
        if (pos[0], pos[1], pos[2], dimension_id, face) in self._manual_disconnect:
            return False
        if (neighbor[0], neighbor[1], neighbor[2], dimension_id, OPPOSITE_FACE[face]) in self._manual_disconnect:
            return False
        states = self._states(pos, dimension_id)
        neighbor_states = self._states(neighbor, dimension_id)
        return bool(
            int(states.get(CONNECTION_STATE_NAMES[face], 0))
            and int(neighbor_states.get(CONNECTION_STATE_NAMES[OPPOSITE_FACE[face]], 0))
        )

    def _network(self, start, dimension_id):
        if not self._is_wire(start, dimension_id):
            return []
        queue = [start]
        index = 0
        seen = set((start,))
        result = []
        while index < len(queue):
            pos = queue[index]
            index += 1
            if not self._is_wire(pos, dimension_id):
                continue
            result.append(pos)
            for face in range(6):
                next_pos = _add(pos, FACE_OFFSETS[face])
                if next_pos in seen or not self._connected(pos, face, dimension_id):
                    continue
                seen.add(next_pos)
                queue.append(next_pos)
        return result

    def _external_strength(self, pos, dimension_id):
        states = self._states(pos, dimension_id)
        total = 0
        for face, offset in enumerate(FACE_OFFSETS):
            if (pos[0], pos[1], pos[2], dimension_id, face) in self._manual_disconnect:
                continue
            next_pos = _add(pos, offset)
            if self._is_wire(next_pos, dimension_id):
                continue
            if self._pending_removal(next_pos, dimension_id):
                continue
            next_name = self._block_name(next_pos, dimension_id)
            if next_name in AIR_BLOCKS or next_name in REDSTONE_CONSUMERS:
                continue
            try:
                total += max(0, min(15, int(self._redstone.GetStrength(next_pos, dimension_id))))
            except Exception:
                pass
        return max(0, min(255, total))

    def _write_power(self, pos, dimension_id, power):
        states = self._states(pos, dimension_id)
        if not states:
            return
        previous = int(states.get(POWER_STATE, 0))
        power = max(0, min(15, int(power)))
        if previous == power:
            return
        states[POWER_STATE] = power
        key = (pos[0], pos[1], pos[2], dimension_id)
        self._known_wires.add(key)
        if power:
            self._powered_wires.add(key)
        else:
            self._powered_wires.discard(key)
        edge = (previous == 0) != (power == 0)
        if edge:
            print("[AutomatedRedstone] power transition {} -> {} at {}".format(previous, power, pos))
        self._set_states(pos, dimension_id, states, force_rebuild=edge)

    def _write_connections(self, pos, dimension_id):
        states = self._states(pos, dimension_id)
        if not states:
            return
        changed = False
        for face, (state_name, offset) in enumerate(CONNECTIONS):
            neighbor = _add(pos, offset)
            neighbor_is_wire = self._is_wire(neighbor, dimension_id)
            neighbor_states = self._states(neighbor, dimension_id) if neighbor_is_wire else {}
            endpoint = self._is_endpoint(neighbor, dimension_id)
            connected = 1 if (
                (neighbor_states or endpoint)
                and (pos[0], pos[1], pos[2], dimension_id, face) not in self._manual_disconnect
                and (
                    not neighbor_is_wire
                    or (neighbor[0], neighbor[1], neighbor[2], dimension_id, OPPOSITE_FACE[face])
                    not in self._manual_disconnect
                )
            ) else 0
            if int(states.get(state_name, 0)) != connected:
                states[state_name] = connected
                changed = True
            if neighbor_states:
                opposite_name = CONNECTION_STATE_NAMES[OPPOSITE_FACE[face]]
                if int(neighbor_states.get(opposite_name, 0)) != connected:
                    neighbor_states[opposite_name] = connected
                    self._set_states(neighbor, dimension_id, neighbor_states)
        if changed:
            self._set_states(pos, dimension_id, states)

    def _recompute_at(self, pos, dimension_id):
        if not self._is_wire(pos, dimension_id):
            self._known_wires.discard((pos[0], pos[1], pos[2], dimension_id))
            self._powered_wires.discard((pos[0], pos[1], pos[2], dimension_id))
            for face in range(6):
                self._manual_disconnect.discard((pos[0], pos[1], pos[2], dimension_id, face))
            return
        self._known_wires.add((pos[0], pos[1], pos[2], dimension_id))
        self._write_connections(pos, dimension_id)
        network = self._network(pos, dimension_id)
        signal = sum(self._external_strength(item, dimension_id) for item in network)
        output = max(0, min(15, signal))
        for item in network:
            self._write_power(item, dimension_id, output)
