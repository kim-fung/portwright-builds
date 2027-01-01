"""Run the `run` steps of one job of a workflow on Windows, in order, as GitHub would. Any failure stops, also in steps that may fail."""
import os, re, subprocess, sys, tempfile
import yaml

flow = yaml.safe_load(open(sys.argv[1], encoding='utf-8'))
job = flow['jobs'][sys.argv[2]]
outputs = {}

def fill(text):
    def one(match):
        name = match.group(1)
        if name == 'runner.temp':
            return os.environ['RUNNER_TEMP']
        _, step, _, key = name.split('.')
        return outputs[step][key]
    return re.sub(r'\$\{\{\s*([\w.-]+)\s*\}\}', one, str(text))

for step in job['steps']:
    if 'run' not in step:
        continue
    shell = step.get('shell', 'pwsh')
    run = fill(step['run'])
    print(f"::group::{step['name']} ({shell})\n{run}", flush=True)
    folder = tempfile.mkdtemp()
    output, script = os.path.join(folder, 'output'), os.path.join(folder, 'step.ps1' if shell == 'pwsh' else 'step.sh')
    open(output, 'w').close()
    if shell == 'pwsh':
        run = "$ErrorActionPreference = 'stop'\n" + run + '\nif ((Test-Path -LiteralPath variable:\\LASTEXITCODE)) { exit $LASTEXITCODE }'
    with open(script, 'w', encoding='utf-8', newline='\n') as file:
        file.write(run)
    bash = r'C:\Program Files\Git\bin\bash.exe'
    command = ['pwsh', '-File', script] if shell == 'pwsh' else [bash, '--noprofile', '--norc', '-eo', 'pipefail', script.replace('\\', '/')]
    env = {**os.environ, 'GITHUB_OUTPUT': output, **{k: fill(v) for k, v in {**flow.get('env', {}), **step.get('env', {})}.items()}}
    subprocess.run(command, env=env, check=True)
    if 'id' in step:
        outputs[step['id']] = dict(line.split('=', 1) for line in open(output, encoding='utf-8').read().splitlines() if '=' in line)
        print('Outputs:', outputs[step['id']])
    print('::endgroup::', flush=True)
