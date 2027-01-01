"""Writes the bash lines of named steps of a job from a workflow file, so that a test runs the same lines as the project's workflow.

python b7_run_steps.py WORKFLOW JOB OUTPUT key=value... -- STEP...
Each key is an expression, such as matrix.arch. An expression without a value is an error.
"""
import re, sys
import yaml

workflow, job, output, *rest = sys.argv[1:]
split = rest.index('--')
values = dict(v.split('=', 1) for v in rest[:split])
steps = {s.get('name'): s for s in yaml.safe_load(open(workflow, encoding='utf-8'))['jobs'][job]['steps']}
text = 'set -eo pipefail\n'
for name in rest[split + 1:]:
    text += f'echo "--- {name}"\n' + re.sub(r'\$\{\{\s*(.+?)\s*\}\}', lambda m: values[m[1]], steps[name]['run']) + '\n'
open(output, 'w', encoding='utf-8', newline='\n').write(text)
print(text)
