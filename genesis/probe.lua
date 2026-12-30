-- Read-only snapshot, only for the authorized local Studio test.
local p=game.Players.LocalPlayer
local m=p and p.Character
local h=m and m:FindFirstChildOfClass("Humanoid")
local root=m and m:FindFirstChild("HumanoidRootPart")
local cam=workspace.CurrentCamera
if not root or not h or not cam or game.GameId~=0 or game.PlaceId~=0 then return "WAIT" end
local pg=p:FindFirstChildOfClass("PlayerGui")
local function active(path)
 local x=pg
 for n in path:gmatch("[^.]+") do
  x=x and x:FindFirstChild(n)
  if not x or x:IsA("ScreenGui") and not x.Enabled or x:IsA("GuiObject") and not x.Visible then return false end
 end
 return x:IsA("GuiButton") and x.Active and x.AbsoluteSize.X>0
end
local v=root.Position
local stages={}
local f=workspace.MorroRP_World.City.Festival
for i=1,64 do
 local marker=f:FindFirstChild("Alvo"..i)
 if not marker then break end
 local q=marker.Position
 stages[i]={q.X,q.Y,q.Z}
end
local ray=RaycastParams.new()
ray.FilterDescendantsInstances={m}
ray.RespectCanCollide=true
local floor={}
local race=p:GetAttribute("Corrida")==true
local V=Vector3.new
local function sample(direction)
 local rows={}
 local sideways=direction:Cross(V(0,1,0))
 for i=0,76 do
  local at=v+direction*i*.25
  local first=nil
  for _,offset in {0,-.55,.55} do
   local hit=workspace:Raycast(at+V(0,14,0)+sideways*offset,V(0,-27,0),ray)
   if not hit or (first and math.abs(first-hit.Position.Y)>.7) then first=false break end
   first=hit.Position.Y
  end
  rows[i+1]=first and math.round(first*100)/100 or false
 end
 return rows
end
if race then
 for key,dir in {W=V(0,0,-1),S=V(0,0,1),D=V(1,0,0),A=V(-1,0,0)} do floor[key]=sample(dir) end
end
local texts={}
local hud=pg and pg:FindFirstChild("FestivalHUD")
local result=hud and hud:FindFirstChild("Resultado")
if result and result.Visible then
 for _,obj in result:GetDescendants() do if obj:IsA("TextLabel") then table.insert(texts,obj.Text) end end
end
return "GENESIS:"..game.HttpService:JSONEncode({
 x=v.X,y=v.Y,z=v.Z,goals=stages,floor=floor,ground=h.FloorMaterial~=Enum.Material.Air,
 safe=h.Health>0 and h.SeatPart==nil and game:GetService("UserInputService"):GetFocusedTextBox()==nil,
 camera=cam.CameraType.Name,dx=cam.CFrame.LookVector.X,dz=cam.CFrame.LookVector.Z,
 speed=h.WalkSpeed,gravity=workspace.Gravity,impulse=h.UseJumpPower and h.JumpPower or math.sqrt(2*workspace.Gravity*h.JumpHeight),
 ready=p:GetAttribute("MorroProfileReady")==true,customized=p:GetAttribute("MorroCustomized")==true,
 menu=active("MorroOnboarding.BoasVindas.Correr"),racing=race,
 visible=active("FestivalHUD.Resultado.DeNovo"),texts=texts,job=p:GetAttribute("MorroJob") or "",
 progress=p:GetAttribute("PipasNaVolta"),started=p:GetAttribute("InicioVolta"),
 kites=p:GetAttribute("MorroProfile_kites"),best=p:GetAttribute("MorroProfile_bestRun"),
 cash=p:GetAttribute("MorroProfile_cash"),pendant=p:GetAttribute("MorroProfile_pendant")})
