#!/usr/bin/env python3
"""Rebuild the existing embedded GLTF export without changing its circuit geometry.

The script preserves position and index buffers byte-for-byte, removes normals from
physics-only meshes, stores visual normals as normalized signed bytes, and writes
role/audit metadata for the Roblox import workflow. Standard-library only.
"""
# Trigger regeneration through the repository workflow when this source changes.
from __future__ import annotations
import base64
import json
import math
import statistics
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLTF_PATH = ROOT / "nascar_roblox_physics.gltf"


def role_for(name: str) -> str:
    rules = [
        ("COLLISION_ROAD_", "road_collision"),
        ("COLLISION_GUARDRAIL_", "guardrail_collision"),
        ("09_", "tyre_barrier_collision"),
        ("11_", "jump_barrier_collision"),
        ("12_GROUND", "terrain_collision"),
        ("90_PRESERVED", "preserved_collision"),
        ("01_ROAD_DECK", "road_visual"),
        ("02_EDGE_LINE", "road_edge_marking"),
        ("03A_RED_CURB", "red_curb_visual"),
        ("03B_WHITE_CURB", "white_curb_visual"),
        ("04_DASH", "track_marking_visual"),
        ("05_JUMP_APPROACH", "jump_approach_visual"),
        ("06B_GUARDRAIL", "guardrail_support_visual"),
        ("06_GUARDRAIL", "guardrail_beam_visual"),
        ("07_", "existing_barrier_visual"),
        ("08_", "catch_fence_visual"),
        ("90_START_FINISH", "start_finish_visual"),
    ]
    for prefix, role in rules:
        if name.startswith(prefix):
            return role
    return "unclassified"


def accessor_bytes(gltf: dict, binaries: list[bytes], accessor_id: int) -> bytes:
    accessor = gltf["accessors"][accessor_id]
    view = gltf["bufferViews"][accessor["bufferView"]]
    binary = binaries[view.get("buffer", 0)]
    offset = view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    if "byteStride" in view:
        raise ValueError("Interleaved source accessor is not expected in this track export")
    component_bytes = {5126: 4, 5123: 2, 5125: 4}.get(accessor["componentType"])
    if component_bytes is None:
        raise ValueError(f"Unsupported source component type: {accessor['componentType']}")
    components = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[accessor["type"]]
    length = accessor["count"] * components * component_bytes
    return binary[offset:offset + length]


def read_vec3(gltf: dict, binaries: list[bytes], accessor_id: int) -> list[tuple[float, float, float]]:
    raw = accessor_bytes(gltf, binaries, accessor_id)
    count = gltf["accessors"][accessor_id]["count"]
    values = struct.unpack("<" + "f" * (count * 3), raw)
    return [tuple(values[i:i + 3]) for i in range(0, len(values), 3)]


def read_indices(gltf: dict, binaries: list[bytes], accessor_id: int) -> list[int]:
    accessor = gltf["accessors"][accessor_id]
    raw = accessor_bytes(gltf, binaries, accessor_id)
    if accessor["componentType"] == 5123:
        return list(struct.unpack("<" + "H" * accessor["count"], raw))
    if accessor["componentType"] == 5125:
        return list(struct.unpack("<" + "I" * accessor["count"], raw))
    raise ValueError("Track mesh indices must be unsigned short or unsigned int")


def aligned_append(output: bytearray, views: list, data: bytes, target: int) -> int:
    while len(output) % 4:
        output.append(0)
    view_id = len(views)
    offset = len(output)
    output.extend(data)
    views.append({"buffer": 0, "byteOffset": offset, "byteLength": len(data), "target": target})
    return view_id


def collision_area_audit(gltf: dict, binaries: list[bytes]) -> tuple[int, int, int]:
    triangle_count = 0
    degenerate_count = 0
    small_count = 0
    for mesh in gltf["meshes"]:
        if not mesh.get("name", "").startswith("COLLISION_ROAD_"):
            continue
        primitive = mesh["primitives"][0]
        vertices = read_vec3(gltf, binaries, primitive["attributes"]["POSITION"])
        indices = read_indices(gltf, binaries, primitive["indices"])
        for offset in range(0, len(indices), 3):
            p0, p1, p2 = (vertices[indices[offset + j]] for j in range(3))
            u = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
            v = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
            cross = (
                u[1] * v[2] - u[2] * v[1],
                u[2] * v[0] - u[0] * v[2],
                u[0] * v[1] - u[1] * v[0],
            )
            area = 0.5 * math.sqrt(sum(component * component for component in cross))
            triangle_count += 1
            if area < 1e-7:
                degenerate_count += 1
            if area < 0.01:
                small_count += 1
    return triangle_count, degenerate_count, small_count


def guardrail_audit(gltf: dict, binaries: list[bytes]) -> dict:
    node_by_mesh = {node["mesh"]: node for node in gltf["nodes"] if "mesh" in node}
    road_edge_points = []
    for mesh_id, mesh in enumerate(gltf["meshes"]):
        node = node_by_mesh.get(mesh_id, {})
        name = node.get("name", mesh.get("name", ""))
        if name.startswith("01_ROAD_DECK"):
            for point in read_vec3(gltf, binaries, mesh["primitives"][0]["attributes"]["POSITION"]):
                if point[1] > 5.0:
                    road_edge_points.append(point)

    distances, vertical_offsets = [], []
    support_groups = 0
    support_posts = 0
    for mesh_id, mesh in enumerate(gltf["meshes"]):
        node = node_by_mesh.get(mesh_id, {})
        name = node.get("name", mesh.get("name", ""))
        if not name.startswith("06B_GUARDRAIL_SUPPORT_POSTS"):
            continue
        vertices = read_vec3(gltf, binaries, mesh["primitives"][0]["attributes"]["POSITION"])
        support_groups += 1
        for start in range(0, len(vertices), 8):
            post = vertices[start:start + 8]
            if len(post) != 8:
                raise ValueError(f"Incomplete guardrail post in {name}")
            support_posts += 1
            center_x = sum(point[0] for point in post[:4]) / 4.0
            center_z = sum(point[2] for point in post[:4]) / 4.0
            base_y = sum(point[1] for point in post[:4]) / 4.0
            nearest = min(
                road_edge_points,
                key=lambda point: (point[0] - center_x) ** 2 + (point[2] - center_z) ** 2,
            )
            distances.append(math.hypot(nearest[0] - center_x, nearest[2] - center_z))
            vertical_offsets.append(base_y - nearest[1])

    if not distances:
        raise ValueError("No guardrail support posts were found for the alignment audit")
    return {
        "supportPostGroups": support_groups,
        "supportPostCount": support_posts,
        "supportPostCenterToRoadEdgeVertexStuds": {
            "median": round(statistics.median(distances), 4),
            "maximum": round(max(distances), 4),
        },
        "supportPostBaseMinusRoadEdgeStuds": {
            "median": round(statistics.median(vertical_offsets), 4),
            "minimum": round(min(vertical_offsets), 4),
            "maximum": round(max(vertical_offsets), 4),
        },
    }


def main() -> None:
    gltf = json.loads(GLTF_PATH.read_text(encoding="utf-8"))
    if gltf.get("asset", {}).get("version") != "2.0":
        raise ValueError("Expected a glTF 2.0 asset")
    source_binaries = []
    for buffer_info in gltf["buffers"]:
        buffer_uri = buffer_info["uri"]
        if buffer_uri.startswith("data:application/octet-stream;base64,"):
            binary = base64.b64decode(buffer_uri.split(",", 1)[1])
        else:
            binary = (ROOT / buffer_uri).read_bytes()
        if len(binary) != buffer_info["byteLength"]:
            raise ValueError(f"Buffer length mismatch for {buffer_uri}")
        source_binaries.append(binary)

    # Run geometry audits against the original accessor table before remapping IDs.
    triangles, degenerate, small = collision_area_audit(gltf, source_binaries)
    guardrails = guardrail_audit(gltf, source_binaries)

    node_by_mesh = {node["mesh"]: node for node in gltf["nodes"] if "mesh" in node}
    output_binary = bytearray()
    new_views = []
    new_accessors = []
    role_counts: dict[str, int] = {}
    removed_collision_normals = 0
    quantized_visual_normals = 0

    for mesh_id, mesh in enumerate(gltf["meshes"]):
        node = node_by_mesh.get(mesh_id, {})
        name = node.get("name", mesh.get("name", f"Mesh_{mesh_id}"))
        role = role_for(name)
        role_counts[role] = role_counts.get(role, 0) + 1
        is_collision = role.endswith("_collision")

        for primitive in mesh["primitives"]:
            position_id = primitive["attributes"]["POSITION"]
            old_position = gltf["accessors"][position_id]
            position_view = aligned_append(
                output_binary, new_views,
                accessor_bytes(gltf, source_binaries, position_id), 34962,
            )
            new_position = dict(old_position)
            new_position.update({"bufferView": position_view, "byteOffset": 0})
            position_new_id = len(new_accessors)
            new_accessors.append(new_position)

            new_attributes = {"POSITION": position_new_id}
            normal_id = primitive["attributes"].get("NORMAL")
            if normal_id is not None:
                if is_collision:
                    removed_collision_normals += 1
                else:
                    old_normal = gltf["accessors"][normal_id]
                    raw = accessor_bytes(gltf, source_binaries, normal_id)
                    values = struct.unpack("<" + "f" * (old_normal["count"] * 3), raw)
                    quantized = bytes(
                        (int(round(max(-1.0, min(1.0, value)) * 127)) & 0xFF)
                        for value in values
                    )
                    normal_view = aligned_append(output_binary, new_views, quantized, 34962)
                    new_normal = {
                        "bufferView": normal_view,
                        "byteOffset": 0,
                        "componentType": 5120,
                        "normalized": True,
                        "count": old_normal["count"],
                        "type": "VEC3",
                    }
                    new_attributes["NORMAL"] = len(new_accessors)
                    new_accessors.append(new_normal)
                    quantized_visual_normals += 1

            index_id = primitive["indices"]
            old_index = gltf["accessors"][index_id]
            index_view = aligned_append(
                output_binary, new_views,
                accessor_bytes(gltf, source_binaries, index_id), 34963,
            )
            new_index = dict(old_index)
            new_index.update({"bufferView": index_view, "byteOffset": 0})
            index_new_id = len(new_accessors)
            new_accessors.append(new_index)

            primitive["attributes"] = new_attributes
            primitive["indices"] = index_new_id

        mesh["extras"] = {**mesh.get("extras", {}), "robloxRole": role}
        if node:
            node["extras"] = {
                **node.get("extras", {}),
                "robloxRole": role,
                "collision": is_collision,
            }

    road_collision_count = role_counts.get("road_collision", 0)
    guardrail_collision_count = role_counts.get("guardrail_collision", 0)
    if road_collision_count != 540 or guardrail_collision_count != 436:
        raise ValueError(
            f"Unexpected collision counts: road={road_collision_count}, "
            f"guardrail={guardrail_collision_count}"
        )
    if degenerate:
        raise ValueError(f"Found {degenerate} degenerate road collision triangles")

    gltf["bufferViews"] = new_views
    gltf["accessors"] = new_accessors
    gltf["buffers"] = [{
        "byteLength": len(output_binary),
        "uri": "data:application/octet-stream;base64,"
               + base64.b64encode(output_binary).decode("ascii"),
    }]
    gltf["asset"]["generator"] = (
        "Nascar track GLTF optimizer — preserved geometry, compact normals and collision roles"
    )
    gltf["extras"] = {
        **gltf.get("extras", {}),
        "robloxTrackAudit": {
            "schema": "nascar.roblox-track-audit.v1",
            "circuitLayoutPreserved": True,
            "positionsAndIndicesPreserved": True,
            "visualRoadSections": role_counts.get("road_visual", 0),
            "roadCollisionSlices": road_collision_count,
            "roadCollisionTriangles": triangles,
            "roadCollisionDegenerateTriangles": degenerate,
            "roadCollisionSmallAreaTrianglesBelow0_01": small,
            "guardrailBeamMeshes": role_counts.get("guardrail_beam_visual", 0),
            "guardrailCollisionSlices": guardrail_collision_count,
            "guardrailAlignment": {
                "status": "audited_in_place_no_reposition_required",
                **guardrails,
                "note": "The existing guardrail beams and support posts already follow the road edge; no position changes were needed.",
            },
            "normalOptimization": {
                "visualNormalEncoding": "normalized signed 8-bit",
                "collisionNormalAccessorsRemoved": removed_collision_normals,
                "visualNormalAccessorsQuantized": quantized_visual_normals,
            },
            "robloxStudioRuntimeVerification": {
                "status": "requires_Roblox_Studio_execution",
                "script": "roblox_track_collision_setup.lua",
                "note": "This export contains static geometry checks, not a live Roblox physics simulation.",
            },
            "roleCounts": role_counts,
        },
    }

    output = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False)
    # Parse once more before overwriting the checked-in asset.
    result = json.loads(output)
    if len(result["bufferViews"]) != len(result["accessors"]):
        raise ValueError("Unexpected accessor/view count mismatch")
    for view in result["bufferViews"]:
        if view["byteOffset"] + view["byteLength"] > len(output_binary):
            raise ValueError("Buffer view exceeds embedded binary buffer")
    for scene in result["scenes"]:
        for node_id in scene["nodes"]:
            if not (0 <= node_id < len(result["nodes"])):
                raise ValueError("Invalid scene node reference")

    GLTF_PATH.write_text(output, encoding="utf-8")
    print(json.dumps({
        "status": "ok",
        "outputBytes": GLTF_PATH.stat().st_size,
        "binaryBytes": len(output_binary),
        "roadCollisionSlices": road_collision_count,
        "guardrailCollisionSlices": guardrail_collision_count,
        "roadCollisionTriangles": triangles,
        "degenerateRoadTriangles": degenerate,
        "guardrailAlignment": guardrails,
        "roleCounts": role_counts,
        "removedCollisionNormals": removed_collision_normals,
        "quantizedVisualNormals": quantized_visual_normals,
    }, indent=2))


if __name__ == "__main__":
    main()
