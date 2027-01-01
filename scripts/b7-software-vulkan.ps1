# Puts Mesa's software Vulkan (lavapipe) and, if it's missing, the Vulkan loader on GitHub's machine, which has no graphics driver. Only for tests.
param([string]$Arch)
$ErrorActionPreference = 'Stop'
$files = @{
  arm64 = '11616b27c55511e164a4d528a47951005732a18020f24eac7555d6f1b6ced33d', 'warm', 'ARM64', '9bac3ce4cee2c0e2b867dcd801601eb33e21e1db1926dd7013fb7ec2d5880d3a'
  x64 = '84cc781ee8dffac2caa06d8df2df259db88c4bd23e71d93b8b5af55ecff3954a', 'windows', 'X64', 'c6da9e9a9cd77302e93fa4d1c5e1bbe7587abad80108d5dbebebe0d9ee9dd82f'
}[$Arch]
function Get-Checked($url, $file, $hash) {
  Invoke-WebRequest $url -OutFile $file
  if ((Get-FileHash $file).Hash -ne $hash) { throw "Wrong checksum for $file : $((Get-FileHash $file).Hash)" }
}
New-Item -ItemType Directory C:\vulkan -Force | Out-Null
Get-Checked "https://github.com/mmozeiko/build-mesa/releases/download/26.3.3/mesa-lavapipe-$Arch-26.3.3.7z" C:\vulkan\mesa.7z $files[0]
7z x C:\vulkan\mesa.7z -oC:\vulkan -y | Out-Null
$json = (Get-Item C:\vulkan\lvp_icd*.json).FullName; Get-Content $json
# The loader doesn't read VK_DRIVER_FILES for an administrator, so the driver goes into the registry.
New-Item HKLM:\SOFTWARE\Khronos\Vulkan\Drivers -Force | Out-Null
New-ItemProperty HKLM:\SOFTWARE\Khronos\Vulkan\Drivers -Name $json -Value 0 -PropertyType DWord -Force | Out-Null
"Loader already here: $(Test-Path C:\Windows\System32\vulkan-1.dll)"
Get-Checked "https://sdk.lunarg.com/sdk/download/1.4.370.0/$($files[1])/VulkanRT-$($files[2])-1.4.370.0-Components.zip" C:\vulkan\rt.zip $files[3]
Expand-Archive C:\vulkan\rt.zip C:\vulkan\rt -Force
$dll = (Get-ChildItem C:\vulkan\rt -Recurse -Filter vulkan-1.dll | Where-Object FullName -NotMatch 'x86')[0].FullName
if (!(Test-Path C:\Windows\System32\vulkan-1.dll)) { Copy-Item $dll C:\Windows\System32 }
& (Get-ChildItem C:\vulkan\rt -Recurse -Filter vulkaninfo.exe | Where-Object FullName -NotMatch 'x86')[0].FullName --summary