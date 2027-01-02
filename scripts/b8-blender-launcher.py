# For tests only. Uses a built Blender Launcher: reads the list of builds, downloads the first one with the app's own button, starts it with the Launch button, lets it render, and runs the app's self-update.
import ctypes, hashlib, json, os, pathlib, re, struct, subprocess, sys, time, zipfile
from PIL import ImageGrab
from pywinauto import Application, mouse

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
archive, out, update_suffix = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).resolve(), sys.argv[3]
wanted = sys.argv[4]  # the architecture of Blender that the app should offer
out.mkdir(parents=True, exist_ok=True)
home = out / 'app'; library = out / 'library'; library.mkdir(exist_ok=True)
zipfile.ZipFile(archive).extractall(home)
exe = home / 'Blender Launcher.exe'
log_file = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Blender Launcher/blender-launcher.log'
bad = []

def check(name, ok, more=''):
    print(('ok      ' if ok else 'FAILED  ') + name, more, flush=True)
    if not ok: bad.append(name)

def machine(file):
    data = open(file, 'rb').read(4096); pe = struct.unpack_from('<I', data, 60)[0]
    return {0x8664: 'x64', 0xAA64: 'arm64'}[struct.unpack_from('<H', data, pe + 4)[0]]

def clear(): subprocess.run(['powershell', '-Command', 'Get-Process WWAHost, UserOOBEBroker, CloudExperienceHost*, wsl -ErrorAction Ignore | Stop-Process -Force'], capture_output=True)  # windows of a new machine that cover the screen
def log(): return log_file.read_text('utf-8', 'replace') if log_file.exists() else ''
def stop(): subprocess.run(['powershell', '-Command', "Get-Process 'Blender Launcher', 'Blender Launcher Updater', blender -ErrorAction Ignore | Stop-Process -Force"], capture_output=True)  # tasklist and taskkill need WMI, which one test stops
def wait(seconds, test):
    for _ in range(seconds // 3):
        r = test()
        if r: return r
        time.sleep(3)

def window():
    for pid in map(int, subprocess.run(['powershell', '-Command', "(Get-Process 'Blender Launcher' -ErrorAction Ignore).Id"], capture_output=True, text=True).stdout.split()):
        try:
            for w in Application(backend='uia').connect(process=pid).windows():
                if w.descendants(control_type='TabItem'): return w
        except Exception as e: print('Window not ready:', repr(e)[:120], flush=True)

def picture(w, name):
    clear()
    try:
        h = w.handle; ctypes.windll.user32.SetWindowPos(h, -1, 40, 40, 1000, 640, 0x40); time.sleep(2); ImageGrab.grab().save(out / f'{name}.png')
    except Exception as e: print('No picture:', repr(e)[:120])

# Qt does not describe the rows of a list to other programs, so the green Download and Launch buttons are found by their colour
def green_buttons(w):
    r = w.rectangle(); shot = ImageGrab.grab().convert('RGB'); found = []; start = None
    for y in range(r.top + 90, min(r.bottom - 40, shot.height)):
        red, green, blue = shot.getpixel((r.left + 40, y))
        is_green = green > red + 30 and green > blue + 30
        if is_green and start is None: start = y
        if not is_green and start is not None:
            if y - start > 15: found.append((r.left + 80, (start + y) // 2))
            start = None
    return found
def tab(w, text): next(t for t in w.descendants(control_type='TabItem') if t.window_text() == text).select(); time.sleep(2)

probe = out / 'probe.py'; result = out / 'result.json'
probe.write_text(f'''import bpy, json, sysconfig, time
s = bpy.context.scene
s.render.engine = 'CYCLES'; s.cycles.device = 'CPU'; s.cycles.samples = 8; s.render.resolution_x = 320; s.render.resolution_y = 180
s.render.filepath = r"{out / 'render.png'}"
t = time.time(); bpy.ops.render.render(write_still=True)
json.dump(dict(blender=bpy.app.version_string, python=sysconfig.get_platform(), seconds=round(time.time() - t, 1)), open(r"{result}", "w"))
''', 'utf-8')
(home / 'Blender Launcher.ini').write_text(f'''[General]
library_folder={library.as_posix()}
first_time_setup_seen=true
minimum_blender_stable_version=4.2
blender_startup_arguments=--background --python {probe.as_posix()}
show_tray_icon=false
''', 'utf-8')
print('Blender Launcher.exe is', machine(exe))
stop(); clear(); subprocess.Popen([str(exe), '-debug'], cwd=home)
w = wait(90, window)
check('The window opens', bool(w))
if not w: picture(w, 'no-window'); print(log()[-3000:]); sys.exit(1)
tab(w, 'Downloads')
done = wait(240, lambda: 'Patch notes collected' in log())
check('The list of builds is complete', bool(done))
time.sleep(5); w = window()
skipped = re.findall(r'Skipping (\S+) as', log())
print('Left out:', len(skipped), 'with arm64 in the name:', sum('arm64' in s for s in skipped), '| examples:', [s.rsplit('/', 1)[-1] for s in skipped[:3] + skipped[-3:]])
if wanted != 'any':
    check(f'Only builds for {wanted} are offered', len(skipped) > 20 and all(('arm64' in s) == (wanted == 'x64') for s in skipped))
picture(w, '1-downloads')
offers = wait(90, lambda: green_buttons(w)) or []
print('Download buttons in sight:', len(offers))
check('Builds are offered', len(offers) > 0)
if offers:
    mouse.click(coords=offers[0])
    ready = wait(900, lambda: [p for p in library.glob('*/*/.blinfo')])
    names = [p.parent.name for p in ready or []]
    check('The build is downloaded and unpacked', bool(ready), str(names))
    for line in log().splitlines():
        if re.search(r'Response status|Response headers|error|Traceback', line, re.I): print('   log:', line[:260])
    if ready:
        blender = ready[0].parent / 'blender.exe'
        check(f'blender.exe is {wanted}', wanted in ('any', machine(blender)), machine(blender))
        time.sleep(4); w = window(); tab(w, 'Library'); picture(w, '2-library')
        launch = wait(60, lambda: green_buttons(w))
        check('The library has a Launch button', bool(launch))
        if launch: mouse.click(coords=launch[0])
        check('Blender starts from the app and renders', bool(wait(240, result.exists)), result.read_text() if result.exists() else '')
stop(); time.sleep(3)
if (home / 'Blender Launcher.exe').exists() and update_suffix != 'none':
    before = hashlib.sha256(exe.read_bytes()).hexdigest(); mark = len(log())
    subprocess.Popen([str(exe), '-debug', 'update'], cwd=home)
    wait(150, lambda: hashlib.sha256(exe.read_bytes()).hexdigest() != before if exe.exists() else False) or print('The EXE did not change')
    time.sleep(10)
    clear(); time.sleep(2); ImageGrab.grab().save(out / '3-update.png')
    new = log()[mark:] if len(log()) >= mark else log()
    for line in new.splitlines(): print('   update log:', line[:300])
    print('EXE after the update:', machine(exe) if exe.exists() else 'missing', 'changed' if exe.exists() and hashlib.sha256(exe.read_bytes()).hexdigest() != before else 'unchanged')
    stop()
print('Problems:', bad); sys.exit(bool(bad))
