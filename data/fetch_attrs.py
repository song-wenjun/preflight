import io, json, os, re, time, urllib.request, datetime

REPO = r'D:\preflight-repo'
ATTRS = os.path.join(REPO, 'data', 'attrs.csv')
RAW = os.path.join(REPO, 'data', 'raw')
os.makedirs(RAW, exist_ok=True)

# --- missing list from pin_manifest + netlist
import sys
sys.path.insert(0, os.path.join(REPO, 'g1'))
import gate
pm = json.load(io.open(os.path.join(REPO, 'out', 'pin_manifest-complex-1.json'), encoding='utf-8'))
ntext = io.open(os.path.join(REPO, 'matrix', 'work', 'complex-1', 'netlist-export.json'), encoding='utf-8').read()
comps, nets, pin_net = gate.parse_netlist_json(ntext)
mpn = {ref: c.get('mpn') for ref, c in comps.items()}
lcsc = {part['ref']: part.get('lcsc') for part in pm['parts']}

import csv
with io.open(ATTRS, encoding='utf-8') as f:
    rows = list(csv.DictReader((l for l in f if not l.startswith('#'))))
have_mpn = {r['mpn'] for r in rows}
have_lcsc = {r['lcsc'] for r in rows}

todo = []
seen = set()
for ref, m in mpn.items():
    if m and m not in have_mpn:
        l = lcsc.get(ref)
        if l and l not in have_lcsc and l not in seen:
            seen.add(l); todo.append((l, m))
print('TODO', len(todo))

UA = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36'

def fetch(url):
    req = urllib.request.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html'})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode('utf-8', 'replace')

def parse_ld(html):
    out = []
    for m in re.finditer(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S):
        try: out.append(json.loads(m.group(1)))
        except Exception: pass
    return out

def num(s):
    if not s: return ''
    s = str(s).replace('Ω','').replace('µ','u').replace('μ','u').strip()
    m = re.search(r'([0-9.]+)\s*([kKmM]?)', s)
    if not m: return ''
    v = float(m.group(1)); p = m.group(2).lower()
    if p == 'k': v *= 1e3
    elif p == 'm': v *= 1e6
    return ('%g' % v)

def cap_uf(s):
    if not s: return ''
    s = str(s).replace('µ','u').replace('μ','u').strip()
    m = re.search(r'([0-9.]+)\s*([pnuμ]?)F', s)
    if not m: return ''
    v = float(m.group(1)); u = m.group(2)
    if u == 'p': v /= 1e6
    elif u == 'n': v /= 1e3
    elif u in ('u','μ',''): pass
    return ('%g' % v)

def classify(cat, desc, m):
    c = (cat or '').lower(); d = (desc or '').lower(); mm = (m or '').lower()
    if 'capacitor' in c: return 'capacitor'
    if 'resistor' in c: return 'resistor'
    if 'led' in c or 'optoelectron' in c: return 'led'
    if 'tvs' in c or 'esd' in c or 'tvs' in d: return 'tvs'
    if 'usb' in c or 'type-c' in mm: return 'usb_c'
    if 'connector' in c or 'header' in c: return 'connector'
    if 'timer' in c: return 'timer'
    if 'transistor' in c or 'mosfet' in c or 'fet' in c: return 'mosfet'
    if 'battery' in c: return 'battery'
    if 'display' in c or 'oled' in c or 'lcd' in c: return 'display'
    if 'sensor' in c: return 'sensor'
    if 'switch' in c or 'pushbutton' in c: return 'switch'
    return 'ic'

new_rows = []
for l, m in todo:
    url = 'https://www.lcsc.com/product-detail/%s.html' % l
    try:
        html = fetch(url)
        lds = parse_ld(html)
        prod = next((x for x in lds if isinstance(x, dict) and x.get('@type') == 'Product'), None)
        if not prod:
            print('FAIL no ld', l, m); continue
        io.open(os.path.join(RAW, l + '.json'), 'w', encoding='utf-8').write(json.dumps(prod, ensure_ascii=False, indent=1))
        ao = {x.get('name'): x.get('value') for x in (prod.get('additionalProperty') or []) if isinstance(x, dict)}
        cat = prod.get('category', '')
        cls = classify(cat, prod.get('description', ''), m)
        row = {'lcsc': l, 'mpn': m, 'class': cls, 'ohms': '', 'uf': '', 'vf_min': '', 'vf_max': '',
               'package': ao.get('Package', ''), 'category': cat, 'source_url': url,
               'fetched_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
               'fetched_via': 'lcsc_product_page_jsonld', 'raw_json': 'data/raw/%s.json' % l}
        if cls == 'capacitor': row['uf'] = cap_uf(ao.get('Capacitance', ''))
        if cls == 'resistor': row['ohms'] = num(ao.get('Resistance', ''))
        if cls == 'led':
            vf = ao.get('Voltage - Forward(Vf)', '')
            mm = re.findall(r'([0-9.]+)V', vf)
            if len(mm) >= 2: row['vf_min'], row['vf_max'] = mm[0], mm[1]
            elif len(mm) == 1: row['vf_min'] = row['vf_max'] = mm[0]
        new_rows.append(row)
        print('OK', l, m, cls, row['uf'], row['ohms'], row['vf_min'], row['vf_max'])
    except Exception as e:
        print('ERR', l, m, str(e)[:120])

print('GOT', len(new_rows), 'of', len(todo))
io.open(os.path.join(REPO, 'data', '_new_attrs.json'), 'w', encoding='utf-8').write(json.dumps(new_rows, ensure_ascii=False, indent=1))
