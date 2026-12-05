"""Exploración temporal de fuentes (se borra al terminar).

1) Reportes Power BI públicos del Servel (alcaldes y concejales 2024):
   descarga la estructura del reporte y prueba una consulta.
2) Columnas de los CSV del Portal de Transparencia (CPLT).

Escribe data/_explorar/*.json
"""
from __future__ import annotations

import base64
import csv
import io
import json
import re
import sys
import traceback
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
SALIDA = RAIZ / "data" / "_explorar"
SALIDA.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0 (sueldos-autoridades)"}

REPORTES = {
    "alcaldes": "eyJrIjoiMDJjYjMwOTQtMDcxMS00MDI3LTg5MWYtMTllZmI3OGI5ZDBmIiwidCI6IjI0ODMxZWJlLWQyNmQtNGQzMC05ZmE4LWVmM2MwMjQzYjMyZSIsImMiOjR9",
    "concejales": "eyJrIjoiMDI2MThhYWQtOGE0ZC00MjY4LWFiNTMtZTFiZjU0YjA4ZmFmIiwidCI6IjI0ODMxZWJlLWQyNmQtNGQzMC05ZmE4LWVmM2MwMjQzYjMyZSIsImMiOjR9",
}


def guardar(nombre, obj):
    (SALIDA / nombre).write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def cluster(tenant, key):
    intentos = []
    for url in (f"https://api.powerbi.com/public/routing/cluster/{tenant}",):
        try:
            r = requests.get(url, headers={**UA, "X-PowerBI-ResourceKey": key}, timeout=30)
            intentos.append({"url": url, "status": r.status_code, "body": r.text[:500]})
            if r.ok:
                u = r.json().get("FixedClusterUri", "")
                if u:
                    return u.rstrip("/").replace("-redirect", "-api").replace("global-", ""), intentos
        except Exception as e:  # noqa: BLE001
            intentos.append({"url": url, "error": str(e)})
    return "https://wabi-south-central-us-api.analysis.windows.net", intentos


def powerbi(nombre, r):
    info = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)))
    key, tenant = info["k"], info["t"]
    res = {"key": key, "tenant": tenant}
    base, res["routing"] = cluster(tenant, key)
    res["cluster"] = base
    h = {**UA, "X-PowerBI-ResourceKey": key, "Content-Type": "application/json"}
    r1 = requests.get(f"{base}/public/reports/{key}/modelsAndExploration?preferReadOnlySession=true", headers=h, timeout=60)
    res["mae_status"] = r1.status_code
    if not r1.ok:
        res["mae_body"] = r1.text[:2000]
        return res
    mae = r1.json()
    res["models"] = mae.get("models")
    visuales = []
    for sec in mae.get("exploration", {}).get("sections", []):
        for vc in sec.get("visualContainers", []):
            try:
                cfg = json.loads(vc.get("config", "{}"))
            except ValueError:
                continue
            sv = cfg.get("singleVisual", {})
            pq = sv.get("prototypeQuery")
            if not pq:
                continue
            visuales.append({"seccion": sec.get("displayName"), "tipo": sv.get("visualType"),
                             "select": [s.get("Name") for s in pq.get("Select", [])],
                             "prototypeQuery": pq})
    res["visuales"] = visuales
    # esquema conceptual
    model_id = (mae.get("models") or [{}])[0].get("id")
    try:
        r2 = requests.post(f"{base}/public/reports/conceptualschema", headers=h, timeout=60,
                           json={"modelIds": [model_id]})
        res["schema_status"] = r2.status_code
        if r2.ok:
            ents = []
            for s in r2.json().get("schemas", []):
                for e in s.get("schema", {}).get("Entities", []):
                    ents.append({"entidad": e.get("Name"),
                                 "columnas": [p.get("Name") for p in e.get("Properties", [])]})
            res["entidades"] = ents
        else:
            res["schema_body"] = r2.text[:1000]
    except Exception as e:  # noqa: BLE001
        res["schema_error"] = str(e)
    # prueba: la tabla con más columnas
    tablas = sorted(visuales, key=lambda v: -len(v["select"]))
    if tablas:
        pq = tablas[0]["prototypeQuery"]
        n = len(pq.get("Select", []))
        cuerpo = {"version": "1.0.0", "queries": [{"Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
            "Query": pq,
            "Binding": {"Primary": {"Groupings": [{"Projections": list(range(n))}]},
                        "DataReduction": {"DataVolume": 3, "Primary": {"Window": {"Count": 500}}}, "Version": 1}}}]},
            "QueryId": "", "ApplicationContext": {"DatasetId": (mae.get("models") or [{}])[0].get("dbName"),
                                                  "Sources": [{"ReportId": mae.get("exploration", {}).get("report", {}).get("objectId")}]}}],
            "cancelQueries": [], "modelId": model_id}
        r3 = requests.post(f"{base}/public/reports/querydata?synchronous=true", headers=h, json=cuerpo, timeout=120)
        res["query_status"] = r3.status_code
        res["query_body"] = r3.text[:20000]
    return res


def cplt():
    base = "https://consejotransparencia.cl/transparencia_activa/datoabierto/archivos/"
    res = {}
    for nombre, filtro in (("TA_Otras_autoridades.csv", None), ("TA_PersonalPlanta.csv", "alcalde")):
        with requests.get(base + nombre, headers=UA, stream=True, timeout=120) as r:
            r.raw.decode_content = True
            lector = csv.DictReader(io.TextIOWrapper(r.raw, encoding="latin-1", newline=""), delimiter=";")
            res[nombre] = {"columnas": lector.fieldnames, "ejemplos": []}
            for i, f in enumerate(lector):
                org = (f.get("organismo_nombre") or "").lower()
                texto = " ".join(str(v) for v in f.values()).lower()
                if "municipalidad" in org and (filtro is None and ("alcalde" in texto or "concejal" in texto)
                                               or filtro and re.search(r"\balcalde", texto)):
                    res[nombre]["ejemplos"].append(f)
                if len(res[nombre]["ejemplos"]) >= 6 or i > 3_000_000:
                    break
    return res


def main():
    for nombre, r in REPORTES.items():
        try:
            guardar(f"servel_{nombre}.json", powerbi(nombre, r))
        except Exception:  # noqa: BLE001
            guardar(f"servel_{nombre}.json", {"error": traceback.format_exc()})
    try:
        guardar("cplt_columnas.json", cplt())
    except Exception:  # noqa: BLE001
        guardar("cplt_columnas.json", {"error": traceback.format_exc()})
    print("OK")


if __name__ == "__main__":
    main()
    sys.exit(0)
