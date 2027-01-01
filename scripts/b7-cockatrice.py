# For tests only. Uses an installed Cockatrice with a small made-up card list: opens and changes a deck, starts a local game with it, logs in to its own local server, checks for updates and crashes on purpose to test the crash reporter.
import ctypes, os, pathlib, re, subprocess, sys, time
from PIL import ImageGrab
from pywinauto import Application, keyboard

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
exe, out, want_update = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]).resolve(), sys.argv[3]
out.mkdir(parents=True, exist_ok=True)
data = pathlib.Path(os.environ['LOCALAPPDATA']) / 'Cockatrice/Cockatrice'
settings = data / 'settings'
log_file = settings / 'logs/cockatrice.log'
env = {k: v for k, v in os.environ.items() if k != 'QT_LOGGING_CONF'} | {'COCKATRICE_SENTRY_DSN': 'http://test@127.0.0.1:9/1'}
bad = []

def check(name, ok, more=''):
    print(('ok      ' if ok else 'FAILED  ') + name, more, flush=True)
    if not ok: bad.append(name)

def press(*keys):
    """Presses the keys together, as virtual key codes"""
    for k in keys: ctypes.windll.user32.keybd_event(k, ctypes.windll.user32.MapVirtualKeyW(k, 0), 0, 0); time.sleep(0.05)
    for k in reversed(keys): ctypes.windll.user32.keybd_event(k, ctypes.windll.user32.MapVirtualKeyW(k, 0), 2, 0); time.sleep(0.05)
ENTER, CTRL, ALT, S, D, Y = 13, 17, 18, 83, 68, 89

def log(): return log_file.read_text('utf-8', 'replace') if log_file.exists() else ''

def start(*args, seconds=25):
    global before
    before = len(log()); tidy()
    p = subprocess.Popen([str(exe), *map(str, args)], env=env, cwd=exe.parent)
    time.sleep(seconds)
    assert p.poll() is None, f'Cockatrice ended with code {p.returncode}'
    return p

def main(p):
    for n in range(6):
        try: w = Application(backend='uia').connect(process=p.pid).top_window(); w.set_focus(); w.descendants(control_type='TabItem'); return w
        except Exception as e: print('Window not ready:', repr(e)[:150], flush=True); time.sleep(5)
    raise SystemExit('No window')

def tidy():
    """The Arm64 machine starts with a full-screen window about privacy settings"""
    # Not on windows-2025: ending WindowsTerminal shuts that machine down
    if os.environ.get('RUNNER_ARCH') == 'ARM64': subprocess.run(['powershell', '-NoProfile', '-Command', 'Get-Process StartMenuExperienceHost, WWAHost, UserOOBEBroker, WebExperienceHostApp, CloudExperienceHost*, wsl, WindowsTerminal -ErrorAction Ignore | Stop-Process -Force -ErrorAction Ignore'])

def picture(name): tidy(); time.sleep(1); ImageGrab.grab().save(out / f'{name}.png')

def dialogs(p):
    """Answers the message boxes of the first start with OK"""
    for _ in range(3):
        for w in Application(backend='uia').connect(process=p.pid).windows():
            for b in w.descendants(control_type='Button'):
                if b.window_text() == 'OK' and b.is_visible():
                    print('Closing:', [t.window_text()[:90] for t in b.parent().descendants(control_type='Text')][:2], flush=True)
                    b.invoke(); time.sleep(2); break

def close(p, name):
    subprocess.run(['taskkill', '/pid', str(p.pid)], capture_output=True)
    for _ in range(4):
        try: code = p.wait(5); break
        except subprocess.TimeoutExpired:
            code = 'still open'; picture(name + '-closing'); press(ALT, Y)
    check(f'{name}: closes', code == 0, code)
    if code == 'still open': p.kill(); p.wait()

def ini(name, group, **values):
    f = settings / name
    s = f.read_text('utf-8') if f.exists() else ''
    if f'[{group}]' not in s: s += f'\n[{group}]\n'
    for k, v in values.items():
        k = k.replace('__', '\\')
        s = re.sub(rf'(?m)^{re.escape(k)}=.*\n?', '', s)
        s = s.replace(f'[{group}]\n', f'[{group}]\n{k}={v}\n')
    if f.exists(): f.chmod(0o666)
    f.write_text(s, 'utf-8')

# The first start, as a new user sees it
p = start(); picture('1-first-start'); p.kill(); p.wait()
print((settings / 'network.ini').read_text('utf-8'))

card = '<card><name>{0}</name><text>{1}</text><prop><layout>normal</layout><side>front</side><type>{2}</type><maintype>{3}</maintype><manacost>{4}</manacost><cmc>{5}</cmc><colors>{6}</colors>{7}</prop><set rarity="common">TST</set><tablerow>{8}</tablerow></card>'
(data / 'cards.xml').write_text('<?xml version="1.0" encoding="UTF-8"?>\n<cockatrice_carddatabase version="4"><sets><set><name>TST</name><longname>Test set</longname><settype>Custom</settype><releasedate>2026-01-01</releasedate></set></sets><cards>'
    + card.format('Test Forest', 'Tap: add one green.', 'Basic Land', 'Land', '', 0, '', '', 0)
    + card.format('Test Bear', 'A made-up bear.', 'Creature - Bear', 'Creature', '1G', 2, 'G', '<pt>2/2</pt>', 2)
    + card.format('Test Dragon', 'Flying, made up.', 'Creature - Dragon', 'Creature', '4RR', 6, 'R', '<pt>5/5</pt>', 2)
    + '</cards></cockatrice_carddatabase>\n', 'utf-8')
deck = out / 'test.cod'
deck.write_text('<?xml version="1.0" encoding="UTF-8"?>\n<cockatrice_deck version="1"><deckname>Test deck</deckname><comments></comments><zone name="main"><card number="24" name="Test Forest"/><card number="36" name="Test Bear"/></zone></cockatrice_deck>\n', 'utf-8')
ini('personal.ini', 'personal', crashReportingMode='2')
ini('personal.ini', 'tipOfDay', showTips='false')
ini('deck_editor.ini', 'deckeditor', defaultDeckEditorType='0')
ini('updates.ini', 'updates', startupUpdateCheck='true', cardUpdateCheckInterval='9999', startupCardUpdateCheckPromptForUpdate='false')

# A deck: open it, add a card with the search field, save it
p = start(); dialogs(p); picture('2-with-cards'); close(p, 'with cards')
p = start(deck, seconds=40); dialogs(p); w = main(p); picture('2-deck')
new = log()[before:]
update = re.findall(r'Got reply from release server.*?url=\s*"([^"]*)"', new)
check('update check', len(update) > 0 and (want_update in update[0] if want_update else update[0] == ''), update)
if want_update == '': check('no x64 file is offered', 'Best compatible asset' not in new)
search = [e for e in w.descendants(control_type='Edit') if e.element_info.automation_id.endswith('searchEdit')]
print([(e.element_info.automation_id, e.is_visible()) for e in search])
if search:
    search = [e for e in search if e.is_visible()] or search
    search[0].set_focus(); search[0].click_input(); keyboard.send_keys('Dragon'); time.sleep(3)
    # A window of the machine itself can take the keyboard, so try again when a key didn't arrive
    changed = lambda: any(t.window_text().startswith('* Deck') for t in w.descendants(control_type='TabItem'))
    for n in range(4):
        press(ENTER) if n else keyboard.send_keys('{ENTER}'); time.sleep(3)
        print(f'Enter {n + 1}: deck changed: {changed()}', flush=True)
        if changed(): break
        tidy(); w.set_focus(); search[0].click_input(); time.sleep(1)
    picture('3-deck-changed')
    for n in range(4):
        press(CTRL, S); time.sleep(5)
        if not changed(): break
        tidy(); w.set_focus(); search[0].click_input(); time.sleep(1)
picture('4-deck-saved')
saved = deck.read_text('utf-8'); print(saved)
check('deck: 24, 36 and the new card are in the saved file', all(re.search(rf'<card[^>]*{n}[^>]*{c}|<card[^>]*{c}[^>]*{n}', saved) for n, c in (('"24"', 'Test Forest'), ('"36"', 'Test Bear'), ('"1"', 'Test Dragon'))))
close(p, 'deck')

# A local game with that deck
ini('debug.ini', 'localgame', onStartup='true', playerCount='1', **{'deck__Player%201': str(deck).replace('\\', '/')})
p = start(seconds=30); dialogs(p); picture('5-game')
before_cards = ImageGrab.grab()
# Windows can't describe the table to the test (the same with x64), so use the mouse, the keyboard and the picture
u = ctypes.windll.user32
u.SetCursorPos(560, 300); u.mouse_event(2, 0, 0, 0, 0); u.mouse_event(4, 0, 0, 0, 0); time.sleep(1)
press(CTRL, D); time.sleep(2); press(CTRL, D); time.sleep(3); picture('6-game-two-cards')
hand = (230, 552, 730, 655)
colors = [len(i.crop(hand).convert('RGB').getcolors(60000) or []) for i in (before_cards, ImageGrab.grab())]
check('game: two cards came into the hand', colors[1] > colors[0] + 20, f'colors in the hand area before and after: {colors}')
close(p, 'game')
ini('debug.ini', 'localgame', onStartup='false')

# Its own server, and the app logs in to it
subprocess.run(['netsh', 'advfirewall', 'firewall', 'add', 'rule', 'name=servatrice', 'dir=in', 'action=allow', f'program={exe.parent / "servatrice.exe"}'])
server_log = open(out / 'servatrice.log', 'w')
s = subprocess.Popen([str(exe.parent / 'servatrice.exe'), '--config', str(pathlib.Path(sys.argv[4]).resolve()), '--log-to-console'], stdout=server_log, stderr=subprocess.STDOUT, cwd=out)
time.sleep(10); check('server runs', s.poll() is None, s.poll())
p = start('--connect', 'tester1:secret@127.0.0.1:4747'); picture('7-connected')
text = (out / 'servatrice.log').read_text('utf-8', 'replace'); print(text[-3000:])
check('server knows the user', 'tester1' in text)
close(p, 'connected'); s.kill()

# Crash on purpose: a thread in the app that starts at an address without code
ini('personal.ini', 'personal', crashReportingMode='0')
p = start(seconds=20)
check('crash reporter is on', 'crash reporting armed' in log()[before:])
k = ctypes.WinDLL('kernel32', use_last_error=True)
k.OpenProcess.restype = k.CreateRemoteThread.restype = ctypes.c_void_p
k.CreateRemoteThread.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
t = k.CreateRemoteThread(k.OpenProcess(0x1F0FFF, False, p.pid), None, 0, 0x1000, None, 0, None)
print('Thread', t, ctypes.get_last_error())
try: code = p.wait(60)
except subprocess.TimeoutExpired: code = None; p.kill()
files = [(str(f.relative_to(settings)), f.stat().st_size) for f in (settings / 'sentry').rglob('*') if f.is_file()]
check('crash is saved', code not in (None, 0) and any(size > 10000 for _, size in files), (code and hex(code & 0xffffffff), files))
p = start(seconds=20); picture('8-after-crash'); p.kill()

# The other program in the package
o = subprocess.Popen([str(exe.parent / 'oracle.exe')]); time.sleep(20); picture('9-oracle')
check('oracle runs', o.poll() is None, o.poll()); o.kill()

for f in settings.rglob('*'):
    if f.is_file() and f.suffix in ('.ini', '.log'): (out / f.name).write_bytes(f.read_bytes())
print('PASSED' if not bad else f'FAILED: {bad}')
sys.exit(bool(bad))
