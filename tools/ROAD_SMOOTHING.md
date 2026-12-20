# NASCAR track road smoothing export

## What changed

The existing circuit was retained. The 51 visible road-deck sections were rebuilt from their original cross-sections, smoothed as one closed centreline, and merged into one visible mesh named `01_ROAD_DECK_FULL_TRACK`.

The smoothing uses a periodic 21-station cubic Savitzky–Golay low-pass on the road centreline and bank-width vector. The half-width is renormalized at each station to avoid unintentionally widening or narrowing the circuit. The same interpolated deformation field was applied to road collision slices, guardrail collision slices, guardrail beams/supports, curbs, edge markings, and road markings. Off-road scenery and start/finish structures were left alone.

## Export layout

- `nascar_roblox_physics.gltf`: glTF 2.0 scene and all object definitions.
- `nascar_track_data_00.bin` through `nascar_track_data_05.bin`: preserved source mesh buffers.
- `nascar_track_smooth_00.bin` through `nascar_track_smooth_05.bin`: regenerated deck, deformed collider, and deformed roadside buffers.
- `roblox_track_collision_setup.lua`: Roblox Studio setup and runtime property audit.

Keep all twelve `.bin` files beside the `.gltf` file when importing. The merged visible road has a `TEXCOORD_0` UV set: U repeats every 32 studs along the circuit, and V spans 0–1 across the road width. The separate collision meshes are intentional and should not be merged into the visible road mesh.

## Static geometry audit

The exported glTF contains one visible road mesh (10,455 vertices, 20,808 triangles), 540 road collision slices (20,820 triangles), and 436 guardrail collision slices. The road collision triangle audit found zero degenerate triangles. All buffer references and scene/mesh references were checked after export.

The 21-station smoothing reduced the measured vertical centreline second-difference RMS by about 18.7%. The maximum centreline displacement was about 0.323 studs. This is a measured geometry improvement, not a guarantee of perfectly bump-free driving.

## Roblox Studio validation

The GitHub export can be statically checked, but vehicle suspension, wheel contact, and high-speed bounce must still be tested in Roblox Studio. Import the GLTF with its twelve external binary files in the same folder, then run `roblox_track_collision_setup.lua` on the imported track. The script reports whether the collision and visual MeshParts have the expected properties.
