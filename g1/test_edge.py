import io, json, os, shutil, subprocess, sys, tempfile

REPO = r'D:\preflight-repo'
GATE = os.path.join(REPO, 'g1', 'gate.py')
BASE = os.path.join(REPO, 'samples', 'lceda-555-breath', 'work')
SPEC = os.path.join(REPO, 'spec', 'breath.yaml')
NET  = os.path.join(BASE, '555breath.net')
DRC  = os.path.join(BASE, 'drc-sch-raw.json')

def run(spec, net, drc, tag):
    out = os.path.join(TMP, tag + '.json')
    argv = [sys.executable, GATE, '--spec', spec, '--netlist', net, '--drc', drc,
            '--out', out, '--sample', 'edge']
    p = subprocess.run(argv, capture_output=True, text=True, encoding='utf-8', errors='replace')
    text = (p.stdout or '') + '\n' + (p.stderr or '')
    traceback = 'Traceback' in text
    summary = None
    if os.path.exists(out):
        try:
            summary = json.load(io.open(out, encoding='utf-8')).get('summary')
        except Exception as e:
            summary = {'unreadable': str(e)}
    return {'tag': tag, 'exit': p.returncode, 'traceback': traceback,
            'summary': summary, 'last': [l for l in text.strip().splitlines() if l.strip()][-1][:160]}

TMP = tempfile.mkdtemp(prefix='edge-')
results = []

# 1) netlist file missing
results.append(run(SPEC, os.path.join(TMP, 'nope.net'), DRC, 'missing_netlist'))
# 2) drc malformed json
bad_drc = os.path.join(TMP, 'bad-drc.json'); io.open(bad_drc, 'w', encoding='utf-8').write('{ not json')
results.append(run(SPEC, NET, bad_drc, 'bad_drc'))
# 3) netlist garbage (not protel, not json)
garb = os.path.join(TMP, 'garbage.net'); io.open(garb, 'w', encoding='utf-8').write('hello world\nnot a netlist\n')
results.append(run(SPEC, garb, DRC, 'garbage_netlist'))
# 4) empty netlist
empty = os.path.join(TMP, 'empty.net'); io.open(empty, 'w', encoding='utf-8').write('')
results.append(run(SPEC, empty, DRC, 'empty_netlist'))
# 5) spec missing a required section
spec_bad = os.path.join(TMP, 'bad-spec.yaml'); io.open(spec_bad, 'w', encoding='utf-8').write('project:\n  name: edge\n')
results.append(run(spec_bad, NET, DRC, 'bad_spec'))

for r in results:
    print('%-18s exit=%-3s traceback=%-5s summary=%s' % (r['tag'], r['exit'], r['traceback'], r['summary']))
    print('   last:', r['last'])
shutil.rmtree(TMP, ignore_errors=True)
