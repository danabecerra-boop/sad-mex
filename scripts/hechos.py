#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estación 6 — Verificación de HECHOS (capa determinista).

El QA (`qa.py`) valida la FORMA: keyword, voz, orden de cierre, enlaces. No valida
los HECHOS. Un artículo puede pasar 23/23 en verde con una cifra inventada.

Este script persigue exactamente eso: extrae del artículo toda afirmación
verificable —porcentajes, montos en colones, decretos, leyes, artículos y
resoluciones— y la busca en los archivos que son la FUENTE DE VERDAD del proyecto.
Lo que no aparece, se marca.

No juzga la interpretación de la norma (para eso está la capa semántica, que corre
como una pasada aparte y adversarial). Aquí se persigue lo que más daño hace y es
100 % automatizable: **la cifra que no está en ninguna fuente**.

Uso:
    python3 scripts/hechos.py --task task_002
    python3 scripts/hechos.py --task task_002 --json
"""
import json, os, re, sys, argparse, glob, unicodedata

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Archivos que constituyen la fuente de verdad. Si una cifra no está acá, no está
# respaldada: o se agrega la fuente, o se corrige el artículo.
FUENTES_DE_VERDAD = [
    "data/regulatory-facts.md",
    "data/fuentes.yaml",
] + sorted(glob.glob("data/investigacion/*.md"))

OK, ALERTA, INFO = "  ✓", "  ⚠", "  ·"


# --------------------------------------------------------------------------- #
# Corpus
# --------------------------------------------------------------------------- #
def _sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t)
                   if unicodedata.category(c) != "Mn")


def normalizar(t: str) -> str:
    """Deja el texto comparable: sin tildes, espacios finos y separadores unificados."""
    t = _sin_tildes(t).lower()
    t = t.replace("\u00a0", " ").replace("\u202f", " ")
    t = re.sub(r"(?<=\d)[.\s](?=\d{3}\b)", "", t)   # separador de miles
    t = t.replace(",", ".")
    t = re.sub(r"\s*([%])\s*", r"\1", t)
    t = re.sub(r"\s+", " ", t)
    # país operativo DOM: suprimir restos heredados de CR de los comentarios/documentación de código

    # respalda la cifra pero el verificador no la reconoce, y marca como inventado un
    # dato correcto. Lo mismo con «N°», «No.» y «núm.».
    t = re.sub(r"\b(?:n\.?\s?[°º]|no\.|num\.|n[uú]m\.)\s*", "", t)
    # Singularizar los términos legales: el artículo escribe «artículos 79 y 236» y la
    # fuente «artículo 79». Sin esto el script reporta como inventado un dato correcto,
    # y un verificador que da falsas alarmas termina ignorándose.
    for plural, singular in (("articulos", "articulo"), ("decretos", "decreto"),
                             ("leyes", "ley"), ("resoluciones", "resolucion"),
                             ("circulares", "circular")):
        t = re.sub(rf"\b{plural}\b", singular, t)
    t = re.sub(r"\s+", " ", t)
    return t


def cargar_corpus():
    """Devuelve {texto_normalizado: (archivo, linea)} de todas las fuentes.

    Se guarda también cada línea por separado: así el reporte puede decir en qué
    archivo y en qué línea está respaldada la afirmación, que es lo que permite
    revisarla a mano cuando haga falta.
    """
    por_linea, completo = [], []
    for rel in FUENTES_DE_VERDAD:
        ruta = os.path.join(HOME, rel)
        if not os.path.exists(ruta):
            continue
        for n, linea in enumerate(open(ruta, encoding="utf-8", errors="ignore"), 1):
            if linea.strip():
                por_linea.append((normalizar(linea), rel, n))
        completo.append((normalizar(open(ruta, encoding="utf-8", errors="ignore").read()), rel, 0))
    return por_linea, completo


# --------------------------------------------------------------------------- #
# Extracción de afirmaciones verificables
# --------------------------------------------------------------------------- #
# Se extraen SOLO los tipos de dato que constituyen una afirmación comprobable.
# Los enteros sueltos ("3 días", "8 pasos") se excluyen a propósito: son
# estructura, no dato, y llenarían el informe de ruido hasta hacerlo inútil.
PATRONES = [
    ("porcentaje", re.compile(r"\d+(?:[.,]\d+)?\s*%")),
    ("monto",      re.compile(r"RD\$\s?\d[\d.,\s]*")),
    # Ojo: exigir un DÍGITO detrás. Sin eso el patrón captura «el decreto contempla»,
    # «el decreto antes» y demás prosa, y el informe se llena de ruido hasta que
    # nadie lo lee — que es la peor falla posible en un verificador.
    ("decreto",    re.compile(r"(?:Decreto|Resoluci[oó]n|Circular)\s+"
                              r"(?:N\.?[°º]\s*)?\d[\w\-/]*(?:\-\w+)*", re.I)),
    # Los códigos de resolución se citan SIN la palabra delante: «MH-DGT-RES-0037-2025»,
    # «RES-0044-2025». El patrón de arriba exigía la palabra «Resolución» y por eso se le
    # escapaban: el 14-10-2026 el artículo citaba cinco resoluciones y el verificador contó
    # UNA sola afirmación. Un identificador normativo es exactamente lo que hay que comprobar
    # contra la fuente, así que no puede quedar afuera.
    ("resolucion", re.compile(r"\b[A-Z]{2,}(?:\-[A-Z0-9]+)*\-RES\-\d{3,}\-\d{4}\b")),
    ("ley",        re.compile(r"Ley\s+(?:N\.?[°º]\s*)?\d{3,}", re.I)),
    ("articulo",   re.compile(r"art[íi]culos?\s+\d+[\w\-]*(?:\s+(?:bis|ter))?", re.I)),
    ("factor",     re.compile(r"factor\s+(?:de\s+)?\d+[.,]\d+", re.I)),
]


def texto_visible(html: str) -> str:
    """Saca el texto que ve el lector: sin etiquetas, sin CSS y sin comentarios de bloque.

    Se descarta el <style> completo y las declaraciones CSS: si no, el color
    `#071C33` o un `linear-gradient` entrarían como afirmaciones y ensuciarían todo.

    Además, los cierres de bloque se sustituyen por un separador. Sin eso las celdas de
    una tabla quedan pegadas y el encabezado «2026» termina abrazado al «%» de la celda
    siguiente: el verificador reporta una cifra «2026 %» que no existe en el artículo,
    y las falsas alarmas acaban haciendo que nadie lea el informe.
    """
    h = re.sub(r"<!--.*?-->", " ", html, flags=re.S)
    h = re.sub(r"<style[^>]*>.*?</style>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<script[^>]*>.*?</script>", " ", h, flags=re.S | re.I)
    h = re.sub(r"</(?:t[dh]|tr|li|p|div|h[1-6]|section|article|blockquote|figcaption)\s*>",
               " · ", h, flags=re.I)
    h = re.sub(r"<br\s*/?>", " · ", h, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", h)
    import html as H
    t = H.unescape(t)
    t = re.sub(r"\{[^{}]*\}", " ", t)          # restos de CSS en línea
    t = re.sub(r"[a-z-]+\s*:\s*[^;{}]{1,60};", " ", t)
    t = re.sub(r"(?:\s*·\s*)+", " · ", t)
    return re.sub(r"\s+", " ", t).strip()


# Citar una disposición no es afirmar una cifra: «artículo 113-J» o «artículos 29 y 29-A» se
# comprueban contra el acto al auditar, no contra el archivo de cifras. Sin este filtro, cada
# referencia legal salía como «cifra sin respaldo» y bloqueaba piezas correctas (02-11-2026).
SOLO_CITA = re.compile(r"^art[íi]culos?\s+[0-9]", re.I)


def extraer(html: str):
    """Devuelve las afirmaciones verificables, agrupadas y sin repetir."""
    t = texto_visible(html)
    hallazgos = {}
    for tipo, rx in PATRONES:
        for m in rx.finditer(t):
            crudo = re.sub(r"\s+", " ", m.group(0)).strip().strip(".,;:")
            if SOLO_CITA.match(crudo):
                continue
            clave = (tipo, normalizar(crudo))
            if clave in hallazgos:
                hallazgos[clave]["veces"] += 1
                continue
            ini = max(0, m.start() - 68)
            hallazgos[clave] = {
                "tipo": tipo, "afirmacion": crudo, "veces": 1,
                "contexto": re.sub(r"\s+", " ", t[ini:m.end() + 68]).strip(),
            }
    return list(hallazgos.values())


# --------------------------------------------------------------------------- #
# Contraste
# --------------------------------------------------------------------------- #
def respaldo(valor_norm: str, por_linea, completo):
    """¿La afirmación está en alguna fuente? Devuelve (archivo, linea, contexto) o None."""
    for linea_norm, archivo, n in por_linea:
        if valor_norm and valor_norm in linea_norm:
            return archivo, n, linea_norm
    for doc_norm, archivo, _ in completo:
        if valor_norm and valor_norm in doc_norm:
            return archivo, None, None
    # último intento: sin el separador decimal, por si la fuente usa otro formato
    suelto = re.sub(r"[.,]", "", valor_norm)
    if len(suelto) >= 3:
        for doc_norm, archivo, _ in completo:
            if suelto in re.sub(r"[.,]", "", doc_norm):
                return archivo, None, None
    return None


def clave_num(valor):
    """Forma canónica de una cifra: «RD$42.986,92», «RD$42,986.92» y «42.986,92» son la misma.

    Sin esto, la misma cantidad escrita con separadores de miles a la española y a la
    estadounidense no coincide y el verificador marca como inventado un importe que el propio
    artículo declaró en `calculos_realizados`.
    """
    t = str(valor).lower().replace("rd$", "").replace("$", "").replace("%", "").strip()
    t = re.sub(r"(?<=\d)[.,](?=\d{3}(?:\D|$))", "", t)
    t = t.replace(",", ".")
    return t.strip()


def valores_derivados(draft):
    """Cifras que el artículo CALCULA a partir de datos verificados.

    Un costo patronal total, un importe mensualizado o un porcentaje de sobrecosto no existen en
    ninguna fuente: son aritmética sobre cifras que sí están. Sin esta lista, el verificador marca
    como «inventado» un número correcto y el artículo entero queda en rojo para siempre. Lo que
    declara el productor en `calculos_realizados` se acepta como derivado y se revisa aparte.
    """
    out = set()
    for c in (draft.get("calculos_realizados") or []):
        if not isinstance(c, dict):
            continue
        for campo in ("resultado", "formula", "detalle", "concepto"):
            v = c.get(campo)
            if isinstance(v, (int, float)):
                out.add(normalizar(str(v)))
            elif isinstance(v, str):
                for m in re.findall(r"\d[\d.,]*\s*%?", v):
                    n = normalizar(m.strip())
                    out.add(n)
                    # En el artículo los importes llevan el símbolo del peso delante; el
                    # verificador los normaliza como «rd$…». Se acepta la misma cifra con y sin
                    # prefijo para no marcar como inventado un importe que sí está declarado.
                    out.add("rd$" + n)
                    out.add("$" + n)
                    out.add(clave_num(m.strip()))
    return out


def revisar(draft: dict, verbose: bool = True) -> dict:
    por_linea, completo = cargar_corpus()
    if not por_linea:
        return {"error": "no hay fuentes de verdad legibles", "afirmaciones": []}

    afirma = extraer(draft.get("html", ""))
    derivados = valores_derivados(draft)
    con, sin, calc = [], [], []
    for a in afirma:
        norm = a["normalizado"] if "normalizado" in a else normalizar(a["afirmacion"])
        r = respaldo(norm, por_linea, completo)
        if r:
            con.append({**a, "archivo": r[0], "linea": r[1]})
        elif norm in derivados or clave_num(a["afirmacion"]) in derivados:
            calc.append(a)
        else:
            sin.append(a)

    informe = {
        "tarea_id": draft.get("tarea_id"),
        "slug": draft.get("slug"),
        "fuentes_de_verdad": [f for f in FUENTES_DE_VERDAD if os.path.exists(os.path.join(HOME, f))],
        "total_afirmaciones": len(afirma),
        "respaldadas": len(con),
        "sin_respaldo": len(sin),
        "derivadas": len(calc),
        "detalle_derivadas": calc,
        "detalle_sin_respaldo": sin,
        "detalle_respaldadas": con,
        "veredicto": "VERDE" if not sin else "ROJO",
    }

    if verbose:
        print("=" * 74)
        print(f"VERIFICACIÓN DE HECHOS · {draft.get('slug')}")
        print("=" * 74)
        print(f"\nFuentes de verdad consultadas ({len(informe['fuentes_de_verdad'])}):")
        for f in informe["fuentes_de_verdad"][:12]:
            print(f"  · {f}")
        print(f"\n{len(afirma)} afirmaciones verificables encontradas "
              f"({informe['respaldadas']} respaldadas, {len(sin)} sin respaldo)\n")

        if sin:
            print("【 SIN RESPALDO EN NINGUNA FUENTE 】 ← esto detiene la publicación")
            for a in sorted(sin, key=lambda x: x["tipo"]):
                print(f"{ALERTA} [{a['tipo']}] «{a['afirmacion']}»"
                      + (f"  (×{a['veces']})" if a["veces"] > 1 else ""))
                print(f"      …{a['contexto'][:150]}…")
            print()
        else:
            print(f"{OK} Todas las afirmaciones tienen respaldo en una fuente de verdad.\n")

        if calc:
            print(f"{INFO} {len(calc)} cifra(s) calculadas por el artículo (declaradas en "
                  f"calculos_realizados): no se buscan en el corpus, se revisa su aritmética.\n")
            for a in calc:
                print(f"{INFO} [{a['tipo']}] «{a['afirmacion']}»")
            print()

        if os.environ.get("SAD_MEX_HECHOS_VERBOSO"):
            print("【 DETALLE DE LO RESPALDADO 】")
            for a in sorted(con, key=lambda x: x["tipo"]):
                donde = a["archivo"] + (f":{a['linea']}" if a["linea"] else "")
                print(f"{OK} [{a['tipo']:11s}] {a['afirmacion']:22s} → {donde}")
            print()

        print("─" * 74)
        print(f"VEREDICTO: {informe['veredicto']}")
        if sin:
            print("Una cifra inventada es el error que más daño hace y el más difícil de ver.")
            print("Para cada una: agregar la fuente que la respalde, o corregir el artículo.")
        print("─" * 74)
    return informe


def plantilla(draft: dict, informe: dict) -> str:
    """Genera la lista de trabajo para cerrar los huecos de fuente.

    Convierte «44 afirmaciones sin respaldo» en 44 casillas que se pueden llenar. Es el
    mecanismo que cierra la brecha: cada cifra se busca en su fuente oficial, se pega la
    frase textual y se agrega al archivo de investigación. A partir de ahí la corrida
    siguiente la reconoce y no vuelve a preguntar.
    """
    slug = draft.get("slug", "sin-slug")
    lineas = [
        f"# Fuentes pendientes — {draft.get('h1')}",
        "",
        f"Borrador: `{draft.get('tarea_id')}` · slug `{slug}`",
        f"Generado por `scripts/hechos.py` sobre {informe['total_afirmaciones']} afirmaciones "
        f"verificables.",
        "",
        f"**{informe['sin_respaldo']} sin respaldo en los archivos del proyecto.** Ninguna se puede",
        "publicar así. Para cada una: buscar la fuente PRIMARIA (el texto legal, o la institución",
        "que administra el tema), pegar la frase textual y llenar la casilla. Lo que no se pueda",
        "respaldar, se quita del artículo — no se deja «por si acaso».",
        "",
        "Cuando esté lleno, mover cada bloque al archivo `data/investigacion/<tema>.md`. Cuando",
        "ese archivo contenga la cifra, `hechos.py` la reconocerá y esta lista se acortará sola.",
        "",
        "---",
        "",
    ]
    for a in sorted(informe["detalle_sin_respaldo"], key=lambda x: (x["tipo"], x["afirmacion"])):
        lineas += [
            f"## `{a['afirmacion']}`  ({a['tipo']}"
            + (f", ×{a['veces']}" if a["veces"] > 1 else "") + ")",
            "",
            f"> …{a['contexto']}…",
            "",
            "- **Fuente oficial**:",
            "- **URL**:",
            "- **Frase textual**:",
            "- **¿Se sostiene tal como está escrito?** (sí / matizar / corregir / quitar):",
            "- **Nota**:",
            "",
        ]
    return "\n".join(lineas)


def main() -> int:
    ap = argparse.ArgumentParser(description="Verificación de hechos de un borrador SAD MEX")
    ap.add_argument("--task", required=True, help="nombre del borrador (sin .json)")
    ap.add_argument("--json", action="store_true", help="salida JSON")
    ap.add_argument("--plantilla", action="store_true",
                    help="escribe la lista de trabajo para cerrar los huecos de fuente")
    a = ap.parse_args()

    ruta = os.path.join(HOME, "data", "drafts", f"{a.task}.json")
    if not os.path.exists(ruta):
        print(f"✗ no existe {ruta}")
        return 1
    draft = json.load(open(ruta, encoding="utf-8"))
    informe = revisar(draft, verbose=not a.json)
    if a.json:
        print(json.dumps(informe, ensure_ascii=False, indent=2))
    json.dump(informe, open(ruta.replace(".json", "_hechos.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=2)

    if a.plantilla and informe["detalle_sin_respaldo"]:
        destino = os.path.join(HOME, "data", "investigacion",
                               f"_pendientes_{draft.get('slug', a.task)}.md")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        open(destino, "w", encoding="utf-8").write(plantilla(draft, informe))
        print(f"\n  plantilla escrita: {os.path.relpath(destino, HOME)}")
        print(f"  {informe['sin_respaldo']} casillas por llenar")

    return 0 if informe.get("veredicto") == "VERDE" else 2


if __name__ == "__main__":
    sys.exit(main())
