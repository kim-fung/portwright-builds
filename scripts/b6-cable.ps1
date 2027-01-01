# For tests only: GitHub's Windows machines have no sound device. This adds VB-CABLE, a virtual one: what an app plays on it can be recorded from it.
$ErrorActionPreference = 'Stop'
$folder = Join-Path $env:RUNNER_TEMP 'cable'
Invoke-WebRequest https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack45.zip -OutFile "$folder.zip"
if ((Get-FileHash "$folder.zip").Hash -ne 'B950E39F01AF1D04EA623C8F6D8EB9B6EA5C477C637295FABF20631C85116BFB') { throw 'Wrong checksum' }
Expand-Archive "$folder.zip" $folder
Add-Type @'
using System; using System.ComponentModel; using System.Runtime.InteropServices; using System.Text;
public static class RootDevice {
  [StructLayout(LayoutKind.Sequential)] struct Info { public int Size; public Guid Class; public int Instance; public IntPtr Reserved; }
  [DllImport("setupapi.dll", SetLastError = true)] static extern IntPtr SetupDiCreateDeviceInfoList(ref Guid kind, IntPtr window);
  [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiCreateDeviceInfoW(IntPtr set, string name, ref Guid kind, string text, IntPtr window, int flags, ref Info info);
  [DllImport("setupapi.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool SetupDiSetDeviceRegistryPropertyW(IntPtr set, ref Info info, int property, byte[] data, int size);
  [DllImport("setupapi.dll", SetLastError = true)] static extern bool SetupDiCallClassInstaller(int function, IntPtr set, ref Info info);
  [DllImport("newdev.dll", SetLastError = true, CharSet = CharSet.Unicode)] static extern bool UpdateDriverForPlugAndPlayDevicesW(IntPtr window, string id, string inf, int flags, out bool restart);
  static void Check(bool ok) { if (!ok) throw new Win32Exception(Marshal.GetLastWin32Error()); }
  public static bool Add(string id, string inf) {
    var media = new Guid("4d36e96c-e325-11ce-bfc1-08002be10318");
    var set = SetupDiCreateDeviceInfoList(ref media, IntPtr.Zero);
    var info = new Info(); info.Size = Marshal.SizeOf(typeof(Info));
    Check(SetupDiCreateDeviceInfoW(set, "MEDIA", ref media, null, IntPtr.Zero, 1, ref info));
    var data = Encoding.Unicode.GetBytes(id + "\0\0");
    Check(SetupDiSetDeviceRegistryPropertyW(set, ref info, 1, data, data.Length));
    Check(SetupDiCallClassInstaller(0x19, set, ref info));
    bool restart; Check(UpdateDriverForPlugAndPlayDevicesW(IntPtr.Zero, id, inf, 1, out restart));
    return restart;
  }
}
'@
"Restart wanted: $([RootDevice]::Add('VBAudioVACWDM', (Get-Item "$folder\vbMmeCable64_win10.inf").FullName))"
# Desktop programs may use the microphone
foreach ($hive in 'HKLM:', 'HKCU:') { foreach ($key in 'microphone', 'microphone\NonPackaged') { $path = "$hive\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\$key"; New-Item $path -Force | Out-Null; Set-ItemProperty $path Value Allow } }
Set-Service Audiosrv -StartupType Automatic
Start-Service AudioEndpointBuilder, Audiosrv
Start-Sleep 5
Get-CimInstance Win32_SoundDevice | Format-Table Name, Status
Get-PnpDevice -Class AudioEndpoint -ErrorAction Ignore | Format-Table FriendlyName, Status
python -m pip install -q --only-binary :all: sounddevice==0.5.6 numpy==2.3.0
if ($LASTEXITCODE) { throw 'pip failed' }
python -c "import sounddevice as s; print(s.query_devices())"
exit $LASTEXITCODE
