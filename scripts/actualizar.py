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

# Asignaciones parlamentarias mensuales 2026 fijadas por el Consejo Resolutivo
# de Asignaciones Parlamentarias. No son sueldo: financian personal, asesorías
# y gastos de oficina, y se rinden. Son distintas para cada cámara.
#   - Personal de apoyo y asesorías: https://www.consejoresolutivo.cl/tipos-de-asignaciones/
#   - Gastos operacionales diputados: Oficio N°030/2026 del Consejo Resolutivo
#     (monto fijo + componente variable según distrito).
#   - Gastos operacionales senadores: monto base; el Senado indica que varía
#     según región y circunscripción.
ASIGNACIONES = {
    "vigencia": "2026",
    "fuente": "https://www.consejoresolutivo.cl/tipos-de-asignaciones/",
    "Senado": {
        "Personal de apoyo": 11_406_149,
        "Gastos operacionales": 8_221_723,
        "Asesorías externas": 4_448_223,
        "nota_gastos": "Monto base; varía según región y circunscripción",
    },
    "Cámara de Diputadas y Diputados": {
        "Personal de apoyo": 8_071_230,
        "Gastos operacionales": 6_048_371,
        "Asesorías externas": 1_229_273,
        "nota_gastos": "Monto fijo; se suman entre $365.202 y $1.339.073 según el distrito",
    },
}

# Parámetros para estimar la dieta líquida (diciembre de 2026). El líquido
# real de cada parlamentario varía según su AFP, plan de salud, ahorro
# voluntario y descuentos por inasistencia; este cálculo es una referencia.
LIQUIDO = {
    "uf": 41_450,             # UF a inicios de diciembre de 2026 (SII)
    "tope_uf": 90.0,          # tope imponible 2026 (Superintendencia de Pensiones)
    "afp": 0.1116,            # 10% + comisión promedio aprox. de las AFP
    "salud": 0.07,            # cotización legal de salud
    # tabla del impuesto único de 2ª categoría, diciembre 2026 (Circular SII N°42/2026)
    "tramos": [(982_827, 0, 0), (2_184_060, .04, 39_313.08), (3_640_100, .08, 126_675.48),
               (5_096_140, .135, 326_880.98), (6_552_180, .23, 811_014.28),
               (8_736_240, .304, 1_295_875.60), (22_568_620, .35, 1_697_742.64),
               (float("inf"), .40, 2_826_173.64)],
}


def liquido_estimado(bruto: int) -> int:
    imponible = min(bruto, LIQUIDO["tope_uf"] * LIQUIDO["uf"])
    cotiz = imponible * (LIQUIDO["afp"] + LIQUIDO["salud"])
    base = bruto - cotiz
    factor, rebaja = next((f, r) for hasta, f, r in LIQUIDO["tramos"] if base <= hasta)
    impuesto = max(0, base * factor - rebaja)
    return int(round(bruto - cotiz - impuesto, -3))


def asignaciones_de(camara: str) -> dict:
    a = ASIGNACIONES[camara]
    montos = {k: v for k, v in a.items() if isinstance(v, int)}
    return {"detalle": montos, "total": sum(montos.values())}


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


def montos(camara: str) -> dict:
    asig = asignaciones_de(camara)["total"]
    return {
        "dieta_bruta": DIETA["monto"],
        "dieta_liquida": liquido_estimado(DIETA["monto"]),
        "asignaciones": asig,
        "total_mensual": DIETA["monto"] + asig,
    }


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
        distrito = ""
        for nodo in periodo.iter():
            if local(nodo.tag) == "Distrito":
                distrito = texto(nodo, "Numero") or texto(nodo, "Id") or (nodo.text or "").strip()
                if distrito:
                    break
        salida[did] = {
            "id": f"D{did}",
            "camara": "Cámara de Diputadas y Diputados",
            "nombre": f"{nombres} {apellidos}".strip(),
            "apellidos": apellidos,
            "partido": "Independiente" if (partido or "Independientes") == "Independientes" else partido,
            "territorio": f"Distrito {distrito}" if distrito.isdigit() else None,
            **montos("Cámara de Diputadas y Diputados"),
            "enlaces": {
                "Gastos, personal y asesorías": CAMARA_FICHA.format(id=did),
            },
        }
    return list(salida.values())


def senadores() -> list[dict]:
    datos = json.loads((DATA / "senadores.json").read_text(encoding="utf-8"))
    salida = []
    for i, s in enumerate(datos["senadores"], 1):
        salida.append({
            "id": f"S{i}",
            "camara": "Senado",
            "nombre": s["nombre"],
            "apellidos": s["apellidos"],
            "partido": s["partido"],
            "territorio": f'Circunscripción {s["circunscripcion"]} · {s["region"]}',
            **montos("Senado"),
            "enlaces": {
                "Dieta bruta y líquida": DIETA["fuente"],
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
        "dieta": {**DIETA, "liquida_estimada": liquido_estimado(DIETA["monto"])},
        "asignaciones": {
            "vigencia": ASIGNACIONES["vigencia"],
            "fuente": ASIGNACIONES["fuente"],
            "Senado": {**asignaciones_de("Senado"), "nota": ASIGNACIONES["Senado"]["nota_gastos"]},
            "Cámara de Diputadas y Diputados": {
                **asignaciones_de("Cámara de Diputadas y Diputados"),
                "nota": ASIGNACIONES["Cámara de Diputadas y Diputados"]["nota_gastos"]},
        },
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
