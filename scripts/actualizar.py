"""Actualiza los datos de dietas y asignaciones de parlamentarios de Chile.

Fuentes oficiales:
  - Senado: API pública de transparencia activa (web-back.senado.cl)
  - Cámara de Diputadas y Diputados: páginas de transparencia de camara.cl
    y API de datos abiertos (opendata.camara.cl)

Escribe data/parlamentarios.json, data/meta.json y una copia mensual en
data/historico/AAAA-MM.json. Si los datos vienen incompletos, termina con error
para no publicar una página vacía.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

import requests
from bs4 import BeautifulSoup

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
HIST = DATA / "historico"

UA = "sueldos-autoridades/1.0 (+https://github.com; datos de transparencia activa)"
PAUSA = 0.8  # segundos entre peticiones a camara.cl

SENADO_API = "https://web-back.senado.cl/api/transparency"
CAMARA = "https://www.camara.cl"
CAMARA_OPENDATA = (
    "https://opendata.camara.cl/camaradiputados/WServices/"
    "WSDiputado.asmx/retornarDiputadosPeriodoActual"
)
TRASPASO = "TRASPASO DESDE GASTOS OPERACIONALES"
# Dieta parlamentaria vigente desde el 11-03-2026 según senado.cl/transparencia/dietas.
# Revisar y actualizar a mano si cambia.
DIETA_RESPALDO = 8_239_091

s = requests.Session()
s.headers["User-Agent"] = UA


def log(*a):
    print(*a, flush=True)


def monto(txt: str) -> int:
    d = re.sub(r"[^\d-]", "", txt or "")
    return int(d) if d not in ("", "-") else 0


def norm(txt: str) -> str:
    t = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z ]", "", t.lower()).strip()


def get(url, **kw):
    for intento in range(4):
        try:
            r = s.get(url, timeout=60, **kw)
            if r.status_code in (401, 403, 404):
                raise RuntimeError(f"{r.status_code} en {url[:90]} (el sitio rechazó la consulta)")
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            log(f"  reintento {intento + 1} GET {url[:90]}: {e}")
            time.sleep(5 * (intento + 1))
    raise RuntimeError(f"No se pudo obtener {url}")


def post(url, data):
    for intento in range(4):
        try:
            r = s.post(url, data=data, timeout=60)
            r.raise_for_status()
            return r
        except requests.RequestException as e:
            log(f"  reintento {intento + 1} POST {url[:90]}: {e}")
            time.sleep(5 * (intento + 1))
    raise RuntimeError(f"No se pudo enviar {url}")


# ---------------------------------------------------------------- Senado

def senado_ultimo_periodo(endpoint: str) -> tuple[int, int]:
    r = get(
        f"{SENADO_API}/available-periods",
        params={"pagination[limit]": 1000, "filters[endpoint][$eq]": endpoint},
    ).json()
    filas = r.get("data", {})
    filas = filas.get("data", filas) if isinstance(filas, dict) else filas
    periodos = [(f.get("attributes", f)["ano"], f.get("attributes", f)["mes"]) for f in filas]
    if not periodos:
        raise RuntimeError(f"Senado sin periodos para {endpoint}")
    return max(periodos)


def senado_todo(ruta: str, ano: int, mes: int) -> list[dict]:
    filas, pagina = [], 1
    while True:
        r = get(
            f"{SENADO_API}/{ruta}",
            params={
                "filters[ano][$eq]": ano,
                "filters[mes][$eq]": mes,
                "pagination[pageSize]": 500,
                "pagination[page]": pagina,
            },
        ).json()
        bloque = r["data"]["data"]
        filas += [f.get("attributes", f) for f in bloque]
        meta = r["data"].get("meta", {}).get("pagination", {})
        if pagina >= meta.get("pageCount", 1) or not bloque:
            return filas
        pagina += 1


def senado() -> tuple[list[dict], dict]:
    ad, md = senado_ultimo_periodo("dietas")
    log(f"Senado: dietas {md}/{ad}")
    dietas = senado_todo("diet", ad, md)
    log(f"Senado: {len(dietas)} dietas descargadas")

    # Los gastos operacionales son opcionales: si el Senado no los entrega,
    # se publican igual las dietas.
    gastos, ag, mg = [], None, None
    try:
        ag, mg = senado_ultimo_periodo("gastos-operacionales-senadores")
        gastos = senado_todo("expenses/senator-Operational-expenses", ag, mg)
        log(f"Senado: gastos operacionales {mg}/{ag} ({len(gastos)} filas)")
    except Exception as e:  # noqa: BLE001
        log(f"AVISO Senado: no se pudieron obtener los gastos operacionales ({e})")
        ag = mg = None

    por_id: dict[int, dict] = {}
    for d in dietas:
        uid = d["unidad_ejecutora"]
        por_id[uid] = {
            "id": f"S{uid}",
            "camara": "Senado",
            "nombre": f'{d["nombre"]} {d["appaterno"]} {d["apmaterno"] or ""}'.strip().title(),
            "apellidos": f'{d["appaterno"]} {d["apmaterno"] or ""}'.strip().title(),
            "partido": None,
            "dieta_bruta": d["dieta"],
            "dieta_liquida": d["saldo"],
            "gastos_operacionales": 0 if mg else None,
            "gastos_detalle": {},
            "personal_apoyo": None,
            "personal_apoyo_n": None,
            "fuente": "https://www.senado.cl/transparencia/dietas",
        }
    for g in gastos:
        p = por_id.get(g["unidad_ejecutora"])
        if not p:
            continue
        concepto = (g["gastos_operacionales"] or "").strip().upper()
        valor = int(g["monto"] or 0)
        p["gastos_detalle"][concepto] = p["gastos_detalle"].get(concepto, 0) + valor
        if not concepto.startswith(TRASPASO):
            p["gastos_operacionales"] += valor

    periodos = {"dieta": [ad, md], "gastos": [ag, mg] if mg else None}
    return list(por_id.values()), periodos


# ---------------------------------------------------------------- Cámara

def formulario(html: str) -> tuple[dict, BeautifulSoup]:
    sopa = BeautifulSoup(html, "html.parser")
    datos = {}
    for i in sopa.select("form input[type=hidden]"):
        if i.get("name"):
            datos[i["name"]] = i.get("value", "")
    for sel in sopa.select("form select"):
        op = sel.find("option", selected=True) or sel.find("option")
        if sel.get("name") and op is not None:
            datos[sel["name"]] = op.get("value", "")
    return datos, sopa


def nombre_select(sopa: BeautifulSoup, sufijo: str) -> str | None:
    sel = sopa.find("select", attrs={"name": re.compile(re.escape(sufijo) + "$")})
    return sel["name"] if sel else None


def opciones(sopa: BeautifulSoup, sufijo: str) -> list[tuple[str, str]]:
    sel = sopa.find("select", attrs={"name": re.compile(re.escape(sufijo) + "$")})
    if not sel:
        return []
    return [(o.get("value", ""), o.get_text(strip=True)) for o in sel.find_all("option")]


def camara_pagina_mes(pagina: str, prm_id: str, ano: int, mes: int) -> BeautifulSoup | None:
    """Abre una página de detalle y hace el postback del año y mes pedidos."""
    url = f"{CAMARA}/diputados/detalle/{pagina}?prmId={prm_id}"
    datos, sopa = formulario(get(url).text)
    time.sleep(PAUSA)
    sel_ano, sel_mes = nombre_select(sopa, "ddlAno"), nombre_select(sopa, "ddlMes")
    if not sel_ano or not sel_mes:
        return None

    if datos.get(sel_ano) != str(ano):
        if str(ano) not in [v for v, _ in opciones(sopa, "ddlAno")]:
            return None
        datos.update({"__EVENTTARGET": sel_ano, "__EVENTARGUMENT": "", sel_ano: str(ano)})
        datos, sopa = formulario(post(url, datos).text)
        time.sleep(PAUSA)

    if str(mes) not in [v for v, _ in opciones(sopa, "ddlMes")]:
        return None
    datos.update({"__EVENTTARGET": sel_mes, "__EVENTARGUMENT": "", sel_ano: str(ano), sel_mes: str(mes)})
    _, sopa = formulario(post(url, datos).text)
    time.sleep(PAUSA)
    return sopa


def tabla(sopa: BeautifulSoup | None) -> list[list[str]]:
    if sopa is None:
        return []
    t = sopa.find("table")
    if not t:
        return []
    filas = []
    for tr in t.find_all("tr"):
        celdas = [c.get_text(" ", strip=True) for c in tr.find_all("td")]
        if any(celdas):
            filas.append(celdas)
    return filas


def gastos_camara(sopa) -> tuple[int, dict] | None:
    filas = tabla(sopa)
    if not filas:
        return None
    detalle, total = {}, 0
    for f in filas:
        if len(f) < 2 or f[0].upper().startswith("TOTAL"):
            continue
        concepto, valor = f[0].strip().upper(), monto(f[-1])
        detalle[concepto] = detalle.get(concepto, 0) + valor
        if not concepto.startswith(TRASPASO):
            total += valor
    return total, detalle


def personal_camara(sopa) -> tuple[int, int, dict] | None:
    filas = tabla(sopa)
    if not filas:
        return None
    # columnas: Tipo | (vacía) | Nombre | Cargo | Sueldo | Cargo SERVEL | Cese
    cab = [c.get_text(" ", strip=True).lower() for c in sopa.find("table").find_all("th")]
    col = cab.index("sueldo") if "sueldo" in cab else None
    total, n, por_cargo = 0, 0, {}
    for f in filas:
        if col is not None and col < len(f) and re.fullmatch(r"[\d.]+", f[col] or ""):
            i = col
        else:
            nums = [k for k, c in enumerate(f) if re.fullmatch(r"\d{1,3}(\.\d{3})+", c or "")]
            if not nums:
                continue
            i = nums[0]
        valor = monto(f[i])
        cargo = (f[i - 1] if i >= 1 else "Sin cargo").strip().title() or "Sin cargo"
        total += valor
        n += 1
        por_cargo[cargo] = por_cargo.get(cargo, 0) + 1
    return total, n, por_cargo


def camara_partidos() -> dict[str, str]:
    """Mapa nombre normalizado -> partido vigente, desde la API de datos abiertos."""
    try:
        xml = get(CAMARA_OPENDATA).content
    except RuntimeError:
        return {}
    raiz = ET.fromstring(xml)
    ns = {"c": raiz.tag.split("}")[0].strip("{")} if raiz.tag.startswith("{") else {}
    pre = "c:" if ns else ""
    salida = {}
    for dp in raiz.iter(f"{{{ns['c']}}}Diputado" if ns else "Diputado"):
        def t(tag):
            e = dp.find(f"{pre}{tag}", ns)
            return (e.text or "").strip() if e is not None else ""
        clave = norm(f'{t("ApellidoPaterno")} {t("Nombre")}')
        partido = ""
        militancias = dp.findall(f"{pre}Militancias/{pre}Militancia", ns)
        for m in militancias:
            fin = m.find(f"{pre}FechaTermino", ns)
            nom = m.find(f"{pre}Partido/{pre}Nombre", ns)
            if nom is not None and (fin is None or not (fin.text or "").strip()):
                partido = (nom.text or "").strip()
        if not partido and militancias:
            nom = militancias[-1].find(f"{pre}Partido/{pre}Nombre", ns)
            partido = (nom.text or "").strip() if nom is not None else ""
        salida[clave] = partido or "Independiente"
    return salida


def camara_periodo_disponible(prm_id: str) -> tuple[int, int]:
    hoy = dt.date.today()
    a, m = hoy.year, hoy.month
    for _ in range(8):
        m -= 1
        if m == 0:
            a, m = a - 1, 12
        if gastos_camara(camara_pagina_mes("gastosoperacionales.aspx", prm_id, a, m)):
            return a, m
    raise RuntimeError("La Cámara no tiene gastos operacionales publicados en los últimos 8 meses")


def camara(dieta_bruta: int) -> tuple[list[dict], list[int]]:
    _, sopa = formulario(get(f"{CAMARA}/diputados/detalle/gastosoperacionales.aspx").text)
    lista = [(v, t) for v, t in opciones(sopa, "ddlDiputados") if v.isdigit()]
    log(f"Cámara: {len(lista)} diputados en la lista")
    if len(lista) < 140:
        raise RuntimeError(f"Lista de diputados incompleta ({len(lista)})")

    ano, mes = camara_periodo_disponible(lista[0][0])
    log(f"Cámara: periodo con datos {mes}/{ano}")
    partidos = camara_partidos()

    salida = []
    for i, (prm_id, etiqueta) in enumerate(lista, 1):
        apellido, _, nombre = etiqueta.partition(",")
        g = gastos_camara(camara_pagina_mes("gastosoperacionales.aspx", prm_id, ano, mes))
        p = personal_camara(camara_pagina_mes("personaldepoyo.aspx", prm_id, ano, mes))
        partido = partidos.get(norm(f"{apellido} {nombre}"))
        if partido is None:
            # coincidencia por primer apellido y primer nombre
            clave = norm(apellido).split(" ")[0] + " " + norm(nombre).split(" ")[0]
            partido = next((v for k, v in partidos.items() if k.startswith(clave)), None)
        salida.append({
            "id": f"D{prm_id}",
            "camara": "Cámara de Diputadas y Diputados",
            "nombre": f"{nombre.strip()} {apellido.strip()}".strip(),
            "apellidos": apellido.strip(),
            "partido": partido,
            "dieta_bruta": dieta_bruta,
            "dieta_liquida": None,
            "gastos_operacionales": g[0] if g else None,
            "gastos_detalle": g[1] if g else {},
            "personal_apoyo": p[0] if p else None,
            "personal_apoyo_n": p[1] if p else None,
            "personal_apoyo_cargos": p[2] if p else {},
            "fuente": f"{CAMARA}/diputados/detalle/gastosoperacionales.aspx?prmId={prm_id}",
        })
        if i % 10 == 0:
            log(f"  {i}/{len(lista)}")
    return salida, [ano, mes]


# ---------------------------------------------------------------- main

def main():
    # Si el Senado falla, se usa la dieta vigente publicada por el Senado
    # (DIETA_RESPALDO) y se sigue con la Cámara.
    senadores, periodo_senado = [], {"dieta": None, "gastos": None}
    try:
        senadores, periodo_senado = senado()
        if len(senadores) < 45:
            raise RuntimeError(f"solo {len(senadores)} senadores")
    except Exception as e:  # noqa: BLE001
        log(f"AVISO Senado: no se publican datos de senadores ({e})")
        senadores, periodo_senado = [], {"dieta": None, "gastos": None}
    dieta = max((p["dieta_bruta"] for p in senadores), default=DIETA_RESPALDO)

    # Si la Cámara falla, se publica igual lo del Senado.
    diputados, periodo_camara = [], None
    try:
        diputados, periodo_camara = camara(dieta)
        con_gastos = sum(1 for d in diputados if d["gastos_operacionales"] is not None)
        if con_gastos < 100:
            raise RuntimeError(f"solo {con_gastos} diputados con gastos operacionales")
    except Exception as e:  # noqa: BLE001
        log(f"AVISO Cámara: no se publican datos de diputados ({e})")
        diputados, periodo_camara = [], None

    if not senadores and not diputados:
        raise RuntimeError("ninguna fuente entregó datos")

    ahora = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    datos = {
        "generado": ahora,
        "periodos": {"senado": periodo_senado, "camara": {"gastos": periodo_camara}},
        "dieta_bruta": dieta,
        "parlamentarios": senadores + diputados,
    }
    DATA.mkdir(exist_ok=True)
    HIST.mkdir(exist_ok=True)
    texto = json.dumps(datos, ensure_ascii=False, indent=1)
    (DATA / "parlamentarios.json").write_text(texto, encoding="utf-8")
    (HIST / f"{ahora[:7]}.json").write_text(texto, encoding="utf-8")
    (DATA / "meta.json").write_text(json.dumps({
        "ultima_revision": ahora,
        "senadores": len(senadores),
        "diputados": len(diputados),
        "historico": sorted(p.stem for p in HIST.glob("*.json")),
    }, ensure_ascii=False, indent=1), encoding="utf-8")
    log(f"OK: {len(senadores)} senadores, {len(diputados)} diputados")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        log(f"ERROR: {e}")
        sys.exit(1)
