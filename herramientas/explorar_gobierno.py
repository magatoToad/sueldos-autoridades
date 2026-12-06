"""Diagnóstico de la clasificación de autoridades de gobierno (scripts/gobierno.py).

Recorre el personal de planta y de contrata y deja en explorar/informe.json:
  - los textos de cargo que sugieren una autoridad, aceptados o descartados;
  - los registros aceptados de cada categoría.
No modifica los datos publicados.
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from autoridades_locales import filas_csv, log, plano  # noqa: E402
import gobierno  # noqa: E402

SALIDA = Path(__file__).resolve().parent.parent / "explorar"
RAPIDO = ("minist", "subsecret", "seremi", "secretari", "delegad", "gobernad")


def tipo_org(org: str) -> str:
    o = plano(org)
    for p in ("ministerio", "subsecretaria", "gobierno regional", "delegacion", "servicio de gobierno interior",
              "servicio", "secretaria"):
        if o.startswith(p):
            return p
    return o[:40]


def main():
    SALIDA.mkdir(exist_ok=True)
    informe = {}
    for archivo in ("TA_PersonalPlanta.csv", "TA_PersonalContrata.csv"):
        log(f"Leyendo {archivo}")
        textos = Counter()
        aceptados = []
        n, t0 = 0, time.time()
        for f in filas_csv(archivo):
            n += 1
            if n % 5_000_000 == 0:
                log(f"  {n:,} filas, {time.time() - t0:.0f} s")
            bruto = ((f.get("Tipo cargo") or "") + " " + (f.get("Tipo Estamento") or "")).lower()
            if not any(r in bruto for r in RAPIDO):
                continue
            cands = gobierno.candidatos(f.get("Tipo cargo"), f.get("Tipo Estamento"))
            if not cands:
                continue
            cat = gobierno.clasificar(f)
            textos[(",".join(cands), cat or "-", tipo_org(f.get("organismo_nombre")),
                    (f.get("Tipo Estamento") or "").strip(), (f.get("Tipo cargo") or "").strip())] += 1
            if cat:
                r = gobierno.registro(f, cat)
                if r:
                    aceptados.append(r)
        log(f"  {n:,} filas, {len(textos)} textos, {len(aceptados)} aceptados, {time.time() - t0:.0f} s")
        por_cat = Counter(r["_cat"] for r in aceptados)
        log(f"  aceptados por categoría: {dict(por_cat)}")
        informe[archivo] = {
            "textos": [{"cand": k[0], "cat": k[1], "org": k[2], "estamento": k[3], "cargo": k[4], "filas": v}
                       for k, v in textos.most_common(1500)],
            "aceptados": aceptados,
        }
    (SALIDA / "informe.json").write_text(json.dumps(informe, ensure_ascii=False, indent=0), encoding="utf-8")
    log("OK")


if __name__ == "__main__":
    main()
