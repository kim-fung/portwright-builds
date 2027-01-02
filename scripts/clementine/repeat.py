# For tests only. Lets Clementine play short files many times and counts how often it ends with an error. Shows where it stopped, from the crash files that it writes.
import collections, os, pathlib, shutil, subprocess, sys, time

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
exe, music, times = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), int(sys.argv[3])
symbols = sys.argv[4] if len(sys.argv) > 4 else ''
# A made-up address for crash reports, so that nothing is sent
env = os.environ | {'HTTPS_PROXY': 'http://127.0.0.1:9', 'HTTP_PROXY': 'http://127.0.0.1:9'}
codes = collections.defaultdict(collections.Counter)
start = time.time()
keep = pathlib.Path('dumps').resolve(); keep.mkdir(exist_ok=True)
places = [pathlib.Path(os.environ[b]) for b in ('LOCALAPPDATA', 'APPDATA', 'TEMP')] + [pathlib.Path.home() / '.config']
busy = []
for n in range(times):
    # Every second round with busy processors, which changes the timing
    if n % 2: busy = [subprocess.Popen([sys.executable, '-c', 'while True: pass']) for _ in range(os.cpu_count())]
    else:
        for b in busy: b.kill()
        busy = []
    for f in sorted(music.iterdir()):
        try: r = subprocess.run([str(exe), '--play-and-exit', '30', str(f)], capture_output=True, timeout=90, env=env); code, text = r.returncode, (r.stdout + r.stderr).decode('utf-8', 'replace')
        except subprocess.TimeoutExpired as e: code, text = 'timeout', ((e.stdout or b'') + (e.stderr or b'')).decode('utf-8', 'replace')
        codes[f.name][code] += 1
        if code != 0:
            print(f'--- {f.name}, try {n + 1}: code {code if isinstance(code, str) else hex(code)}')
            print(f'busy: {bool(busy)}\n' + '\n'.join(text.splitlines()[-14:]), flush=True)
            time.sleep(3)
            for d in (d for base in places for d in base.rglob('*.dmp')):
                if not (keep / d.name).exists(): shutil.copy(d, keep / d.name); print('Kept', d, flush=True)
for b in busy: b.kill()
total = sum(sum(c.values()) for c in codes.values()); bad = sum(v for c in codes.values() for k, v in c.items() if k != 0)
for f, c in codes.items(): print(f, dict(c))
print(f'RESULT: {bad} of {total} with an error, {(time.time() - start) / 60:.0f} minutes', flush=True)

dumps = sorted(keep.glob('*.dmp'))
print('Crash files:', [str(d) for d in dumps])
cdb = next((p for a in (('arm64', 'x64') if os.environ.get('RUNNER_ARCH') == 'ARM64' else ('x64',)) for p in pathlib.Path(r'C:\Program Files (x86)\Windows Kits\10\Debuggers', a).glob('cdb.exe')), None)
print('Debugger:', cdb, flush=True)
for d in dumps[:4]:
    if not cdb: break
    r = subprocess.run([str(cdb), '-z', str(d), '-y', f'{symbols};{exe.parent}', '-i', str(exe.parent), '-c', '.ecxr; r; kn 40; ~*kn 14; lm; q'], capture_output=True, timeout=300)
    print(f'===== {d.name}\n' + r.stdout.decode('utf-8', 'replace')[:16000], flush=True)
sys.exit(1 if bad else 0)
