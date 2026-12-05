import csv, collections, sys, io
f = open(sys.argv[1], encoding="latin-1", newline="")
r = csv.DictReader(f, delimiter=";")
print("columnas:", r.fieldnames)
est = collections.Counter(); per = collections.Counter(); ejemplos = {}
org_alc = collections.Counter()
n = 0
for row in r:
    n += 1
    e = (row.get("Tipo Estamento") or "").strip()
    est[e] += 1
    per[(row.get("anyo"), row.get("Mes"))] += 1
    k = e.lower()
    if ("alcald" in k or "consej" in k or "concejal" in k) and e not in ejemplos:
        ejemplos[e] = {c: row.get(c) for c in ["organismo_nombre","organismo_codigo","anyo","Mes","region","nombre_per","apellido_paterno","renta_bruta_mensual","renta_liquida","Tipo designación","observaciones","activado"]}
    if k == "alcalde" and row.get("anyo") == "2026":
        org_alc[row.get("organismo_nombre")] += 1
print("filas:", n)
print("estamentos top 40:"); [print(f"  {c:7d}  {e}") for e, c in est.most_common(40)]
print("periodos recientes:"); [print("  ", p, c) for p, c in sorted(per.items(), key=lambda x: (x[0][0] or "", x[0][1] or ""))[-15:]]
print("ejemplos:"); [print("  ", e, v) for e, v in ejemplos.items()]
print("organismos con alcalde 2026:", len(org_alc)); print(list(org_alc.items())[:10])
