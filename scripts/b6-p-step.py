"""Runs one step of a project's own workflow, with the values given for its expressions.
Usage: b6-p-step.py <workflow> <job> <step name> [expression=value ...]"""
import os, re, subprocess, sys
import yaml
workflow, job, name, *values = sys.argv[1:]
known = dict(v.split('=', 1) for v in values)
def fill(text):
    return re.sub(r'\$\{\{\s*(.*?)\s*\}\}', lambda m: known[m[1]], str(text))
steps = yaml.safe_load(open(workflow, encoding='utf-8'))['jobs'][job]['steps']
step = next(s for s in steps if s.get('name') == name)
env = {k: fill(v) for k, v in step.get('env', {}).items() if fill(v)}
run = fill(step['run'])
shell = step.get('shell') or os.environ.get('STEP_SHELL', 'pwsh')
print(f'{name} ({shell})\n{env}\n{run}', flush=True)
os.makedirs(os.environ.get('RUNNER_TEMP', '.'), exist_ok=True)
file = os.path.join(os.environ.get('RUNNER_TEMP', '.'), 'step.' + ('sh' if shell == 'bash' else 'ps1'))
if shell == 'bash':
    git = r'C:\Program Files\Git\bin\bash.exe'
    command = [git if os.path.exists(git) else 'bash', '--noprofile', '--norc', '-eo', 'pipefail', file]
else:
    run = "$ErrorActionPreference = 'stop'\n" + run + '\nif (Test-Path variable:\\LASTEXITCODE) { exit $LASTEXITCODE }'
    command = ['pwsh', '-NoProfile', '-File', file]
open(file, 'w', encoding='utf-8', newline='\n').write(run)
sys.exit(subprocess.run(command, env={**os.environ, **env}).returncode)
