"""Runs the benchmark of ntsc-rs with several row counts in filter_plane, on one machine, in mixed order.

Usage: rows.py <folder of the project> <rounds> <rounds with 3840x2160> <seed> [--tests]
"""
import json, os, platform, random, re, shutil, statistics, subprocess, sys
from pathlib import Path

src, rounds, rounds_4k, seed = Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
COUNTS = [1, 2, 4, 6, 8, 12, 16]
# "8b" is the same program as "8". The difference between the two is pure noise.
NAMES = ['1', '2', '4', '6', '8', '8b', '12', '16']
crate = src / 'crates/ntscrs'
here = Path(__file__).parent
work = Path.cwd() / 'rows'
work.mkdir()


def cmd(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, text=True, encoding='utf-8', errors='replace', stdout=subprocess.PIPE, **kw).stdout


def cpu():
    system = platform.system()
    if system == 'Windows':
        name = cmd('powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_Processor | Select-Object -First 1).Name')
    elif system == 'Darwin':
        name = cmd('sysctl', '-n', 'machdep.cpu.brand_string')
    else:
        text = cmd('lscpu')
        print(text)
        name = ' '.join(re.findall(r'^(?:Vendor ID|Model name):\s*(.+)$', text, re.M))
    return name.strip()


machine = {'system': platform.platform(), 'machine': platform.machine(), 'cpu': cpu(), 'threads': os.cpu_count(), 'rustc': cmd('rustc', '-V').strip()}
print(json.dumps(machine, indent=1), flush=True)

# Extra files only. The project's own benchmark stays as it is; the second one is a copy with a larger picture.
bench = (crate / 'benches/filter_profile.rs').read_text(encoding='utf-8')
line = 'let img = img.to_rgb8();'
assert bench.count(line) == 1
big = bench.replace(line, line + '\n    let img = image::imageops::resize(&img, 3840, 2160, image::imageops::FilterType::Triangle);')
(crate / 'benches/filter_profile_4k.rs').write_text(big, encoding='utf-8')
toml = crate / 'Cargo.toml'
toml.write_text(toml.read_text(encoding='utf-8') + '\n[[bench]]\nname = "filter_profile_4k"\nharness = false\n', encoding='utf-8')
(crate / 'examples').mkdir(exist_ok=True)
shutil.copy(here / 'rows_hash.rs', crate / 'examples/rows_hash.rs')

source = crate / 'src/ntsc.rs'
original = source.read_text(encoding='utf-8')
call = 'self.filter_plane_with_rows::<8>('
assert original.count(call) == 1
programs, hashes = {}, {}
for n in COUNTS:
    source.write_text(original.replace(call, f'self.filter_plane_with_rows::<{n}>('), encoding='utf-8')
    print(cmd('git', 'diff', '-U0', '--', source, cwd=src), flush=True)
    for name, args in ('filter_profile', ['bench', '--no-run', '--bench', 'filter_profile']), ('filter_profile_4k', ['bench', '--no-run', '--bench', 'filter_profile_4k']), ('rows_hash', ['build', '--profile', 'bench', '--example', 'rows_hash']):
        out = cmd('cargo', args[0], '--locked', '-p', 'ntsc-rs', '--message-format=json', *args[1:], cwd=src)
        exe = [m['executable'] for m in map(json.loads, (l for l in out.splitlines() if l.startswith('{'))) if m.get('executable') and m['target']['name'] == name]
        assert len(exe) == 1, exe
        target = work / f'{name}-{n}{Path(exe[0]).suffix if os.name == "nt" else ""}'
        shutil.copy(exe[0], target)
        programs[name, n] = target
    hashes[n] = []
    for threads in '1', None:
        env = {k: v for k, v in os.environ.items() if k != 'RAYON_NUM_THREADS'}
        if threads: env['RAYON_NUM_THREADS'] = threads
        hashes[n].append(cmd(programs['rows_hash', n], env=env))
    print(n, 'rows:', [h.splitlines()[-1] for h in hashes[n]], flush=True)
    if '--tests' in sys.argv:
        out = cmd('cargo', 'test', '--locked', '--profile', 'bench', '-p', 'ntsc-rs', '--lib', cwd=src)
        print(n, 'rows:', *re.findall(r'^test result:.*$', out, re.M), flush=True)
source.write_text(original, encoding='utf-8')
print(hashes[1][0])
same = len({h for pair in hashes.values() for h in pair}) == 1
print('The output is the same for every row count, with one thread and with all:', same, flush=True)

rng = random.Random(seed)
results = []
for r in range(max(rounds, rounds_4k)):
    blocks = [('640x480', 'filter_profile', t) for t in ('1', 'all') if r < rounds] + [('3840x2160', 'filter_profile_4k', t) for t in ('1', 'all') if r < rounds_4k]
    rng.shuffle(blocks)
    for size, name, threads in blocks:
        order = NAMES[:]
        rng.shuffle(order)
        for which in order:
            env = {k: v for k, v in os.environ.items() if k != 'RAYON_NUM_THREADS'}
            if threads == '1': env['RAYON_NUM_THREADS'] = '1'
            home = work / 'criterion'
            shutil.rmtree(home, ignore_errors=True)
            env['CRITERION_HOME'] = str(home)
            cmd(programs[name, int(which.rstrip('b'))], '--bench', *(['--sample-size', '20'] if size != '640x480' else []), env=env, stderr=subprocess.STDOUT)
            found = list(home.glob('**/new/estimates.json'))
            assert len(found) == 1, found
            median = json.loads(found[0].read_text())['median']['point_estimate'] / 1e6
            results.append({'round': r, 'size': size, 'threads': threads, 'rows': which, 'ms': median})
        print(r, size, threads, ' '.join(f"{x['rows']}:{x['ms']:.3f}" for x in sorted(results[-8:], key=lambda x: NAMES.index(x['rows']))), flush=True)

Path('result.json').write_text(json.dumps({'machine': machine, 'same_output': same, 'hash': hashes[1][0], 'results': results}))
for size in '640x480', '3840x2160':
    for threads in '1', 'all':
        rows = [x for x in results if x['size'] == size and x['threads'] == threads]
        if not rows: continue
        print(f'\n{size}, threads: {threads}. Median ms; time compared with 8 rows in the same round: median (lowest to highest)')
        t = {(x['round'], x['rows']): x['ms'] for x in rows}
        for n in NAMES:
            values = [v for (r, k), v in t.items() if k == n]
            ratio = [v / t[r, '8'] * 100 - 100 for (r, k), v in t.items() if k == n]
            print(f'{n:>3} {statistics.median(values):9.3f} ms  {statistics.median(ratio):+6.1f} % ({min(ratio):+.1f} to {max(ratio):+.1f})')
sys.exit(not same)
