"""Run named steps of a changed workflow job for one matrix entry, with the shell and folder GitHub would use on Windows."""
import os, re, subprocess, sys, tempfile
import yaml

workflow, job_name, key, value, *names = sys.argv[1:]
flow = yaml.safe_load(open(workflow, encoding='utf-8'))
job = flow['jobs'][job_name]
entries = job.get('strategy', {}).get('matrix', {}).get('include', [{}])
matrix = next(m for m in entries if str(m.get(key)) == value)
print('Matrix entry:', matrix)

def fill(text):
    def one(match):
        scope, name = match.group(1).split('.')
        assert scope == 'matrix', match.group(0)
        return str(matrix.get(name, ''))
    return re.sub(r'\$\{\{\s*([\w.-]+)\s*\}\}', one, str(text))

for name in names:
    step = next(s for s in job['steps'] if s.get('name') == name)
    shell = step.get('shell', 'pwsh' if os.name == 'nt' else 'bash')
    run = fill(step['run'])
    print(f'::group::{name} ({shell})\n{run}', flush=True)
    if shell == 'pwsh':
        run = "$ErrorActionPreference = 'stop'\n" + run + '\nif ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }'
    script = tempfile.NamedTemporaryFile('w', delete=False, suffix='.ps1' if shell == 'pwsh' else '.sh', encoding='utf-8', newline='\n')
    script.write(run); script.close()
    bash = r'C:\Program Files\Git\bin\bash.exe' if os.name == 'nt' else 'bash'
    command = ['pwsh', '-File', script.name] if shell == 'pwsh' else [bash, '--noprofile', '--norc', '-eo', 'pipefail', script.name.replace('\\', '/')]
    subprocess.run(command, cwd=step.get('working-directory', '.'), check=True)
    print('::endgroup::', flush=True)
