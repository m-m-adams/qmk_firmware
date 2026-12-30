"""Lily58 m_m_adams keymap on the YIVU Borne (Vial), over USB. No flashing.

uv run --no-project --with hid python borne.py            # show differences only
  ... borne.py --backup FILE    # save current keymap (never overwrites)
  ... borne.py --write          # load layout, then verify
  ... borne.py --restore FILE   # write a backup back, then verify
macOS: brew install hidapi; prefix with DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib
Close Vial first; both use the same USB endpoint.
"""
import json, os, re, struct, sys
QMK = os.path.expanduser('~/qmk_firmware')
SRC = QMK + '/keyboards/lily58/keymaps/m_m_adams/keymap.c'
UID, LAYERS, ROWS, COLS = 5010774632021243529, 6, 10, 7

codes = {}
for a, b in re.findall(r'^\s+(\w+)\s*=\s*(\w+),', open(QMK + '/quantum/keycodes.h').read(), re.M):
    codes[a] = int(b, 0) if b[0].isdigit() else codes[b]
for n, k in dict(EXLM='1', AT='2', HASH='3', DLR='4', PERC='5', CIRC='6', AMPR='7', ASTR='8', LPRN='9',
                 RPRN='0', TILD='GRV', UNDS='MINS', PLUS='EQL', LCBR='LBRC', RCBR='RBRC', PIPE='BSLS').items():
    codes['KC_' + n] = 0x0200 | codes['KC_' + k]
codes.update({'_______': 1, 'XXXXXXX': 0, 'MO(_LOWER)': 0x5221, 'MO(_RAISE)': 0x5222})
ADJ = 0x5223

def build():
    text = re.sub(r'/\*.*?\*/', '', open(SRC).read(), flags=re.S)
    lily = {n: [codes[k.strip()] for k in body.split(',')]
            for n, body in re.findall(r'\[(_\w+)\]\s*=\s*LAYOUT\((.*?)\n\s*\)', text, re.S)}
    out = {}
    for l, name in enumerate(['_QWERTY', '_LOWER', '_RAISE', '_ADJUST']):
        k = lily[name]; assert len(k) == 58, (name, len(k))
        rows = [k[0:12], k[12:24], k[24:36], k[36:42] + k[44:50]]
        for r, row in enumerate(rows):
            for c in range(6):
                out[l, r, c] = row[c]; out[l, 5 + r, 1 + c] = row[6 + c]
        lb, rb = k[42:44]
        lalt, lgui, low, spc, ent, rai, bsp, rgui = k[50:]
        if l == 1: rai = ADJ
        if l == 2: low = ADJ
        out |= {(l,1,6): lb, (l,6,0): rb, (l,2,6): lalt, (l,7,0): rgui,
                (l,4,3): lgui, (l,4,4): low, (l,4,5): spc, (l,9,1): ent, (l,9,2): rai, (l,9,3): bsp,
                (l,3,6): 1, (l,8,0): 1}                          # knob presses
    out[0,3,6] = codes['KC_AUDIO_MUTE']; out[0,8,0] = codes['QK_UNDERGLOW_MODE_NEXT']
    ug = lambda s: codes['QK_UNDERGLOW_' + s]
    for c, a, b in [(3,'TOGGLE','MODE_NEXT'), (4,'HUE_UP','HUE_DOWN'), (5,'SATURATION_UP','SATURATION_DOWN'),
                    (6,'VALUE_UP','VALUE_DOWN')]:
        out[3,7,c] = ug(a); out[3,8,c] = ug(b)
    knobs = {}
    for l in range(4):                                           # (layer, knob, clockwise)
        knobs[l,0,0], knobs[l,0,1] = (codes['KC_AUDIO_VOL_DOWN'], codes['KC_AUDIO_VOL_UP']) if l == 0 else (1, 1)
        knobs[l,1,0], knobs[l,1,1] = (codes['QK_MOUSE_WHEEL_UP'], codes['QK_MOUSE_WHEEL_DOWN']) if l == 0 else (1, 1)
    return out, knobs

class Board:
    def __init__(s):
        import hid
        d = [d for d in hid.enumerate(0x6401, 0x45d4) if d['usage_page'] == 0xFF60]
        if len(d) != 1: sys.exit(f'expected one Borne, found {len(d)}')
        s.h = hid.Device(path=d[0]['path'])
        r = s.q(0xfe, 0); assert struct.unpack('<Q', r[4:12])[0] == UID, 'not the expected board'
        assert s.q(0x11)[1] == LAYERS
    def q(s, *b):
        s.h.write(b'\0' + bytes(b).ljust(32, b'\0')); r = s.h.read(32, 1000)
        if len(r) != 32: sys.exit('no reply from keyboard')
        return r
    def read(s):
        size = LAYERS * ROWS * COLS * 2; buf = b''
        while len(buf) < size:
            n = min(28, size - len(buf)); buf += s.q(0x12, len(buf) >> 8, len(buf) & 255, n)[4:4+n]
        v = struct.unpack(f'>{size//2}H', buf)
        keys = {(i // 70, i % 70 // 7, i % 7): x for i, x in enumerate(v)}
        knobs = {}
        for l in range(LAYERS):
            for e in (0, 1): knobs[l,e,0], knobs[l,e,1] = struct.unpack('>HH', s.q(0xfe, 3, l, e)[:4])
        return keys, knobs

def diff(want, have):
    return [(i, p, have[i][p], v) for i in (0, 1) for p, v in want[i].items() if have[i][p] != v]
enc = lambda st: [{','.join(map(str, p)): v for p, v in d.items()} for d in st]
dec = lambda st: [{tuple(map(int, p.split(','))): v for p, v in d.items()} for d in st]

def main():
    a = sys.argv[1:]; b = Board(); have = b.read()
    if a[:1] == ['--backup']:
        with open(a[1], 'x') as f: json.dump(enc(have), f, indent=0)
        assert tuple(dec(json.load(open(a[1])))) == have; print('backup saved and checked:', a[1]); return
    want = dec(json.load(open(a[1]))) if a[:1] == ['--restore'] else build()
    ch = diff(want, have); print(len(want[0]), 'keys,', len(want[1]), 'knob actions;', len(ch), 'differ')
    if a[:1] not in (['--write'], ['--restore']):
        for i, p, o, n in ch: print('knob' if i else 'key', p, f'{o:04x} -> {n:04x}')
        return
    for i, p, _, n in ch:
        b.q(*((0xfe, 4, *p) if i else (5, *p)), n >> 8, n & 255)
    left = diff(want, b.read()); print('mismatches after write:', left or 'none'); sys.exit(bool(left))
if __name__ == '__main__': main()
