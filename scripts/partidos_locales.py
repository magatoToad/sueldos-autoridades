"""Partido de alcaldes y concejales electos en 2024, desde el Servel.

Fuente: reportes públicos de resultados del Servel (Power BI), enlazados en
https://www.servel.cl/biblioteca-de-documentos/resultados-electorales-historicos/
Se consulta el mismo servicio que usa el reporte en el navegador y se piden
las autoridades electas con su comuna, partido y pacto.

Escribe data/partidos_locales.json. La página cruza estos datos con
alcaldes.json y concejales.json por comuna y nombre.
"""
from __future__ import annotations

import base64
import datetime as dt
import json
import sys
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
CLUSTER = "https://wabi-south-central-us-api.analysis.windows.net"
FUENTE = "https://www.servel.cl/biblioteca-de-documentos/resultados-electorales-historicos/"
UA = {"User-Agent": "Mozilla/5.0 (sueldos-autoridades; +https://magatotoad.github.io/sueldos-autoridades/)"}
REPORTES = {
    "alcaldes": "eyJrIjoiMDJjYjMwOTQtMDcxMS00MDI3LTg5MWYtMTllZmI3OGI5ZDBmIiwidCI6IjI0ODMxZWJlLWQyNmQtNGQzMC05ZmE4LWVmM2MwMjQzYjMyZSIsImMiOjR9",
    "concejales": "eyJrIjoiMDI2MThhYWQtOGE0ZC00MjY4LWFiNTMtZTFiZjU0YjA4ZmFmIiwidCI6IjI0ODMxZWJlLWQyNmQtNGQzMC05ZmE4LWVmM2MwMjQzYjMyZSIsImMiOjR9",
}


def log(*a):
    print(*a, flush=True)


def col(src, prop):
    return {"Column": {"Expression": {"SourceRef": {"Source": src}}, "Property": prop}}


def minimo(src, prop):
    return {"Aggregation": {"Expression": col(src, prop), "Function": 3}}


def decodificar(dsr: dict) -> list[list]:
    """Descomprime el formato DSR de Power BI a filas."""
    filas = []
    dicts = {}
    for ds in dsr.get("DS", []):
        dicts.update(ds.get("ValueDicts", {}))
        for ph in ds.get("PH", []):
            for fila in ph.get("DM0", []):
                if "S" in fila:
                    esquema = fila["S"]
                    previa = [None] * len(esquema)
                vals, rep, nul = iter(fila.get("C", [])), fila.get("R", 0), fila.get("Ø", 0)
                actual = []
                for i, s in enumerate(esquema):
                    if rep >> i & 1:
                        v = previa[i]
                    elif nul >> i & 1:
                        v = None
                    else:
                        v = next(vals, None)
                        if "DN" in s and isinstance(v, int):
                            v = dicts.get(s["DN"], [])[v]
                    actual.append(v)
                previa = actual
                filas.append(actual)
    return filas


def consultar(r: str, cols: list[tuple[str, dict]], desde: list[dict]) -> list[dict]:
    info = json.loads(base64.b64decode(r + "=" * (-len(r) % 4)))
    key = info["k"]
    h = {**UA, "X-PowerBI-ResourceKey": key, "Content-Type": "application/json"}
    mae = requests.get(f"{CLUSTER}/public/reports/{key}/modelsAndExploration?preferReadOnlySession=true",
                       headers=h, timeout=60).json()
    modelo = mae["models"][0]
    query = {"Version": 2, "From": desde,
             "Select": [{**expr, "Name": nombre} for nombre, expr in cols]}
    filas, token = [], None
    for _ in range(20):
        ventana = {"Count": 30000}
        if token:
            ventana["RestartTokens"] = token
        cuerpo = {"version": "1.0.0", "queries": [{"Query": {"Commands": [{"SemanticQueryDataShapeCommand": {
            "Query": query,
            "Binding": {"Primary": {"Groupings": [{"Projections": list(range(len(cols)))}]},
                        "DataReduction": {"DataVolume": 4, "Primary": {"Window": ventana}}, "Version": 1}}}]},
            "QueryId": "", "ApplicationContext": {"DatasetId": modelo["dbName"],
                                                  "Sources": [{"ReportId": mae["exploration"]["report"]["objectId"]}]}}],
            "cancelQueries": [], "modelId": modelo["id"]}
        resp = requests.post(f"{CLUSTER}/public/reports/querydata?synchronous=true", headers=h, json=cuerpo, timeout=180)
        resp.raise_for_status()
        data = resp.json()["results"][0]["result"]["data"]
        if "dsr" not in data:
            raise RuntimeError(json.dumps(data)[:1500])
        dsr = data["dsr"]
        if dsr.get("DataShapes"):
            raise RuntimeError(json.dumps(dsr["DataShapes"])[:1500])
        nuevas = decodificar(dsr)
        filas += nuevas
        token = next((ds.get("RT") for ds in dsr.get("DS", []) if ds.get("RT")), None)
        log(f"  {len(nuevas)} filas (acumulado {len(filas)})")
        if not token or not nuevas:
            break
    nombres = [n for n, _ in cols]
    return [dict(zip(nombres, f)) for f in filas]


def suma(src, prop):
    return {"Aggregation": {"Expression": col(src, prop), "Function": 0}}


def electos(cargo: str) -> list[dict]:
    r = REPORTES[cargo]
    # 1) quiénes resultaron electos y en qué comuna (tabla de electos)
    a = consultar(r, [
        ("id", col("c", "can_id")),
        ("nombre", col("c", "can_nombre_completo")),
        ("comuna", col("m", "comuna_nombre")),
        ("region", col("m", "region_nombre")),
        ("votos", suma("f", "votos_total")),
    ], [{"Name": "c", "Entity": "DimCandidato", "Type": 0},
        {"Name": "f", "Entity": "FT_electos", "Type": 0},
        {"Name": "m", "Entity": "DimComuna", "Type": 0}])
    # 2) partido y pacto de cada candidatura (tabla de votos)
    cols = [("id", col("c", "can_id")),
            ("partido", col("p", "partido_nombre")),
            ("pacto", col("k", "pacto_lista_nombre")),
            ("votos", suma("v", "votos_total"))]
    desde = [{"Name": "c", "Entity": "DimCandidato", "Type": 0},
             {"Name": "v", "Entity": "FT_votos_todos", "Type": 0},
             {"Name": "p", "Entity": "DimPartido", "Type": 0},
             {"Name": "k", "Entity": "DimPacto", "Type": 0}]
    b = consultar(r, cols, desde)
    por_id = {}
    for f in b:
        por_id.setdefault(f["id"], []).append(f)
    multiples = sum(1 for v in por_id.values() if len(v) > 1)
    log(f"  candidaturas con partido: {len(por_id)}; con más de un partido: {multiples}")
    if multiples > len(por_id) * 0.02:
        raise RuntimeError("el partido no queda ligado a cada candidatura; revisar la consulta")
    salida, vistos = [], set()
    for f in a:
        if not f.get("nombre") or not f.get("comuna") or f["id"] in vistos:
            continue
        vistos.add(f["id"])
        p = (por_id.get(f["id"]) or [{}])[0]
        salida.append({"nombre": f["nombre"], "comuna": f["comuna"], "region": f.get("region"),
                       "partido": p.get("partido"), "pacto": p.get("pacto")})
    return salida


def main():
    res = {}
    for cargo, minimo_esperado in (("alcaldes", 300), ("concejales", 2000)):
        log(f"Servel: {cargo} electos 2024")
        res[cargo] = electos(cargo)
        log(f"  {len(res[cargo])} electos")
        for x in res[cargo][:3]:
            log("   ", x)
        if len(res[cargo]) < minimo_esperado:
            raise RuntimeError(f"muy pocos {cargo} ({len(res[cargo])}); no se publica")
    ahora = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    (DATA / "partidos_locales.json").write_text(json.dumps(
        {"generado": ahora, "fuente": FUENTE, "eleccion": "Elecciones municipales 2024", **res},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log("OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        sys.exit(1)
