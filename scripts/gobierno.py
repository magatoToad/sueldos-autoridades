"""Autoridades de gobierno central y regional en el personal de planta del
Portal de Transparencia: ministros, subsecretarios, SEREMIs, delegados
presidenciales y gobernadores regionales.

Lo usa autoridades_locales.py en la misma lectura del archivo de planta.
"""
from __future__ import annotations

import re

from autoridades_locales import numero, periodo, plano, region, titulo

# Lo que nunca es la autoridad titular aunque el cargo la mencione (se busca solo en el texto del cargo)
EXCLUIR = re.compile(r"\b(subrog\w*|suplente|asesor\w*|gabinete|chofer|conductor\w*|apoyo|encargad\w*|jef[ea]s?|"
                     r"profesional\w*|administrativ\w*|tecnic\w*|auxiliar\w*|coordinador\w*|analista|abogad\w*|"
                     r"periodista|director\w*|consejer[oa]s?|secretari[oa]s? (de|del) (gabinete|ministr\w*|subsecretari\w*)|"
                     r"(ministr[oa]|secretari[oa]) de fe|fe)\b|\(\s*s\s*\)|\(supl")
FIABLE = ("autoridad de gobierno", "jefe superior de servicio", "directivo", "exclusiva confianza")
PATRONES = {
    "ministros": re.compile(r"^(el |la )?ministr[oa]s?\b(?! de fe)"),
    "subsecretarios": re.compile(r"^(el |la )?subsecretari[oa]s?\b"),
    "seremis": re.compile(r"^(el |la )?(secretari[oa]s? regional(es)? ministerial(es)?|seremis?)\b"),
    "delegados": re.compile(r"^(el |la )?delegad[oa]s? presidencial(es)?\b"),
    "gobernadores": re.compile(r"^(el |la )?gobernador(a|es)?\b"),
}


def candidatos(cargo: str, estamento: str) -> list[str]:
    """Categorías que sugiere el texto (sin filtrar exclusiones), para el diagnóstico."""
    return [c for c, p in PATRONES.items() if p.search(plano(cargo)) or p.search(plano(estamento))]


def clasificar(f) -> str | None:
    cargo, est = plano(f.get("Tipo cargo")), plano(f.get("Tipo Estamento"))
    texto = cargo or est
    if not texto or EXCLUIR.search(texto) or "servicio exterior" in est:
        return None
    for cat, p in PATRONES.items():
        if p.search(texto):
            org = plano(f.get("organismo_nombre"))
            if org.startswith(("municipalidad", "ilustre municipalidad", "corporacion")):
                return None
            if cat == "gobernadores" and not org.startswith("gobierno regional"):
                return None  # «gobernador» en otros organismos (p. ej. marítimo) no es el gobernador regional
            return cat
    return None


ETIQUETA = {
    "ministros": ("Ministro", "Ministra"),
    "subsecretarios": ("Subsecretario", "Subsecretaria"),
    "seremis": ("Secretario regional ministerial", "Secretaria regional ministerial"),
    "delegados": ("Delegado presidencial", "Delegada presidencial"),
    "gobernadores": ("Gobernador regional", "Gobernadora regional"),
}
FEMENINO = re.compile(r"^(ministra|subsecretaria|secretaria regional|delegada|gobernadora)\b(?!\s*\()")


def organismo_de(nombre: str) -> str:
    o = re.sub(r"\s*\(.*?\)\s*", " ", nombre or "").strip()
    if plano(o).startswith(("seremi de salud", "secretaria regional ministerial de salud")):
        return "SEREMI de Salud"
    return o


def detalle_cargo(cat: str, cargo: str) -> str | None:
    """Lo que el cargo informado agrega a la etiqueta: el ministerio o el tipo de delegación."""
    c = titulo(cargo)
    if cat == "ministros":
        m = re.search(r"\b(de|del|de la|de las|secretari[oa] general de)\s+(.+)$", c, re.I)
        return m.group(0).strip() if m and not re.search(r"regi[oó]n", c, re.I) else None
    if cat == "subsecretarios":
        m = re.search(r"\b(de|del|de la|general de|general de la|para las)\s+(.+)$", c, re.I)
        return m.group(0).strip() if m else None
    return None


def registro(f, cat: str) -> dict | None:
    from autoridades_locales import extras_planta
    per = periodo(f)
    bruta = numero(f.get("remuneracionbruta_mensual"))
    if not per or not bruta:
        return None
    cargo_txt = (f.get("Tipo cargo") or f.get("Tipo Estamento") or "").strip()
    fem = bool(FEMENINO.search(plano(cargo_txt)))
    etiqueta = ETIQUETA[cat][1 if fem else 0]
    det = detalle_cargo(cat, cargo_txt)
    r = {
        "_cat": cat,
        "_prio": 2 if plano(f.get("Tipo Estamento")).startswith(FIABLE) else 1,
        "codigo": f.get("organismo_codigo"),
        "organismo": organismo_de(f.get("organismo_nombre")),
        "region": region(f.get("region")),
        "nombre": titulo(" ".join(x for x in (f.get("Nombres"), f.get("Paterno"), f.get("Materno")) if x)),
        "cargo": f"{etiqueta} {det}" if det else etiqueta,
        "grado": (f.get("grado_eus") or "").strip() or None,
        "bruta": bruta,
        "liquida": numero(f.get("remuliquida_mensual")),
        "periodo": list(per),
    }
    if cat == "delegados":
        r["tipo"] = "Provincial" if "provincial" in plano(cargo_txt) or "provincial" in plano(f.get("organismo_nombre")) else "Regional"
    r.update(extras_planta(f))
    return r


def clave(r: dict):
    # una persona por organismo; en SEREMIs, una por organismo y región
    return (r["_cat"], r["codigo"], r["region"] if r["_cat"] == "seremis" else None)


def mejor(actual, nuevo):
    """El mes más reciente; a igual mes, el estamento más fiable y luego el mayor monto."""
    if actual is None:
        return nuevo
    return max(actual, nuevo, key=lambda x: (tuple(x["periodo"]), x["_prio"], x["bruta"] or 0))


def procesar(elegidos: dict, limite: tuple[int, int]) -> dict[str, list[dict]]:
    from autoridades_locales import FICHA, completar
    salida = {c: [] for c in ETIQUETA}
    # una persona aparece una sola vez: si cambió de cargo u organismo, vale su registro más reciente
    por_persona: dict[tuple, dict] = {}
    for r in elegidos.values():
        k = (r["_cat"], plano(r["nombre"]), r["region"] if r["_cat"] == "seremis" else None)
        por_persona[k] = mejor(por_persona.get(k), r)
    elegidos = {i: r for i, r in enumerate(por_persona.values())}
    # mediana de cada cargo, para marcar montos de meses parciales
    medianas = {}
    for c in ETIQUETA:
        v = sorted(r["bruta"] for r in elegidos.values() if r["_cat"] == c and tuple(r["periodo"]) >= limite)
        medianas[c] = v[len(v) // 2] if v else 0
    for r in elegidos.values():
        if tuple(r["periodo"]) < limite:
            continue  # quien no aparece en los últimos meses ya no ocupa el cargo
        r = completar(dict(r))
        cat = r.pop("_cat")
        r["revisar"] = r["bruta"] < 0.7 * medianas[cat]  # muy bajo para el cargo: pago parcial o error
        r.pop("_prio", None)
        for k in [k for k, v in r.items() if v is None]:
            r.pop(k)
        r["fuente"] = FICHA.format(codigo=r["codigo"])
        salida[cat].append(r)
    for lista in salida.values():
        lista.sort(key=lambda x: (x.get("region", ""), x.get("organismo", ""), x["nombre"]))
    return salida
