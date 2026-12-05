"""Arma data/parlamentarios.json solo con datos públicos y verificables.

Fuentes:
  - Diputados: API de datos abiertos de la Cámara (opendata.camara.cl),
    descargada automáticamente cada mes.
  - Senadores: data/senadores.json, copiado a mano desde senado.cl.
  - Dieta: monto vigente publicado por el Senado (constante DIETA más abajo).

El Senado y la Cámara no permiten consultas automáticas a sus páginas de
transparencia, por lo que los montos de gastos y personal de apoyo se enlazan
a la ficha oficial de cada parlamentario en vez de copiarse.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"

# Dieta parlamentaria bruta mensual vigente desde el 11-03-2026, según
# https://www.senado.cl/transparencia/dietas . Es la misma para diputados y
# senadores (art. 62 de la Constitución). Revisar si cambia.
DIETA = {
    "monto": 8_239_091,
    "vigente_desde": "2026-03-11",
    "fuente": "https://www.senado.cl/transparencia/dietas",
}

OPENDATA = (
    "https://opendata.camara.cl/camaradiputados/WServices/"
    "WSDiputado.asmx/retornarDiputadosPeriodoActual"
)
CAMARA_FICHA = "https://www.camara.cl/diputados/detalle/gastosoperacionales.aspx?prmId={id}"
SENADO_GASTOS = "https://www.senado.cl/transparencia/gastos-operacionales-senadores"
SENADO_APOYO = "https://www.senado.cl/personal-de-apoyo"


def log(*a):
    print(*a, flush=True)


def titulo(t: str) -> str:
    """'GARCÍA DE LA FUENTE' -> 'García de la Fuente' (los nombres vienen en mayúsculas)."""
    menores = {"de", "del", "la", "las", "los", "y", "van", "von"}
    palabras = [w.capitalize() for w in t.lower().split()]
    return " ".join(w.lower() if i and w.lower() in menores else w for i, w in enumerate(palabras))


def local(tag: str) -> str:
    return tag.split("}")[-1]


def hijo(e, nombre):
    for h in e:
        if local(h.tag) == nombre:
            return h
    return None


def texto(e, nombre) -> str:
    h = hijo(e, nombre)
    return (h.text or "").strip() if h is not None and h.text else ""


def diputados() -> list[dict]:
    r = requests.get(OPENDATA, timeout=90, headers={"User-Agent": "sueldos-autoridades/1.0"})
    r.raise_for_status()
    raiz = ET.fromstring(r.content)
    salida = {}
    for periodo in raiz.iter():
        if local(periodo.tag) != "DiputadoPeriodo":
            continue
        d = hijo(periodo, "Diputado")
        if d is None:
            continue
        did = texto(d, "Id")
        nombres = titulo(" ".join(x for x in (texto(d, "Nombre"), texto(d, "Nombre2")) if x))
        apellidos = titulo(" ".join(x for x in (texto(d, "ApellidoPaterno"), texto(d, "ApellidoMaterno")) if x))

        # Militancia vigente hoy (la API pone como término el fin del periodo
        # legislativo); si ninguna está vigente, la más reciente.
        hoy = dt.date.today().isoformat()
        vigente, ultima = None, (None, "")
        mil = hijo(d, "Militancias")
        for m in (mil if mil is not None else []):
            fin, ini = texto(m, "FechaTermino")[:10], texto(m, "FechaInicio")[:10]
            p = hijo(m, "Partido")
            nombre_p = texto(p, "Nombre") if p is not None else ""
            if not nombre_p:
                continue
            if ini <= hoy and (not fin or fin >= hoy):
                vigente = nombre_p
            if ini >= ultima[1]:
                ultima = (nombre_p, ini)
        partido = vigente or ultima[0]
        salida[did] = {
            "id": f"D{did}",
            "camara": "Cámara de Diputadas y Diputados",
            "nombre": f"{nombres} {apellidos}".strip(),
            "apellidos": apellidos,
            "partido": partido or "Independiente",
            "territorio": None,
            "dieta_bruta": DIETA["monto"],
            "enlaces": {
                "Gastos operacionales, personal de apoyo y asesorías": CAMARA_FICHA.format(id=did),
            },
        }
    return list(salida.values())


def senadores() -> list[dict]:
    datos = json.loads((DATA / "senadores.json").read_text(encoding="utf-8"))
    salida = []
    for i, s in enumerate(datos["senadores"], 1):
        partes = s["nombre"].split()
        salida.append({
            "id": f"S{i}",
            "camara": "Senado",
            "nombre": s["nombre"],
            "apellidos": " ".join(partes[-2:]) if len(partes) > 2 else s["nombre"],
            "partido": s["partido"],
            "territorio": f'Circunscripción {s["circunscripcion"]} · {s["region"]}',
            "dieta_bruta": DIETA["monto"],
            "enlaces": {
                "Dieta mensual (bruta y líquida)": DIETA["fuente"],
                "Gastos operacionales": SENADO_GASTOS,
                "Personal de apoyo": SENADO_APOYO,
            },
        })
    return salida


def main():
    dip = diputados()
    log(f"Cámara (opendata): {len(dip)} diputados")
    if len(dip) < 140:
        raise RuntimeError(f"lista de diputados incompleta ({len(dip)})")
    sen = senadores()
    log(f"Senado (lista manual): {len(sen)} senadores")

    ahora = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    datos = {
        "generado": ahora,
        "dieta": DIETA,
        "parlamentarios": sen + dip,
    }
    (DATA / "parlamentarios.json").write_text(
        json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "meta.json").write_text(json.dumps({
        "ultima_revision": ahora,
        "diputados": len(dip),
        "senadores": len(sen),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    log("OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        sys.exit(1)
