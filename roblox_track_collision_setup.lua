
local Selection = game:GetService("Selection")
local Workspace = game:GetService("Workspace")
local ChangeHistoryService = game:GetService("ChangeHistoryService")

local ASPHALT = PhysicalProperties.new(1, 0.85, 0, 1, 1)  
local RAIL    = PhysicalProperties.new(1, 0.30, 0.15, 1, 1)
local RUBBER  = PhysicalProperties.new(1, 0.90, 0.10, 1, 1)

local HULL, BOX = Enum.CollisionFidelity.Hull, Enum.CollisionFidelity.Box
local PRECISE = Enum.CollisionFidelity.PreciseConvexDecomposition


local RULES = {
	{ "COLLISION_ROAD_",       { collide = true,  fidelity = PRECISE, hidden = true, phys = ASPHALT } },
	{ "COLLISION_GUARDRAIL_",  { collide = true,  fidelity = HULL, hidden = true, phys = RAIL } },
	{ "01_ROAD_DECK",          { visual = true, material = Enum.Material.Asphalt, color = Color3.fromRGB(56, 56, 60) } },
	{ "02_EDGE_LINE",          { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(245, 245, 245) } },
	{ "03A_RED_CURB",          { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(200, 30, 30) } },
	{ "03B_WHITE_CURB",        { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(245, 245, 245) } },
	{ "04_DASH",               { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(245, 245, 245) } },
	{ "05_JUMP_APPROACH",      { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(245, 200, 30) } },
	{ "06B_",                  { visual = true, material = Enum.Material.Metal, color = Color3.fromRGB(150, 150, 155) } },
	{ "06_",                   { visual = true, material = Enum.Material.Metal, color = Color3.fromRGB(190, 190, 195) } },
	{ "07_",                   { visual = true, material = Enum.Material.Metal, color = Color3.fromRGB(120, 120, 125) } },
	{ "08_",                   { visual = true, material = Enum.Material.Metal, color = Color3.fromRGB(120, 120, 125) } },
	{ "09_",                   { collide = true,  fidelity = HULL, material = Enum.Material.Rubber, color = Color3.fromRGB(25, 25, 25), phys = RUBBER } },
	{ "11_",                   { collide = true,  fidelity = BOX,  material = Enum.Material.Concrete, color = Color3.fromRGB(150, 150, 150) } },
	{ "12_GROUND",             { collide = true,  fidelity = BOX,  material = Enum.Material.Grass, color = Color3.fromRGB(70, 120, 60) } },
	{ "90_START_FINISH",       { visual = true, material = Enum.Material.SmoothPlastic, color = Color3.fromRGB(240, 240, 240) } },
	{ "90_PRESERVED",          { collide = true,  fidelity = BOX,  material = Enum.Material.Concrete, color = Color3.fromRGB(170, 170, 170) } },
}

local function findRoot(): Instance?
	local sel = Selection:Get()
	if #sel == 1 then return sel[1] end
	return Workspace:FindFirstChild("KartTrack", true)
end

local root = findRoot()
if not root then
	warn("Select the imported track model first (or name it KartTrack).")
	return
end

local recording = ChangeHistoryService:TryBeginRecording("Track physics setup")
local counts, unmatched = {}, 0
local collisionParts = 0

for _, inst in ipairs(root:GetDescendants()) do
	if inst:IsA("MeshPart") then
		local rule
		for _, r in ipairs(RULES) do
			if string.sub(inst.Name, 1, #r[1]) == r[1] then rule = r[2]; counts[r[1]] = (counts[r[1]] or 0) + 1; break end
		end
		if rule then
			if rule.collide then collisionParts += 1 end
			inst.Anchored = true
			inst.CanTouch = false
			inst.Massless = true
			if rule.visual then
				inst.CanCollide = false
				inst.CanQuery = false          -- raycast suspensions only ever see the collision pieces
				inst.CastShadow = false
			else
				inst.CanCollide = rule.collide == true
				inst.CanQuery = true
				pcall(function() inst.CollisionFidelity = rule.fidelity end)
			end
			if rule.hidden then inst.Transparency = 1; inst.CastShadow = false end
			if rule.material then inst.Material = rule.material end
			if rule.color then inst.Color = rule.color end
			if rule.phys then inst.CustomPhysicalProperties = rule.phys end
		else
			unmatched += 1
		end
	end
end

if recording then ChangeHistoryService:FinishRecording(recording, Enum.FinishRecordingOperation.Commit) end

print("---- track physics setup ----")
for _, r in ipairs(RULES) do print(string.format("%-24s %d", r[1], counts[r[1]] or 0)) end
print("collision MeshParts:", collisionParts)
print("unmatched MeshParts:", unmatched)
if (counts["COLLISION_ROAD_"] or 0) ~= 540 then warn("Expected 540 COLLISION_ROAD_ pieces - did the whole file import?") end
if (counts["COLLISION_GUARDRAIL_"] or 0) ~= 436 then warn("Expected 436 COLLISION_GUARDRAIL_ pieces - did the whole file import?") end
if unmatched > 0 then warn("Some MeshParts did not match a RULES prefix; inspect their names before racing.") end

-- Independent post-configuration audit. This runs in Roblox Studio against the
-- imported MeshParts and reports actual properties after the setup pass.
local audit = {
	roadCollision = 0,
	guardrailCollision = 0,
	roadFailures = 0,
	guardrailFailures = 0,
	visualMeshes = 0,
	visualFailures = 0,
}

for _, inst in ipairs(root:GetDescendants()) do
	if inst:IsA("MeshPart") then
		local name = inst.Name
		if string.sub(name, 1, #"COLLISION_ROAD_") == "COLLISION_ROAD_" then
			audit.roadCollision += 1
			if not inst.CanCollide or not inst.CanQuery or not inst.Anchored
				or inst.Transparency < 0.999 or inst.CollisionFidelity ~= PRECISE then
				audit.roadFailures += 1
			end
		elseif string.sub(name, 1, #"COLLISION_GUARDRAIL_") == "COLLISION_GUARDRAIL_" then
			audit.guardrailCollision += 1
			if not inst.CanCollide or not inst.CanQuery or not inst.Anchored
				or inst.Transparency < 0.999 or inst.CollisionFidelity ~= HULL then
				audit.guardrailFailures += 1
			end
		elseif string.sub(name, 1, #"01_ROAD_DECK") == "01_ROAD_DECK"
			or string.sub(name, 1, #"02_EDGE_LINE") == "02_EDGE_LINE"
			or string.sub(name, 1, #"03A_RED_CURB") == "03A_RED_CURB"
			or string.sub(name, 1, #"03B_WHITE_CURB") == "03B_WHITE_CURB"
			or string.sub(name, 1, #"04_DASH") == "04_DASH"
			or string.sub(name, 1, #"05_JUMP_APPROACH") == "05_JUMP_APPROACH"
			or string.sub(name, 1, #"06B_") == "06B_"
			or string.sub(name, 1, #"06_") == "06_"
			or string.sub(name, 1, #"07_") == "07_"
			or string.sub(name, 1, #"08_") == "08_"
			or string.sub(name, 1, #"90_START_FINISH") == "90_START_FINISH" then
			audit.visualMeshes += 1
			if inst.CanCollide or inst.CanQuery or not inst.Anchored then
				audit.visualFailures += 1
			end
		end
	end
end

print(string.format("ROAD COLLISION: %d/540; failures: %d", audit.roadCollision, audit.roadFailures))
print(string.format("GUARDRAIL COLLISION: %d/436; failures: %d", audit.guardrailCollision, audit.guardrailFailures))
print(string.format("VISUAL MESHES: %d; failures: %d", audit.visualMeshes, audit.visualFailures))

if audit.roadCollision ~= 540 or audit.roadFailures > 0 then
	warn("ROAD COLLISION AUDIT FAILED. Do not treat the road colliders as verified.")
end
if audit.guardrailCollision ~= 436 or audit.guardrailFailures > 0 then
	warn("GUARDRAIL COLLISION AUDIT FAILED. Do not treat the guardrail colliders as verified.")
end
if audit.visualFailures > 0 then
	warn("VISUAL MESH AUDIT FAILED. Some visual objects are still collidable/queryable or unanchored.")
end

