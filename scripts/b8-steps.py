"""Runs named steps of a job from a project's own workflow file, with the shell, folder and variables that GitHub would use.

python b8-steps.py WORKFLOW JOB [matrix.KEY=VALUE] [EXPRESSION=VALUE...] -- STEP...
matrix.KEY=VALUE picks the matrix entry. Every other expression in a step needs a value, or it is an error.
"""
import os, re, subprocess, sys, tempfile
import yaml

sys.stdout.reconfigure(encoding='utf-8', errors='replace')
workflow, job_name, *rest = sys.argv[1:]
split = rest.index('--')
values = dict(v.split('=', 1) for v in rest[:split])
flow = yaml.safe_load(open(workflow, encoding='utf-8'))
job = flow['jobs'][job_name]
entries = job.get('strategy', {}).get('matrix', {}).get('include', [])
picks = {k[7:]: v for k, v in values.items() if k.startswith('matrix.')}
if entries:
    found = [m for m in entries if all(str(m.get(k, '')) == v for k, v in picks.items())]
    assert len(found) == 1, (picks, found)
    values |= {'matrix.' + k: str(v) for k, v in found[0].items()}
    print('Matrix entry:', found[0])
env = dict(os.environ)

def value(expression):
    expression = expression.strip()
    if expression in values: return values[expression]
    if expression.startswith('env.'): return env[expression[4:]]
    def name(m):
        if m[0] in ('and', 'or'): return m[0]
        return repr(values[m[0]])
    parts = re.split(r"('[^']*')", expression.replace('&&', ' and ').replace('||', ' or '))
    return str(eval(''.join(p if p.startswith("'") else re.sub(r'[A-Za-z_][\w.-]*', name, p) for p in parts)))

def fill(text): return re.sub(r'\$\{\{(.+?)\}\}', lambda m: value(m[1]), str(text))

env |= {k: fill(v) for k, v in {**(flow.get('env') or {}), **(job.get('env') or {})}.items()}
for wanted in rest[split + 1:]:
    step = next(s for s in job['steps'] if wanted in (s.get('name'), s.get('id')))
    shell = step.get('shell') or job.get('defaults', {}).get('run', {}).get('shell') or ('pwsh' if os.name == 'nt' else 'bash')
    run = fill(step['run'])
    print(f'::group::{wanted} ({shell})\n{run}', flush=True)
    files = {n: tempfile.NamedTemporaryFile(delete=False).name for n in ('GITHUB_ENV', 'GITHUB_OUTPUT', 'GITHUB_PATH')}
    if shell in ('pwsh', 'powershell'):
        run = "$ErrorActionPreference = 'stop'\n" + run + '\nif ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }'
    suffix = {'pwsh': '.ps1', 'powershell': '.ps1', 'cmd': '.cmd'}.get(shell, '.sh')
    with tempfile.NamedTemporaryFile('w', delete=False, suffix=suffix, encoding='utf-8', newline='\r\n' if shell == 'cmd' else '\n') as f:
        f.write('@echo off\n' + run if shell == 'cmd' else run)
    bash = r'C:\Program Files\Git\bin\bash.exe' if os.name == 'nt' else 'bash'
    command = {'pwsh': ['pwsh', '-command', f". '{f.name}'"], 'powershell': ['powershell', '-command', f". '{f.name}'"],
               'cmd': ['cmd', '/D', '/E:ON', '/V:OFF', '/S', '/C', f.name]}.get(shell, [bash, '--noprofile', '--norc', '-eo', 'pipefail', f.name.replace('\\', '/')])
    done = subprocess.run(command, cwd=fill(step.get('working-directory', '.')), env=env | {k: fill(v) for k, v in step.get('env', {}).items()} | files)
    print('::endgroup::', flush=True)
    for n, path in files.items():
        text = open(path, encoding='utf-8-sig').read()
        if os.environ.get(n): open(os.environ[n], 'a', encoding='utf-8').write(text)
        if n == 'GITHUB_PATH':
            for line in text.split('\n'):
                if line.strip(): env['PATH'] = line.strip() + os.pathsep + env['PATH']
        else:
            for k, v in re.findall(r'^([\w-]+)=(.*)$', text, re.M):
                if n == 'GITHUB_ENV': env[k] = v.strip()
                elif step.get('id'): values[f"steps.{step['id']}.outputs.{k}"] = v.strip()
    if done.returncode: sys.exit(f'Step "{wanted}" ended with code {done.returncode}')
