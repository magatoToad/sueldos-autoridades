"""Alcaldes y consejeros regionales desde los datos abiertos del Portal de Transparencia.

Fuente: conjunto "Transparencia Activa (todos los organismos)" del Consejo para
la Transparencia (opendata.portaltransparencia.cl), archivos CSV publicados para
su reutilización:

  - TA_Otras_autoridades.csv  (~100 MB): dietas de autoridades. Aquí están los
    consejeros regionales y algunos alcaldes.
  - TA_PersonalPlanta.csv     (~9 GB): personal de planta. Aquí están la
    mayoría de los alcaldes. Se lee en streaming y solo se guardan las filas
    de alcaldes de municipalidades.

En la misma lectura del archivo de planta se extraen las autoridades de gobierno
central y regional (ministros, subsecretarios, SEREMIs, delegados presidenciales
y gobernadores regionales; ver gobierno.py).

Escribe data/alcaldes.json, data/consejeros.json, data/concejales.json,
data/gobierno.json y data/regionales.json.
"""
from __future__ import annotations

import csv
import datetime as dt
import io
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
BASE = "https://consejotransparencia.cl/transparencia_activa/datoabierto/archivos/"
FICHA = "https://www.portaltransparencia.cl/PortalPdT/pdtta/-/ta/{codigo}"
UA = {"User-Agent": "sueldos-autoridades/1.0 (+https://magatotoad.github.io/sueldos-autoridades/)"}

MESES = {m: i for i, m in enumerate(
    ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
     "septiembre", "octubre", "noviembre", "diciembre"], 1)}
EXCLUIR_ALCALDE = ("subrog", "secretar", "asesor", "gabinete", "chofer", "conductor",
                   "jefe", "jefa", "director", "administrador", "encargad", "apoyo", "suplente")

csv.field_size_limit(10**8)


def log(*a):
    print(*a, flush=True)


def plano(t: str) -> str:
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t.lower()).strip()


def numero(t: str) -> int | None:
    t = (t or "").strip().replace(".", "").replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return int(round(v)) if v > 0 else None


def titulo(t: str) -> str:
    menores = {"de", "del", "la", "las", "los", "y"}
    ps = [w.capitalize() for w in (t or "").lower().split()]
    return " ".join(w.lower() if i and w.lower() in menores else w for i, w in enumerate(ps))


def periodo(fila) -> tuple[int, int] | None:
    try:
        a = int(fila.get("anyo") or 0)
    except ValueError:
        return None
    m = MESES.get(plano(fila.get("Mes")))
    hoy = dt.date.today()
    if not m or a < hoy.year - 2 or (a, m) > (hoy.year, hoy.month):
        return None
    return a, m


def filas_csv(nombre: str):
    """Recorre un CSV remoto en streaming, sin guardarlo en disco."""
    for intento in range(3):
        try:
            with requests.get(BASE + nombre, headers=UA, stream=True, timeout=120) as r:
                r.raise_for_status()
                r.raw.decode_content = True
                texto = io.TextIOWrapper(r.raw, encoding="latin-1", newline="")
                yield from csv.DictReader(texto, delimiter=";")
                return
        except (requests.RequestException, OSError) as e:
            log(f"  reintento {intento + 1} {nombre}: {e}")
            time.sleep(30)
    raise RuntimeError(f"No se pudo descargar {nombre}")


def region(t: str) -> str:
    r = re.sub(r"^Regi[oó]n\s+(de\s+|del\s+)?", "", (t or "").strip(), flags=re.I)
    if "higgins" in r.lower():
        return "O'Higgins"
    if r.lower().startswith("magallanes"):
        return "Magallanes y la Antártica Chilena"
    if r.lower().startswith(("aysén", "aysen")):
        return "Aysén"
    return r


def comuna_de(organismo: str) -> str:
    return re.sub(r"^(Ilustre\s+)?Municipalidad\s+de\s+", "", organismo or "", flags=re.I).strip()


def es_alcalde(*campos: str) -> bool:
    # "Alcalde"/"Alcaldesa", pero no "Alcaldía" (personal de la unidad del alcalde)
    todos = " ".join(plano(c) for c in campos)
    if any(x in todos for x in EXCLUIR_ALCALDE):
        return False
    return any(re.match(r"alcalde(sa)?\b", plano(c)) for c in campos)


def prioridad(estamento: str) -> int:
    """Filas cuyo estamento también dice alcalde son más confiables."""
    return 2 if re.match(r"alcalde(sa)?\b", plano(estamento)) else 1


def registro_alcalde(f, cargo, nombre, bruta, liquida, per, prio=1):
    return {
        "_prio": prio,
        "codigo": f.get("organismo_codigo"),
        "comuna": comuna_de(f.get("organismo_nombre")),
        "region": region(f.get("region")),
        "nombre": nombre,
        "cargo": "Alcaldesa" if "alcaldesa" in plano(cargo) else "Alcalde",
        "bruta": bruta,
        "liquida": liquida,
        "periodo": list(per),
    }


def extras_planta(f) -> dict:
    """Montos que el municipio informa aparte del bruto mensual: remuneración
    adicional, bonos de incentivo, horas extra y viáticos. El bruto ya incluye
    las asignaciones del cargo (que se listan en el campo 'asignaciones')."""
    horas = sum(numero(f.get(c)) or 0 for c in ("Pago extra diurnas", "Pago extra nocturnas", "Pago extra festivas"))
    asig = re.sub(r"\s+", " ", (f.get("asignaciones") or "")).strip(" .;-")
    return {
        # algunos municipios ponen solo códigos internos, como "(42)(76)": no se muestran
        "asignaciones_txt": asig[:300] if re.search(r"[A-Za-zÁÉÍÓÚáéíóúñ]{4}", asig) else None,
        "adicional": numero(f.get("remu_adicional")),
        "bonos": numero(f.get("remu_bonoin")),
        "horas_extra": horas or None,
        "viaticos": numero(f.get("viaticos")),
    }


def completar(r: dict) -> dict:
    """Total del mes = bruto + lo informado aparte (sin viáticos, que son reembolsos)."""
    extra = sum(r.get(k) or 0 for k in ("adicional", "bonos", "horas_extra"))
    r["extras"] = extra or None
    r["total_bruto"] = (r["bruta"] or 0) + extra
    return r


def mejor(actual, nuevo):
    """Se queda con el periodo más reciente; a igual periodo, el mayor monto bruto."""
    if actual is None:
        return nuevo
    return max(actual, nuevo, key=lambda x: (tuple(x["periodo"]), x.get("_prio", 1), x["bruta"] or 0))


def main():
    import gobierno  # aquí y no arriba: gobierno.py usa funciones de este módulo
    autoridades: dict[tuple, dict] = {}
    rapido = ("minist", "subsecret", "seremi", "secretari", "delegad", "gobernad")
    alcaldes: dict[str, dict] = {}
    presidente = None
    consejeros: dict[tuple, dict] = {}
    concejales: dict[tuple, dict] = {}
    cargos_alcalde = Counter()

    # 1) Otras autoridades: consejeros regionales y algunos alcaldes
    log("Descargando TA_Otras_autoridades.csv")
    n = 0
    for f in filas_csv("TA_Otras_autoridades.csv"):
        n += 1
        per = periodo(f)
        if not per:
            continue
        org = f.get("organismo_nombre") or ""
        est = f.get("Tipo Estamento") or ""
        bruta = numero(f.get("renta_bruta_mensual"))
        nombre = titulo(" ".join(x for x in (f.get("nombre_per"), f.get("apellido_paterno"),
                                             f.get("apellido_materno")) if x))
        if plano(org).startswith("presidencia de la republica") and plano(est).startswith(("presidente", "presidenta")):
            if bruta:
                r = {
                    "codigo": f.get("organismo_codigo"),
                    "organismo": "Presidencia de la República",
                    "region": region(f.get("region")),
                    "nombre": nombre,
                    "cargo": "Presidenta de la República" if "presidenta" in plano(est) and "(a)" not in plano(est) else "Presidente de la República",
                    "bruta": bruta,
                    "liquida": numero(f.get("renta_liquida")),
                    "viaticos": numero(f.get("viaticos")),
                    "periodo": list(per),
                    "inicio": (f.get("fecha_inicargo") or "").strip() or None,
                    "termino": (f.get("fecha_fincargo") or "").strip() or None,
                    "designacion": (f.get("Tipo designación") or "").strip() or None,
                    "observaciones": re.sub(r"\s+", " ", f.get("observaciones") or "").strip()[:200] or None,
                }
                if presidente is None or tuple(r["periodo"]) >= tuple(presidente["periodo"]):
                    presidente = r
        elif plano(org).startswith("gobierno regional") and ("consej" in plano(est) or "presiden" in plano(est)):
            if not bruta:
                continue
            k = (f.get("organismo_codigo"), plano(nombre))
            consejeros[k] = mejor(consejeros.get(k), {
                "codigo": f.get("organismo_codigo"),
                "gore": org.split("(")[0].strip(),
                "region": region(f.get("region")),
                "nombre": nombre,
                "cargo": "Presidente(a) del Consejo" if "presiden" in plano(est) else "Consejero(a) regional",
                "bruta": bruta,
                "liquida": numero(f.get("renta_liquida")),
                "viaticos": numero(f.get("viaticos")),
                "periodo": list(per),
            })
        elif plano(org).startswith(("municipalidad", "ilustre municipalidad")) and "concejal" in plano(est):
            if not bruta:
                continue
            k = (f.get("organismo_codigo"), plano(nombre))
            concejales[k] = mejor(concejales.get(k), {
                "codigo": f.get("organismo_codigo"),
                "comuna": comuna_de(org),
                "region": region(f.get("region")),
                "nombre": nombre,
                "cargo": "Concejala" if "concejala" in plano(est) else "Concejal",
                "bruta": bruta,
                "liquida": numero(f.get("renta_liquida")),
                "viaticos": numero(f.get("viaticos")),
                "periodo": list(per),
            })
        elif plano(org).startswith(("municipalidad", "ilustre municipalidad")) and es_alcalde(est):
            if bruta:
                cargos_alcalde["otras:" + est] += 1
                r = registro_alcalde(f, est, nombre, bruta, numero(f.get("renta_liquida")), per, 2)
                r["viaticos"] = numero(f.get("viaticos"))
                alcaldes[r["codigo"]] = mejor(alcaldes.get(r["codigo"]), r)
    log(f"  {n} filas; {len(consejeros)} consejeros, {len(concejales)} concejales, {len(alcaldes)} alcaldes; "
        f"presidente: {presidente['nombre'] + ' ' + str(presidente['periodo']) if presidente else 'no encontrado'}")

    # 2) Personal de planta: la mayoría de los alcaldes (archivo de ~9 GB)
    log("Leyendo TA_PersonalPlanta.csv en streaming (puede tardar)")
    n, t0 = 0, time.time()
    for f in filas_csv("TA_PersonalPlanta.csv"):
        n += 1
        if n % 2_000_000 == 0:
            log(f"  {n:,} filas, {len(alcaldes)} alcaldes, {time.time() - t0:.0f} s")
        org = f.get("organismo_nombre") or ""
        est, cargo = f.get("Tipo Estamento") or "", f.get("Tipo cargo") or ""
        if not org.lower().lstrip().startswith(("municipalidad", "ilustre municipalidad")):
            bajo = (cargo + " " + est).lower()
            if any(x in bajo for x in rapido) and (cat := gobierno.clasificar(f)):
                if r := gobierno.registro(f, cat):
                    k = gobierno.clave(r)
                    autoridades[k] = gobierno.mejor(autoridades.get(k), r)
            continue
        if not es_alcalde(cargo, est):
            continue
        per = periodo(f)
        bruta = numero(f.get("remuneracionbruta_mensual"))
        if not per or not bruta:
            continue
        cargos_alcalde["planta:" + cargo + " / " + est] += 1
        nombre = titulo(" ".join(x for x in (f.get("Nombres"), f.get("Paterno"), f.get("Materno")) if x))
        r = registro_alcalde(f, cargo or est, nombre, bruta, numero(f.get("remuliquida_mensual")), per, prioridad(est))
        r["grado"] = (f.get("grado_eus") or "").strip() or None
        r.update(extras_planta(f))
        alcaldes[r["codigo"]] = mejor(alcaldes.get(r["codigo"]), r)
    log(f"  {n:,} filas leídas en {time.time() - t0:.0f} s")
    log("Cargos reconocidos como alcalde (top 15):")
    for c, k in cargos_alcalde.most_common(15):
        log(f"  {k:6d}  {c}")

    # Gobierno central y regional: se publica aunque falle lo municipal
    hoy = dt.date.today()
    ahora = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    fuente = "https://opendata.portaltransparencia.cl/dataset/transparencia-activa-publicada-en-el-portal"
    # solo quien aparece en los últimos 8 meses
    m = hoy.year * 12 + hoy.month - 1 - 8
    gob = gobierno.procesar(autoridades, (m // 12, m % 12 + 1))
    log("Gobierno: " + ", ".join(f"{len(v)} {k}" for k, v in gob.items()))
    if presidente:
        presidente["fuente"] = FICHA.format(codigo=presidente["codigo"])
        presidente = {k: v for k, v in presidente.items() if v is not None}
    # se publican por separado: si un grupo viene incompleto se conservan los datos del mes anterior
    if len(gob["ministros"]) >= 10 and len(gob["subsecretarios"]) >= 15:
        (DATA / "gobierno.json").write_text(json.dumps(
            {"generado": ahora, "fuente": fuente,
             "presidente": [x for x in [presidente] if x and tuple(x["periodo"]) >= (m // 12, m % 12 + 1)],
             "ministros": gob["ministros"], "subsecretarios": gob["subsecretarios"]},
            ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        log("AVISO: pocos ministros o subsecretarios; no se actualiza gobierno.json")
    if len(gob["seremis"]) >= 80 and len(gob["gobernadores"]) >= 8:
        (DATA / "regionales.json").write_text(json.dumps(
            {"generado": ahora, "fuente": fuente, "gobernadores": gob["gobernadores"],
             "delegados": gob["delegados"], "seremis": gob["seremis"]},
            ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        log("AVISO: pocos SEREMIs o gobernadores; no se actualiza regionales.json")

    # Solo datos de los últimos 12 meses (evita mostrar autoridades de periodos anteriores)
    limite = (hoy.year - 1, hoy.month)
    lista_a = sorted((a for a in alcaldes.values() if tuple(a["periodo"]) >= limite),
                     key=lambda x: (x["region"], x["comuna"]))
    for a in lista_a:
        a.pop("_prio", None)
        completar(a)
        # bajo el mínimo legal de un alcalde grado 6: probable pago parcial o error de carga
        a["revisar"] = a["bruta"] < 3_000_000
    # Consejeros y concejales: solo el mes más reciente informado por cada organismo
    # (el mes más reciente con un mínimo de personas, para no quedarse con una carga parcial)
    def ultimo_mes(personas: dict, minimo: int) -> list[dict]:
        conteo = Counter((c["codigo"], tuple(c["periodo"])) for c in personas.values())
        ultimo = {}
        for (cod, per), k in conteo.items():
            if k >= minimo:
                ultimo[cod] = max(ultimo.get(cod, (0, 0)), per)
        return [c for c in personas.values()
                if tuple(c["periodo"]) == ultimo.get(c["codigo"]) and tuple(c["periodo"]) >= limite]

    lista_c = sorted(ultimo_mes(consejeros, 5), key=lambda x: (x["region"], x["nombre"]))
    lista_k = sorted(ultimo_mes(concejales, 3), key=lambda x: (x["region"], x["comuna"], x["nombre"]))
    for k in lista_k:
        # el mínimo legal es 7,8 UTM (~$540.000); montos muy bajos son errores de carga del municipio
        k["revisar"] = k["bruta"] < 400_000
    for x in lista_a + lista_c + lista_k:
        for k in [k for k, v in x.items() if v is None]:
            x.pop(k)  # sin campos vacíos para aligerar los archivos
        x["fuente"] = FICHA.format(codigo=x["codigo"])
    log(f"Resultado: {len(lista_a)} alcaldes, {len(lista_c)} consejeros regionales, {len(lista_k)} concejales")

    if len(lista_a) < 50 or len(lista_c) < 50 or len(lista_k) < 300:
        raise RuntimeError("muy pocos registros; no se publica")

    (DATA / "alcaldes.json").write_text(json.dumps(
        {"generado": ahora, "fuente": fuente, "total_comunas": 345, "alcaldes": lista_a},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "consejeros.json").write_text(json.dumps(
        {"generado": ahora, "fuente": fuente, "consejeros": lista_c},
        ensure_ascii=False, indent=1), encoding="utf-8")
    (DATA / "concejales.json").write_text(json.dumps(
        {"generado": ahora, "fuente": fuente,
         "comunas": len({k["codigo"] for k in lista_k}), "concejales": lista_k},
        ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    log("OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        sys.exit(1)
