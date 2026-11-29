import os, re, sys, json, time, collections, importlib.util
from multiprocessing import Pool
sys.stdout.reconfigure(encoding="utf-8")
PN = r"C:\Users\dariu\Documents\GitHub\litert\litert-rozdziel\scripts\plec_narratora.py"
ROOT = r"C:\Users\dariu\Dropbox\Wymina"
SUF = re.compile(r"[_-]4(_zm)?$")
POMIN = {"CHLOEKENDALL_4_zm"}
ZAPISZ = "--zapisz" in sys.argv
OUT = r"C:\Users\dariu\Documents\Claude_Skills\przeglad_wyniki.json"
NPROC = min(30, os.cpu_count() or 8)
_PN = None

def zaladuj():
    global _PN
    if _PN is None:
        spec = importlib.util.spec_from_file_location("pn", PN)
        m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
        _PN = m
    return _PN

MC = re.compile(r"\bmy\s+(cock|dick|balls|erection|shaft|prick|beard|boner)\b|\bas a man\b|\bI(?:'|\u2019)m a (?:man|guy)\b", re.I)
FC = re.compile(r"\bmy\s+(pussy|breasts?|tits|nipples?|cunt|clit|panties|bra|cleavage)\b|\bas a woman\b|\bI(?:'|\u2019)m a (?:woman|girl)\b", re.I)
IP = re.compile(r"\b(I|my|me|I(?:'|\u2019)m|I(?:'|\u2019)d|I(?:'|\u2019)ll|I(?:'|\u2019)ve)\b")
PETLA = re.compile(r"(.)\1{59,}", re.S)

def etap1(folder):
    """evidence (slowa na -lam) dla folderu"""
    pn = zaladuj(); d = os.path.join(ROOT, folder)
    pl = sorted(f for f in os.listdir(d) if f.endswith(" pl.txt") and not f.endswith(" zms pl.txt"))
    evid = set()
    for f in pl:
        try:
            evid.update(w.lower() for w in pn.WORD.findall(pn.czytaj(os.path.join(d, f))) if w.lower().endswith("\u0142am"))
        except BaseException:
            pass
    return folder, pl, evid

def pn_narr(pn, l):
    segs, _ = pn.segmenty(l, False)
    return "".join(s for s, q in segs if not q)

def praca(arg):
    pn = zaladuj()
    folder, f, evid, zapisz = arg
    d = os.path.join(ROOT, folder)
    r = dict(folder=folder, plik=f)
    try:
        t = pn.czytaj(os.path.join(d, f))
    except BaseException:
        r["status"] = "blad odczytu"; return r
    r["petla"] = max([len(x.group(0)) for x in PETLA.finditer(t)] or [0])
    r["fffd"] = t.count("\ufffd")
    base = f[:-len(" pl.txt")]
    po = None
    for cand in (base + ".txt", base.replace("_zm", "") + ".txt"):
        p = os.path.join(d, "org", cand)
        if os.path.exists(p):
            po = p; break
    r["orig"] = po is not None
    en_m = en_f = 0; ip = 0.0
    if po:
        try:
            te = pn.czytaj(po)
        except BaseException:
            te = ''; r['orig_blad'] = True
        te_n = "\n".join(pn_narr(pn, l) for l in te.split("\n"))
        en_m = len(MC.findall(te_n)); en_f = len(FC.findall(te_n))
        ip = 1000.0 * len(IP.findall(te_n)) / max(1, len(te_n.split()))
    r["en_m"], r["en_f"], r["ip"] = en_m, en_f, round(ip)
    m, fm = pn.zlicz_formy(t, evid)
    r["m"], r["f"] = m, fm
    tot = m + fm
    r["tot"] = tot
    if tot < 10:
        r["status"] = "brak 1. osoby (<10 form)"; return r
    cel = "M" if m >= fm else "F"
    share = min(m, fm) / tot
    r["cel"] = cel; r["share"] = round(share, 3)
    if share > 0.35:
        r["status"] = "niejednoznaczny (mniejszosc >35%)"; return r
    if (cel == "M" and en_f >= 3 * (en_m + 1)) or (cel == "F" and en_m >= 3 * (en_f + 1)):
        r["status"] = "konflikt z oryginalem EN"; return r
    nowy, zm, adj, lzm, nar, dash_min, niep, przyk = pn.przetworz(t, cel, evid)
    r["czas"] = sum(zm.values()); r["przym"] = sum(adj.values()); r["linii"] = lzm
    r["dash_min"] = dash_min; r["niep_min"] = niep
    if r["czas"] + r["przym"] == 0:
        r["status"] = "brak zmian"; return r
    r["status"] = "DO POPRAWY"
    r["rozmiar"] = os.path.getsize(os.path.join(d, f))
    if zapisz:
        pn.weryfikuj(t, nowy)
        dst = os.path.join(d, base + " zms pl.txt")
        if os.path.exists(dst):
            r["zapis"] = "istnieje"
        else:
            with open(dst, "wb") as h:
                h.write(nowy.encode("utf-8"))
            r["zapis"] = "zapisano"
    return r

def main():
    t0 = time.time()
    folders = sorted(x for x in os.listdir(ROOT) if SUF.search(x) and x not in POMIN and os.path.isdir(os.path.join(ROOT, x)))
    print("katalogow:", len(folders), "| procesow:", NPROC, flush=True)
    wyn = []; grok = collections.Counter()
    with Pool(NPROC) as p:
        zad = []
        for folder, pl, evid in p.imap_unordered(etap1, folders):
            for f in pl:
                if "grok" in f.lower():
                    grok[folder] += 1; continue
                zad.append((folder, f, evid, ZAPISZ))
        print("etap1 gotowy:", len(zad), "plikow,", round(time.time() - t0), "s", flush=True)
        for i, r in enumerate(p.imap_unordered(praca, zad, chunksize=2), 1):
            wyn.append(r)
            if i % 250 == 0:
                print("  ...", i, "plikow,", round(time.time() - t0), "s", flush=True)
    json.dump(dict(wyniki=wyn, grok=dict(grok)), open(OUT, "w", encoding="utf-8"), ensure_ascii=False)
    c = collections.Counter(r["status"] for r in wyn)
    print("plikow:", len(wyn), "| Grok pominiete:", sum(grok.values()), "| czas:", round(time.time() - t0), "s")
    print("STATUSY:", dict(c))
    dp = [r for r in wyn if r["status"] == "DO POPRAWY"]
    print("DO POPRAWY: plikow", len(dp), "| form czas.", sum(r["czas"] for r in dp), "| przym.", sum(r["przym"] for r in dp),
          "| linii", sum(r["linii"] for r in dp), "| rozmiar kopii MB", round(sum(r["rozmiar"] for r in dp) / 1e6, 1))
    print("katalogow z poprawkami:", len(set(r["folder"] for r in dp)))
    print("petle>=60:", sum(1 for r in wyn if r.get("petla", 0) >= 60), "| pliki z U+FFFD:", sum(1 for r in wyn if r.get("fffd", 0) > 0), "| bez oryginalu w org:", sum(1 for r in wyn if not r.get("orig", True)))
    if ZAPISZ:
        print("ZAPIS:", dict(collections.Counter(r.get("zapis", "-") for r in dp)))
    print("KONIEC", flush=True)

if __name__ == "__main__":
    main()
