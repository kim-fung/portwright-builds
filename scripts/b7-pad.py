# For tests only. A virtual Xbox 360 controller (ViGEmBus) presses buttons while AntiMicroX runs with a small profile. Runs with an x64 Python, because the client DLL of vgamepad is x64.
import ctypes, pathlib, subprocess, sys, time
import tkinter as tk
from ctypes import wintypes

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
app, dll, out = sys.argv[1:4]
out = pathlib.Path(out); out.mkdir(parents=True, exist_ok=True)
user32 = ctypes.windll.user32
profile = out / 'test.gamecontroller.amgp'
slot = '<button index="{}"><slots><slot><code>{}</code><mode>{}</mode></slot></slots></button>'
profile.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<gamecontroller configversion="19" appversion="3.6.2"><sdlname>Xbox 360 Controller</sdlname>'
    '<names/><sets><set index="1">' + slot.format(1, '0x4d', 'keyboard') + slot.format(2, '0x4b', 'keyboard') + slot.format(3, '3', 'mousebutton') + '</set></sets></gamecontroller>\n')

class Report(ctypes.Structure):
    _fields_ = [('buttons', ctypes.c_ushort), ('lt', ctypes.c_ubyte), ('rt', ctypes.c_ubyte), ('lx', ctypes.c_short), ('ly', ctypes.c_short), ('rx', ctypes.c_short), ('ry', ctypes.c_short)]

vigem = ctypes.CDLL(dll)
vigem.vigem_alloc.restype = vigem.vigem_target_x360_alloc.restype = ctypes.c_void_p
vigem.vigem_connect.argtypes = [ctypes.c_void_p]
vigem.vigem_target_add.argtypes = [ctypes.c_void_p] * 2
vigem.vigem_target_x360_update.argtypes = [ctypes.c_void_p, ctypes.c_void_p, Report]
client, pad = vigem.vigem_alloc(), vigem.vigem_target_x360_alloc()
for name, code in ('connect', vigem.vigem_connect(client)), ('add', vigem.vigem_target_add(client, pad)):
    print(f'Virtual controller, {name}: {code & 0xffffffff:#x}', flush=True)
    assert code == 0x20000000
time.sleep(5)

# The Arm64 machine starts with a full-screen window about privacy settings
subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, wsl, WindowsTerminal -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore'])
log = out / 'app.log'
p = subprocess.Popen([app, '--no-tray', '--profile', str(profile), '--log-level', 'debug', '--log-file', str(log)])
time.sleep(25)
assert p.poll() is None, f'The app ended with code {p.returncode}'

root = tk.Tk(); root.geometry('500x200+20+420'); root.attributes('-topmost', True)
field = tk.Text(root, font=('Segoe UI', 24)); field.pack(); right = []
field.bind('<Button-3>', lambda e: right.append(1))
def wait(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update(); time.sleep(0.01)
wait(1)
user32.SetCursorPos(200, 520); user32.mouse_event(2, 0, 0, 0, 0); user32.mouse_event(4, 0, 0, 0, 0); field.focus_force()
wait(2)

def press(mask, key):
    """Presses a controller button for 0.3 seconds and says if Windows saw the key go down and up again."""
    user32.GetAsyncKeyState(key)
    before = bool(user32.GetAsyncKeyState(key) & 0x8000)
    vigem.vigem_target_x360_update(client, pad, Report(buttons=mask)); wait(0.3)
    down = bool(user32.GetAsyncKeyState(key) & 0x8000)
    vigem.vigem_target_x360_update(client, pad, Report()); wait(0.5)
    return before, down, bool(user32.GetAsyncKeyState(key) & 0x8000)

results = {}
for name, mask, key in ('A to M', 0x1000, 0x4D), ('B to K', 0x2000, 0x4B), ('X to right mouse button', 0x4000, 2), ('Y, not in the profile', 0x8000, 0x4D):
    results[name] = [press(mask, key) for _ in range(3)]
    print(name, results[name], flush=True)
text = field.get('1.0', 'end').strip()
print(f'Text in the window in front: {text!r}, right clicks: {len(right)}', flush=True)
subprocess.run(['powershell', '-NoProfile', '-Command', f"Add-Type -AssemblyName System.Windows.Forms,System.Drawing; $b=[Windows.Forms.Screen]::PrimaryScreen.Bounds; $i=New-Object Drawing.Bitmap $b.Width,$b.Height; [Drawing.Graphics]::FromImage($i).CopyFromScreen(0,0,0,0,$i.Size); $i.Save('{out.resolve() / 'screen.png'}')"])
assert p.poll() is None, f'The app ended with code {p.returncode}'

root.destroy()
windows = []
@ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
def each(hwnd, _):
    pid = wintypes.DWORD(); user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if pid.value == p.pid and user32.IsWindowVisible(hwnd): windows.append(hwnd)
    return True
user32.EnumWindows(each, 0)
for hwnd in windows: user32.PostMessageW(wintypes.HWND(hwnd), 0x10, 0, 0)
try: print('Closed the window, exit code', p.wait(30))
except subprocess.TimeoutExpired: print('The app still runs 30 seconds after its window was closed'); p.kill()

lines = log.read_text('utf-8', 'replace').splitlines() if log.exists() else []
print('\n'.join(dict.fromkeys(l.strip()[:200] for l in lines if any(x in l for x in ('TLS', 'REST', 'SSL', 'Latest version', 'Update to')))))

good = [(False, True, False)] * 3
ok = all(results[n] == good for n in list(results)[:3]) and results['Y, not in the profile'] == [(False, False, False)] * 3
if len(sys.argv) > 4 and not any('Latest version' in l or 'status code:  403' in l or 'status code: 403' in l for l in lines): print('The update check did not work'); ok = False
print('PASSED' if ok else 'FAILED')
sys.exit(not ok)
