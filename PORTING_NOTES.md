# Automated Redstone solid wire port (1.0.34)

## 1.0.41 eight-bit lever indicator and interaction fix

The eight-bit lever now uses opaque red indicator cubes instead of transparent
overlay plates. Each bit has a lower (off) and upper (on) position, with mirrored
indicators on both horizontal faces. Empty-hand right-clicks on either face
toggle the corresponding bit; redstone signal output remains intentionally
unimplemented.


## 1.0.34 east/west face-specific UV correction

The horizontal connector bones keep their collision and geometry extents, but both west/east arms now use the source model's non-mirrored 6x4 side range on every long face. Their outer caps use the same 4x4 core range. This removes the artificial left/right UV mirror without changing connection state or signal behavior.

## 1.0.33 horizontal connector UV direction reversal

The previous 1.0.32 side assignment was reversed in-world. The signed UV
orientation is now swapped: west keeps the positive source orientation and east
uses the mirrored range, with all connector geometry and collision unchanged.

## 1.0.32 horizontal connector UV orientation

The west (negative-X) connector now uses negative horizontal UV sizes while
the east connector keeps positive sizes. This matches the source model's
mirrored left/right cuboids without changing connector geometry or collision.
The previous bone-level `mirror` flags were removed because they flipped both
horizontal bones together.

## 1.0.31 horizontal connector UV orientation (superseded)

The previous build tried to mirror both horizontal connector bones at the bone
level. Version 1.0.32 replaces that global mirror with per-bone signed UVs so
west and east can use opposite horizontal orientations.

## 1.0.30 consumer feedback isolation

`GetStrength` reads the signal currently present at a coordinate. Lit redstone
lamps are consumers, not independent sources, so they are excluded from the
wire's external-input scan. This removes the feedback loop that could keep a
lamp lit after every real source was removed.

## 1.0.29 AABB query compatibility

NetEase `netease:aabb.enable` only accepts the connection query in this
runtime; block-state Molang is not valid in that context. Endpoint block IDs
are therefore registered in `netease:connection.blocks`, while the model keeps
using block-state visibility. This prevents the block-definition parser from
rejecting the wire and invalidating its recipes.

## 1.0.28 redstone endpoint connector

Solid wire now renders and collides with a short connector arm when adjacent to
redstone blocks, redstone lamps, torches, repeaters, comparators, observers, or
levers. These endpoint blocks receive the native redstone signal but remain
outside the cable graph. Removing an endpoint clears the directional state on
the next neighborhood refresh, so the cable does not remain visually hollow.

## 1.0.27 source removal falling-edge refresh

Source-destroy events now mark the affected coordinate as pending removal for a short window. During that window the wire network ignores any stale redstone strength returned for the old block, skips air explicitly, retries the neighborhood for 20 ticks, and scans all known wires instead of only currently powered entries. This forces a redstone-block-to-lamp path to reach zero after the source is broken.

## 1.0.26 symmetric connection state sync

When a wire is recomputed, the matching opposite connection state on an adjacent wire is updated in the same pass. This prevents one-sided east/west or north/south connections when neighbor events arrive in different orders.

## 1.0.25 dynamic connector visibility

Connector bones are now controlled by `minecraft:geometry.bone_visibility` in the block definition. The geometry no longer relies on unsupported bone-level `enable` fields, so an isolated wire renders only its small center core and each north/south/west/east/up/down arm appears only when its matching connection state is active.

## 1.0.24 state-count compatibility

The manual disconnect mask is now kept in the server runtime instead of a 64-value block state. NetEase limits each block-state enum array to 16 values, so the old mask caused `Block State enum array must have 16 or less elements` and made the block and its recipes invalid. The block now contains only the 16-value power state and six binary connection states (10 total state bits), while sneak disconnect/reconnect is tracked by position, dimension, and face in the server system.

## 1.0.22 explicit six-direction geometry

The pipe connection bones were restored to explicit north/south/west/east/up/down boxes based on the source mod's `pipe4con` and `pipe8con` models. The previous single north-facing box with bone rotations caused curved connections, vertical segments, and face/UV orientation errors in the NetEase renderer. Each connection bone is now gated by its matching `query.is_connect` index while reusing the original textures.

## 1.0.21 neighbor update on source removal

`SetBlockNew` now passes `isLegacy=True` and `updateNeighbors=True` on supported runtimes, with compatibility fallbacks for older signatures. This ensures the air/rebuild transition used when a wire's power crosses an edge notifies vanilla redstone consumers, so a lamp turns off after its redstone-block source is broken.

## 1.0.20 precise pipe collision and falling-edge rebuild

The solid wire uses collision boxes that match the source pipe geometry: a narrow center core plus six narrow connector arms. Each arm is enabled by the same `query.is_connect(0..5)` face query used by the model, so adjacent wires create a continuous collidable middle segment without making the whole block solid. The collision and clip arrays are identical, keeping ray detection within the physical cable.

When a wire power state crosses from zero to non-zero or back to zero, the server briefly replaces the wire with air, restores the exact aux/state value, and re-applies all custom states. This rebuilds the native NetEase redstone producer and sends a falling-edge update to vanilla consumers such as redstone lamps after a redstone block is destroyed.

## 1.0.19 reliable source-off refresh

The server keeps a bounded set of known wires in its fallback refresh loop, retries source removal for 12 ticks, and re-applies the full custom state dictionary after the native redstone component is rebuilt. This clears a wire's producer strength after a vanilla redstone block is broken and allows connected AABB segments to match the visible cable. Connector visibility is handled by the later 1.0.25 block-level `bone_visibility` fix.

## 1.0.18 dynamic pipe collision and source-off propagation

Wire blocks now use NetEase `netease:connection` plus `netease:aabb` arrays: the center core is always collidable, and each of the six connector segments is enabled only when that face is connected. The same connection queries drive the visible connector bones, so two adjacent wires gain a matching center-to-center collision segment without making the entire block solid. Redstone state changes are written through `SetBlockNew(..., updateNeighbors=True)` and vanilla player-destroy events are queued before removal, forcing producer strengths to fall to zero and notifying nearby redstone lamps when a source block is broken.

## 1.0.17 redstone source removal refresh

Player block destruction now invalidates nearby wire networks through `DestroyBlockEvent`, and neighbor changes queue both the affected wire and the changed neighbor position. Powered wires are also rechecked periodically, with air explicitly treated as zero signal, so removing a redstone block cannot leave a stale power value latched.

## 1.0.16 connector face/UV correction

All six connector bones now reuse the same north-facing source arm definition. Only the bone rotation changes by direction, so horizontal turns and vertical branches keep the same end-face, side-face, and UV mapping.

## 1.0.15 horizontal turn correction

The west/east connector bone rotations were reversed, so horizontal turns could render on the opposite side of a cable. The rotations are now mapped west=270 degrees and east=90 degrees around the Y axis.

## 1.0.14 solid-wire signal path

Solid wire acts as the bidirectional base cable: the server system reads external redstone strength at network endpoints and writes the network power back through the native producer component. A chain of solid wires can carry a redstone block signal to a lamp without separate input/output blocks.

## 1.0.13 connector and creative-tab correction

The connector bones now use the source-model arm definitions with matching face queries. The solid wire is assigned to the dedicated `wires` NetEase creative category with a tab icon.

## 1.0.12 block schema correction

The 2026-08-28 07:51 MC Studio log showed `Identifier must have a namespace` for `itemGroup.name.redstone`, followed by `Unexpected version for the loaded data` and invalid recipe results. The solid wire definition uses the confirmed `1.21.90` block format, and the resource `blocks.json` supplies texture and carried-texture aliases as a fallback mapping.

## 1.0.11 runtime correction

The 2026-08-28 MC Studio log reported `version_too_high ... 1.21.120,1.21.90`, followed by `Can not find pack manifest ... 1.0.10` and `Pack Stack - None`. This means the packs were rejected before Mod Python startup; the `entities` warning was only a consequence. Both manifests and world pack references are now `min_engine_version: 1.21.90`, version `1.0.11`.

This project ports the source mod's solid redstone wire as `emomchshkzh:solid_redstone_wire`. The other legacy wire variants were removed from the packs and are not part of this build.

The NetEase implementation uses the native `netease:redstone` block component and a Mod Python server system. Solid wire networks sum adjacent external redstone inputs, cap the native output at 15, and propagate that value across every mutually connected solid wire.

The resource pack uses the source mod's neutral `rsp1n` cable texture and reproduces its 4x4 pipe geometry with script-driven connection states. NetEase custom blocks cannot directly inherit the Java renderer, so the connection arms are represented as visible geometry bones. The block definition also uses `minecraft:item_visual` with a dedicated full-length item geometry. The current MC Studio run log reports a `1.21.90` content ceiling, so both manifests are pinned to `1.21.90`; do not raise them until a later run log explicitly accepts a newer baseline.

For runtime verification, fully restart MC Studio, disable any older copy of this add-on, enable the behavior and resource packs together, and create a new test world. Confirm the log contains `[AutomatedRedstone] solid redstone wire system loaded`, then test placement, six-way connections, sneak disconnect/reconnect, a redstone-block-to-lamp path, source removal, cable removal, recipe unlock, creative tab, hand model, and connector collision. The static checks do not prove in-game rendering, recipe unlocks, or event delivery.

The `entities/pack_marker.json` file is intentional. MC Studio uses the `entities` directory when reporting whether a behavior pack is mounted. The server system writes an `[AutomatedRedstone] NetEase server system loaded` line so a missing Mod Python entry is distinguishable from the editor's `get_world_record: None` and `global_chat_mgr` startup noise.

The solid wire uses the dedicated NetEase `wires` creative category and `netease_group` list. The category icon is `textures/ui/wires_tab.png`. Directional connector bones use the source model's face orientation, keeping connector UVs consistent on every side.

