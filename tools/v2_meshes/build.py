"""Baut static/v2/meshes/<paket>.bin aus ships.py, city.py, deck.py, titans.py, gear.py oder loot.py.

blender -b --factory-startup --python tools/v2_meshes/build.py -- <paket>            ganzes Paket
blender ... -- <paket> name [name ...]                                               nur messen
blender ... -- <paket> 0/3   (dazu 1/3, 2/3 gleichzeitig), danach: -- <paket> merge/3
"""

import importlib
import os
import pickle
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import kit  # noqa: E402

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else ["ships"]
which, names = args[0], args[1:]
mod = importlib.import_module(which)
table = list(next(v for k, v in vars(mod).items() if k in ("SHIPS", "CITY", "DECK", "TITANS", "GEAR", "LOOT")))
share = names[0].split("/") if names and "/" in names[0] else None
tmp = lambda i: os.path.join(tempfile.gettempdir(), f"gc_v2_{which}_{i}.pickle")  # noqa: E731
out = {}
if share and share[0] == "merge":
    for i in range(int(share[1])):
        with open(tmp(i), "rb") as fh:  # nur eigene Zwischenergebnisse
            out.update(pickle.load(fh))
        os.remove(tmp(i))
    out = {k: out[k] for k in table}
else:
    todo = table[int(share[0])::int(share[1])] if share else names or table
    for name in todo:
        t = time.time()
        m = mod.make(name)
        chunks, gone = kit.bake(m)
        out[name] = ({k: (None, [(tuple(v[0]), tuple(v[1]), *v[2:]) for v in c[1]], c[2]) for k, c in chunks.items()}, m.piv, m.bones)
        print(f"MESH {name:22} {sum(len(c[2]) for c in chunks.values()):6} Dreiecke  verdeckt {gone:5}  {time.time() - t:.1f}s", flush=True)
    if share:
        with open(tmp(share[0]), "wb") as fh:
            pickle.dump(out, fh)
if not names or share and share[0] == "merge":
    path = os.path.join(HERE, "..", "..", "static", "v2", "meshes", which + ".bin")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    # Titanen einzeln: jede Seite laedt nur den, den sie zeigt. Neues Format = neue Nummer im Namen, denn offene Seiten holen
    # weiter die alte Datei; titan_<name>.bin ohne Nummer (Stand vor den Skeletten) darf erst mit der uebernaechsten Version weg
    for path, part in [(path.replace(which + ".bin", f"titan_{k}_2.bin"), {k: v}) for k, v in out.items()] if which == "titans" else [(path, out)]:
        raw = kit.pack(part, path)
        tris = sum(len(c[2]) for ch, *_ in part.values() for c in ch.values())
        print(f"MESH {os.path.basename(path)}: {tris} Dreiecke, {raw / 1024:.0f} KB roh, {os.path.getsize(path) / 1024:.0f} KB gepackt")
