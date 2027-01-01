"""Use zk with a small notebook: new, index, search, links, tags, graph, edit, alias and the language server. Writes what it answered to a file, so builds can be compared."""
import json, os, pathlib, queue, shutil, subprocess, sys, threading, time

exe, out, big = os.path.abspath(sys.argv[1]), sys.argv[2], sys.argv[3]
root = pathlib.Path(r'C:\zk-test')
shutil.rmtree(root, ignore_errors=True)
root.mkdir()
book = root / 'notes'
env = {**os.environ, 'PATH': os.path.dirname(exe) + ';' + os.environ['PATH'], 'ZK_EDITOR': 'type', 'NO_COLOR': '1'}
for name in ('ZK_NOTEBOOK_DIR', 'PAGER', 'ZK_PAGER'):
    env.pop(name, None)
log, problems = [], []

def zk(*args, text=None, want=None, cwd=None):
    done = subprocess.run([exe, *args], input=(text or '').encode(), capture_output=True, cwd=cwd or (book if book.exists() else root), env=env, timeout=300)
    answer = done.stdout.decode('utf-8').replace('\r\n', '\n')
    print('$ zk', *args, '->', done.returncode, '\n' + answer[:1500], done.stderr.decode('utf-8', 'replace')[:600], flush=True)
    log.append({'command': args, 'code': done.returncode, 'answer': answer})
    if done.returncode:
        problems.append(f'{args}: exit code {done.returncode}')
    if want is not None and sorted(answer.split('\n')[:-1] if answer.endswith('\n') else answer.split('\n')) != sorted(want):
        problems.append(f'{args}: got {answer!r}, want {want}')
    return answer

zk('init', '--no-input', str(book))
assert (book / '.zk' / 'notebook.db').exists(), 'no database'
with open(book / '.zk' / 'config.toml', 'a', encoding='utf-8') as file:
    file.write('\n')
config = (book / '.zk' / 'config.toml').read_text(encoding='utf-8')
(book / '.zk' / 'config.toml').write_text(config.replace('[alias]', '[alias]\ntags = "zk tag list --quiet --format name"', 1), encoding='utf-8')
zk('new', '--title', 'Apple pie', '--id', 'appl', '--print-path', '--interactive', text='#fruit #baking\n\nBake it at 200 degrees. See [[pear]] and [[gone]].\n')
zk('new', '--title', 'Pear', '--id', 'pear', '--print-path', '--interactive', text='#fruit\n\nGreen and sweet, good with [cheese](chee).\n')
zk('new', '--title', 'Cheese', '--id', 'chee', '--print-path', '--interactive', text='#dairy\n\nKept cool. Goes with an apple pie.\n')
(book / 'umlaut.md').write_text('# Käse und Öl ✓\n\n#käse über alles\n', encoding='utf-8')
(book / 'sub folder').mkdir()
(book / 'sub folder' / 'lone.md').write_text('# Lone note\n\nNobody links here.\n', encoding='utf-8')
print(sorted(str(p.relative_to(book)) for p in book.rglob('*.md')))
zk('index')
titles = ('list', '--quiet', '--no-pager', '--format', '{{title}}')
zk(*titles, want=['Apple pie', 'Pear', 'Cheese', 'Käse und Öl ✓', 'Lone note'])
zk(*titles, '--tag', 'fruit', want=['Apple pie', 'Pear'])
zk(*titles, '--tag', 'fruit, NOT baking', want=['Pear'])
zk(*titles, '--match', 'sweet', want=['Pear'])
zk(*titles, '--match', 'degre*', want=['Apple pie'])
zk(*titles, '--match', 'kase', want=['Käse und Öl ✓'])
zk(*titles, '--match-strategy', 're', '--match', '[0-9]{3} deg', want=['Apple pie'])
zk(*titles, '--match-strategy', 'exact', '--match', 'Green and', want=['Pear'])
first = next(p.name for p in book.glob('appl*.md'))
pear = next(p.name for p in book.glob('pear*.md'))
cheese = next(p.name for p in book.glob('chee*.md'))
zk(*titles, '--linked-by', first, want=['Pear'])
zk(*titles, '--linked-by', first, '--recursive', want=['Pear', 'Cheese'])
zk(*titles, '--link-to', cheese, want=['Pear'])
zk(*titles, '--mention', first, want=['Cheese'])
zk(*titles, '--orphan', want=['Apple pie', 'Käse und Öl ✓', 'Lone note'])
zk(*titles, '--broken-links')
zk(*titles, 'sub folder', want=['Lone note'])
zk('list', '--quiet', '--no-pager', '--sort', 'title', '--format', '{{title}} | {{path}} | {{word-count}} | {{join tags ","}}')
zk('tag', 'list', '--quiet', '--no-pager', '--format', '{{name}} {{note-count}}')
zk('tags')
graph = json.loads(zk('graph', '--quiet', '--format', 'json', first, pear, cheese))
log[-1]['answer'] = json.dumps([sorted(n['title'] for n in graph['notes']), sorted((l['sourceId'], l['targetId'], l['title']) for l in graph['links'])])
if 'Green and sweet' not in zk('edit', '--force', pear):
    problems.append('the editor did not show the note')
(book / pear).unlink()
zk('index')
zk(*titles, '--tag', 'fruit', want=['Apple pie'])

# The language server
server = subprocess.Popen([exe, 'lsp'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, cwd=book, env=env)
inbox, diagnostics = queue.Queue(), []
def read():
    while True:
        size = 0
        while (line := server.stdout.readline().strip()):
            if line.lower().startswith(b'content-length:'):
                size = int(line.split(b':')[1])
        if not size:
            return
        message = json.loads(server.stdout.read(size))
        (diagnostics.append if message.get('method') == 'textDocument/publishDiagnostics' else inbox.put)(message)
threading.Thread(target=read, daemon=True).start()
def send(method, params, number=None):
    body = json.dumps({'jsonrpc': '2.0', 'method': method, 'params': params, **({'id': number} if number else {})}).encode()
    server.stdin.write(b'Content-Length: %d\r\n\r\n' % len(body) + body)
    server.stdin.flush()
count = 0
def ask(method, params):
    global count
    count += 1
    send(method, params, count)
    while True:
        message = inbox.get(timeout=30)
        if message.get('id') == count and 'method' not in message:
            break
    print('LSP', method, '->', json.dumps(message, ensure_ascii=False)[:900], flush=True)
    log.append({'command': method, 'answer': message.get('result'), 'error': message.get('error')})
    if message.get('error'):
        problems.append(f'{method}: {message["error"]}')
    return message.get('result')
uri = (book / first).as_uri()
text = (book / first).read_text(encoding='utf-8').rstrip('\n') + '\n\n[[chee]] and [['
lines = text.split('\n')
ask('initialize', {'processId': None, 'rootUri': book.as_uri(), 'capabilities': {}})
send('initialized', {})
send('textDocument/didOpen', {'textDocument': {'uri': uri, 'languageId': 'markdown', 'version': 1, 'text': text}})
document, on_link = {'textDocument': {'uri': uri}}, {'line': len(lines) - 1, 'character': 4}
if 'Kept cool' not in json.dumps(ask('textDocument/hover', {**document, 'position': on_link})):
    problems.append('hover did not show the linked note')
if cheese not in json.dumps(ask('textDocument/definition', {**document, 'position': on_link})):
    problems.append('definition did not find the linked note')
ask('textDocument/documentLink', document)
done = ask('textDocument/completion', {**document, 'position': {'line': len(lines) - 1, 'character': len(lines[-1])}, 'context': {'triggerKind': 2, 'triggerCharacter': '['}})
if 'Cheese' not in json.dumps(done):
    problems.append('completion did not offer the notes')
if len(ask('workspace/executeCommand', {'command': 'zk.list', 'arguments': [str(book), {'select': ['title', 'path'], 'sort': ['title']}]}) or []) != 4:
    problems.append('zk.list did not return 4 notes')
ask('workspace/executeCommand', {'command': 'zk.tag.list', 'arguments': [str(book)]})
until = time.time() + 15
while not diagnostics and time.time() < until:
    time.sleep(0.2)
print('Diagnostics:', json.dumps(diagnostics[-1:], ensure_ascii=False))
if 'not found' not in json.dumps(diagnostics):
    problems.append('no "not found" message for the dead link')
ask('shutdown', None)
send('exit', None)
print('Language server ended with', server.wait(20))

# 3,000 notes made by the project's own generator
shutil.rmtree(root / 'big', ignore_errors=True)
shutil.copytree(big, root / 'big')
(root / 'big' / '.zk').mkdir(exist_ok=True)
start = time.time()
zk('index', '--quiet', cwd=root / 'big')
print(f'TIME index of 3,000 notes: {time.time() - start:.1f} s')
zk('list', '--quiet', '--no-pager', '--sort', 'path', '--format', '{{path}} {{word-count}}', '--match', 'knowledge synthesis', cwd=root / 'big')
zk('list', '--quiet', '--no-pager', '--sort', 'path', '--format', '{{path}}', '--linked-by', 'note-0001.md', '--recursive', '--max-distance', '2', cwd=root / 'big')

pathlib.Path(out).write_text(json.dumps(log, indent=1, ensure_ascii=False, sort_keys=True), encoding='utf-8')
print(len(log), 'answers;', 'PROBLEMS:' if problems else 'all as expected')
print('\n'.join(problems))
sys.exit(bool(problems))
