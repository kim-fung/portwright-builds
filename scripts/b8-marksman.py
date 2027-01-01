"""Talks to marksman the way an editor does, about a small folder of notes. Writes every answer to a file, for a comparison.

usage: b8-marksman.py <marksman.exe> <result.json>
"""
import json
import pathlib
import queue
import re
import subprocess
import sys
import tempfile
import threading

exe, result = sys.argv[1], pathlib.Path(sys.argv[2])
notes = pathlib.Path(tempfile.mkdtemp()) / 'notes'
(notes / 'sub').mkdir(parents=True)
(notes / '.marksman.toml').write_text('[core]\nmarkdown.file_extensions = ["md"]\n', encoding='utf-8')
files = {
    'index.md': '# Gärten & 庭\n\n## Erste Schritte\n\nRead [[guide]] and [[guide#Planting]] and [the list](sub/list.md#tools).\n\nA broken one: [[nowhere]]. #tag-one\n\n## Ende\n',
    'guide.md': '# Guide\n\n## Planting\n\nBack to [[index#Erste Schritte]]. #tag-one #tag-two\n\n## Watering\n',
    'sub/list.md': '# List\n\n## Tools\n\n* See [guide](../guide.md#planting)\n',
}
for name, text in files.items():
    (notes / name).write_text(text, encoding='utf-8', newline='\n')
uri = lambda name: (notes / name).as_uri()

p = subprocess.Popen([exe, 'server'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=open(str(result) + '.log', 'wb'))
inbox, diagnostics, answers = queue.Queue(), {}, {}


def read():
    while True:
        length = 0
        while (line := p.stdout.readline()) not in (b'\r\n', b''):
            if line.lower().startswith(b'content-length:'):
                length = int(line.split(b':')[1])
        if not length:
            return inbox.put(None)
        inbox.put(json.loads(p.stdout.read(length)))


threading.Thread(target=read, daemon=True).start()


def send(message):
    body = json.dumps({'jsonrpc': '2.0', **message}).encode()
    p.stdin.write(b'Content-Length: %d\r\n\r\n' % len(body) + body)
    p.stdin.flush()


def receive():
    m = inbox.get(timeout=60)
    assert m is not None, 'the server ended'
    if m.get('method') == 'textDocument/publishDiagnostics':
        diagnostics[m['params']['uri'].rsplit('/', 1)[1]] = m['params']['diagnostics']
    elif 'method' in m and 'id' in m:  # a question from the server
        send({'id': m['id'], 'result': None})
    return m


count = 0


def ask(name, method, params):
    global count
    count += 1
    send({'id': count, 'method': method, 'params': params})
    while (m := receive()).get('id') != count or 'method' in m:
        pass
    assert 'error' not in m, (name, m)
    answers[name] = m['result']
    return m['result']


def tell(method, params):
    send({'method': method, 'params': params})


def at(text, word, offset=0):
    """Position in UTF-16 units, as in the protocol."""
    i = text.index(word) + offset
    line = text[:i].count('\n')
    return {'line': line, 'character': len(text[text.rfind('\n', 0, i) + 1:i].encode('utf-16-le')) // 2}


doc = lambda name: {'uri': uri(name)}
index, guide = files['index.md'], files['guide.md']
ask('initialize', 'initialize', {'processId': None, 'rootUri': notes.as_uri(), 'workspaceFolders': [{'uri': notes.as_uri(), 'name': 'notes'}], 'capabilities': {}})
tell('initialized', {})
tell('textDocument/didOpen', {'textDocument': {**doc('index.md'), 'languageId': 'markdown', 'version': 1, 'text': index}})
while 'index.md' not in diagnostics:
    receive()
answers['diagnostics'] = diagnostics['index.md']
for name, word in (('wiki link', '[[guide]]'), ('wiki link with heading', 'guide#Planting'), ('link', 'sub/list.md')):
    where = {'textDocument': doc('index.md'), 'position': at(index, word, 8 if '#' in word else 3)}
    ask(f'definition, {name}', 'textDocument/definition', where)
    ask(f'hover, {name}', 'textDocument/hover', where)
ask('references', 'textDocument/references', {'textDocument': doc('index.md'), 'position': at(index, 'Erste', 1), 'context': {'includeDeclaration': True}})
ask('rename', 'textDocument/rename', {'textDocument': doc('index.md'), 'position': at(index, 'Erste', 1), 'newName': 'Los geht’s'})
ask('document symbols', 'textDocument/documentSymbol', {'textDocument': doc('index.md')})
ask('workspace symbols', 'workspace/symbol', {'query': ''})
ask('code actions', 'textDocument/codeAction', {'textDocument': doc('index.md'), 'range': {'start': {'line': 0, 'character': 0}, 'end': {'line': 0, 'character': 0}}, 'context': {'diagnostics': []}})
for n, typed in enumerate(('[[', '[[gui', '[[guide#', '[x](sub/', '#tag')):
    tell('textDocument/didChange', {'textDocument': {**doc('index.md'), 'version': n + 2}, 'contentChanges': [{'text': index + '\n' + typed}]})
    ask(f'completion after {typed}', 'textDocument/completion', {'textDocument': doc('index.md'), 'position': {'line': index.count('\n') + 1, 'character': len(typed)}})
ask('shutdown', 'shutdown', None)
tell('exit', None)
answers['exit code'] = p.wait(timeout=60)

text = json.dumps(answers, ensure_ascii=False, indent=1, sort_keys=True)
version = (answers['initialize'].get('serverInfo') or {}).get('version')
text = re.sub(re.escape(notes.as_uri()), 'NOTES', text, flags=re.I)
result.write_text(text, encoding='utf-8')
print(text)
print('Version:', version)
target = lambda a: json.dumps(answers[a])
assert 'nowhere' in target('diagnostics')
assert 'guide.md' in target('definition, wiki link') and 'list.md' in target('definition, link')
assert '"line": 2' in target('definition, wiki link with heading')
assert 'guide.md' in target('references') and 'guide.md' in target('rename')
assert 'guide' in target('completion after [[gui') and 'Planting' in target('completion after [[guide#')
assert answers['exit code'] == 0
print('PASS')
