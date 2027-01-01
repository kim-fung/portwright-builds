"""Install tools with two builds of proto on a Windows Arm64 PC and say what each one gets. Usage: b8-proto-tools.py <released x64 proto folder> <new proto folder> <result.json>"""
import json, os, shutil, struct, subprocess, sys
from pathlib import Path

old, new, result = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3]
temp = Path(os.environ['RUNNER_TEMP'])
TOOLS = [
    ('node', '24'), ('node', '18'), ('npm', '11'), ('pnpm', '10'), ('yarn', '1'), ('yarn', '4'), ('bun', 'latest'), ('bun', '1.2.0'),
    ('deno', 'latest'), ('deno', '2.5.0'), ('go', 'latest'), ('python', '3.13'), ('uv', 'latest'), ('poetry', 'latest'), ('ruby', 'latest'),
    ('dotnet', '10'), ('java', '21'), ('java', '17'), ('kotlin', 'latest'), ('zig', 'latest'), ('zls', 'latest'), ('moon', 'latest'), ('moon', '1.41.0'),
]
OTHERS = ['act', 'buf', 'dbmate', 'fzf', 'gh', 'golangci-lint', 'helm', 'jq', 'k9s', 'kubectl', 'nu', 'packer', 'pkl', 'protoc', 'ruff',
          'sops', 'terraform', 'tflint', 'tofu', 'trivy', 'wasmtime', 'yq', 'zizmor']


def machine(path):
    data = Path(path).read_bytes()
    if data[:2] != b'MZ':
        return 'script'
    at = struct.unpack_from('<I', data, 0x3c)[0]
    return {0x8664: 'x64', 0xaa64: 'arm64', 0x14c: 'x86'}.get(struct.unpack_from('<H', data, at + 4)[0], '?')


def run(proto, home, *args, cwd=None):
    env = {**os.environ, 'PROTO_HOME': str(home), 'PROTO_YES': 'true', 'PROTO_LOG': 'error', 'PROTO_REPORTER': 'text', 'NO_COLOR': '1', 'PATH': f"{home}\\shims;{home}\\bin;{os.environ['PATH']}"}
    try:
        done = subprocess.run([str(proto / 'proto.exe'), *args], env=env, cwd=cwd, capture_output=True, timeout=600, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return 99, 'timeout'
    return done.returncode, (done.stdout + done.stderr).decode('utf-8', 'replace').strip()


registry = {p['id']: p['locator'] for p in json.load(open(os.environ['REGISTRY'], encoding='utf-8'))['plugins'] if p['id'] != 'zig'}
table = {}
for name, proto in (('x64', old), ('arm64', new)):
    home = temp / f'proto-home-{name}'
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir()
    work = temp / f'proto-work-{name}'
    work.mkdir(exist_ok=True)
    for tool in OTHERS:
        code, text = run(proto, home, 'plugin', 'add', tool, registry[tool], '--to', 'global', cwd=work)
        if code:
            print('plugin add', tool, code, text[-400:], flush=True)
    for tool, version in (('node', '24'), ('python', '3.13')):  # npm, pnpm, yarn and Poetry need them
        print(name, 'pin', tool, run(proto, home, 'install', tool, version, '--pin', 'global', cwd=work)[0], flush=True)
    for tool, version in TOOLS + [(t, 'latest') for t in OTHERS]:
        code, text = run(proto, home, 'install', tool, version, cwd=work)
        entry = {'exit': code}
        if code:
            entry['error'] = text[-600:]
        else:
            _, where = run(proto, home, 'bin', tool, version, cwd=work)
            where = where.splitlines()[-1] if where else ''
            entry['file'] = Path(where).name
            entry['type'] = machine(where) if os.path.isfile(where) else 'not found: ' + where
        table.setdefault(f'{tool} {version}', {})[name] = entry
        print(name, tool, version, entry, flush=True)

json.dump(table, open(result, 'w', encoding='utf-8'), indent=1)
lines = ['| Tool | x64 proto | Arm64 proto |', '|---|---|---|']
for tool, row in table.items():
    lines.append('| ' + ' | '.join([tool] + [row[k].get('type') or 'FAILED: ' + ' '.join(row[k]['error'].split())[:180].replace('|', '/') for k in ('x64', 'arm64')]) + ' |')
print('\n'.join(lines))
open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8').write('\n'.join(lines) + '\n')
# The same tools have to work in both, except where the x64 one fails too
print('Only fails with the Arm64 proto:', [t for t, r in table.items() if r['arm64']['exit'] and not r['x64']['exit']])
