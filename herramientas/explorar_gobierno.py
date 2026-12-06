"""Diagnóstico: cómo informan los organismos del gobierno central y regional los
cargos de ministros, subsecretarios, SEREMIs, delegados presidenciales y
gobernadores regionales en los datos abiertos del Portal de Transparencia.

No escribe datos de la página: deja un informe en explorar/ para revisar a mano.
"""
from __future__ import annotations

import json
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from autoridades_locales import filas_csv, log, numero, periodo, plano, titulo  # noqa: E402

SALIDA = Path(__file__).resolve().parent.parent / "explorar"
CLAVES = ("ministr", "subsecretari", "secretario regional", "secretaria regional", "seremi",
          "delegad", "gobernador", "gobernadora")
ARCHIVOS = ("TA_PersonalPlanta.csv", "TA_PersonalContrata.csv", "TA_Otras_autoridades.csv")


def main():
    SALIDA.mkdir(exist_ok=True)
    informe = {}
    for archivo in ARCHIVOS:
        log(f"Leyendo {archivo}")
        cuenta = Counter()
        muestras = defaultdict(list)
        cabecera = None
        n, t0 = 0, time.time()
        try:
            for f in filas_csv(archivo):
                n += 1
                if cabecera is None:
                    cabecera = list(f.keys())
                    cols = [k for k in cabecera if k and re.search(r"cargo|estamento|funci|calificaci", k, re.I)]
                    log(f"  columnas: {cabecera}")
                    log(f"  columnas de cargo: {cols}")
                if n % 2_000_000 == 0:
                    log(f"  {n:,} filas, {time.time() - t0:.0f} s")
                todo = " | ".join(f.get(k) or "" for k in cols).lower()
                # filtro rápido sin normalizar; luego se confirma con el texto normalizado
                if not ("minist" in todo or "subsecret" in todo or "seremi" in todo or "regional" in todo
                        or "delegad" in todo or "gobernad" in todo):
                    continue
                todo = plano(todo)
                if not any(c in todo for c in CLAVES) or "ministro de fe" in todo:
                    continue
                org = f.get("organismo_nombre") or ""
                if plano(org).startswith(("municipalidad", "ilustre municipalidad", "corporacion", "servicio de salud")):
                    continue
                per = periodo(f)
                if not per:
                    continue
                clave = " || ".join([org] + [f"{k}={f.get(k)}" for k in cols])
                cuenta[clave] += 1
                if len(muestras[clave]) < 3:
                    muestras[clave].append({
                        "nombre": titulo(" ".join(x for x in (f.get("Nombres") or f.get("nombre_per"),
                                                             f.get("Paterno") or f.get("apellido_paterno"),
                                                             f.get("Materno") or f.get("apellido_materno")) if x)),
                        "region": f.get("region"), "periodo": per, "grado": f.get("grado_eus"),
                        "bruta": numero(f.get("remuneracionbruta_mensual") or f.get("renta_bruta_mensual")),
                        "liquida": numero(f.get("remuliquida_mensual") or f.get("renta_liquida")),
                        "codigo": f.get("organismo_codigo"),
                    })
        except Exception as e:  # noqa: BLE001
            log(f"  error en {archivo}: {e}")
        log(f"  {n:,} filas, {len(cuenta)} combinaciones, {time.time() - t0:.0f} s")
        informe[archivo] = {
            "columnas": cabecera,
            "combinaciones": [{"clave": k, "filas": v, "muestras": muestras[k]} for k, v in cuenta.most_common(3000)],
        }
    (SALIDA / "gobierno.json").write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    log("OK")


if __name__ == "__main__":
    main()
