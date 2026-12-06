"""Autoridades de gobierno central y regional en el personal de planta del
Portal de Transparencia: ministros, subsecretarios, SEREMIs, delegados
presidenciales y gobernadores regionales.

Lo usa autoridades_locales.py en la misma lectura del archivo de planta.
"""
from __future__ import annotations

import re

from autoridades_locales import numero, periodo, plano, region, titulo

# Lo que nunca es la autoridad titular aunque el texto la mencione
EXCLUIR = ("subrog", "suplente", "asesor", "gabinete", "secretaria de", "secretario de", "chofer",
           "conductor", "apoyo", "encargad", "jefe", "jefa", "profesional", "administrativ",
           "tecnic", "auxiliar", "ministro de fe", "ministra de fe", "coordinador", "coordinadora",
           "analista", "abogad", "periodista", "director", "directora", "consejer")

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
    org = plano(f.get("organismo_nombre"))
    if org.startswith(("municipalidad", "ilustre municipalidad", "corporacion")):
        return None
    cargo, est = plano(f.get("Tipo cargo")), plano(f.get("Tipo Estamento"))
    texto = f"{cargo} | {est}"
    if any(x in texto for x in EXCLUIR) or re.search(r"\(\s*s\s*\)|\bs\.\s*$", cargo):
        return None  # «(S)» = subrogante
    for cat, p in PATRONES.items():
        if p.search(cargo) or (not cargo and p.search(est)):
            if cat == "gobernadores" and not org.startswith("gobierno regional"):
                return None  # «gobernador» en otros organismos (p. ej. marítimo) no es el gobernador regional
            return cat
    return None


def ministerio_de(organismo: str) -> str:
    o = re.sub(r"\s*\(.*?\)\s*", " ", organismo or "").strip()
    return o


def registro(f, cat: str) -> dict | None:
    per = periodo(f)
    bruta = numero(f.get("remuneracionbruta_mensual"))
    if not per or not bruta:
        return None
    nombre = titulo(" ".join(x for x in (f.get("Nombres"), f.get("Paterno"), f.get("Materno")) if x))
    return {
        "codigo": f.get("organismo_codigo"),
        "organismo": ministerio_de(f.get("organismo_nombre")),
        "region": region(f.get("region")),
        "nombre": nombre,
        "cargo_informado": (f.get("Tipo cargo") or f.get("Tipo Estamento") or "").strip()[:120],
        "grado": (f.get("grado_eus") or "").strip() or None,
        "bruta": bruta,
        "liquida": numero(f.get("remuliquida_mensual")),
        "periodo": list(per),
        "_cat": cat,
    }
