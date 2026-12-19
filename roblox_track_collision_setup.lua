-- Run in Roblox Studio's Command Bar after importing objforerepair_zfix_v3.gltf.
-- Keep "Merge Meshes" OFF in the Importer.
-- Rename the imported root Model to "KartTrack" before running this setup.

local track = workspace:FindFirstChild("KartTrack")
assert(track and track:IsA("Model"), 'Could not find workspace.KartTrack. Rename the imported root Model to "KartTrack" first.')

local function has(text, fragment)
    return string.find(text, fragment, 1, true) ~= nil
end

local updated = 0
for _, instance in ipairs(track:GetDescendants()) do
    if instance:IsA("MeshPart") then
        local labels = instance.Name .. " " .. (instance.Parent and instance.Parent.Name or "")
        instance.Anchored = true

        local isRoadCollider = has(labels, "COLLISION_ROAD_SECTION_")
        local isBarrier = has(labels, "06_GUARDRAIL_BEAM")
            or has(labels, "06B_GUARDRAIL_SUPPORT_POSTS")
            or has(labels, "08_CATCH")
            or has(labels, "09_TYRE")
            or has(labels, "05_JUMP")
            or has(labels, "11_JUMP")

        if isRoadCollider then
            instance.CanCollide = true
            instance.CanTouch = false
            instance.Transparency = 1
            instance.CastShadow = false
        elseif isBarrier then
            instance.CanCollide = true
        else
            instance.CanCollide = false
        end

        updated += 1
    end
end

print(("KartTrack collision setup complete. Updated %d MeshParts."):format(updated))
