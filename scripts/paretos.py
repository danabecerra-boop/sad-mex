#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Plan por Paretos del equipo de SEO de Alegra → tareas del pipeline SAD MEX.

**Qué es esto.** El equipo de SEO entrega periódicamente un Excel con las URLs del blog que hay
que abordar, priorizadas para recuperar contenido que está cayendo. Es una **instrucción del
equipo**, no una sugerencia: entra al pipeline con la prioridad más alta (Cola 0).

**Por qué esto no desarma nada.** El contrato entre estaciones es `data/plan_editorial.json`:
producción, QA, hechos, verificación y publicación leen ese archivo y no saben de dónde salió la
tarea. Así que el Excel es **un origen de tareas más**, que escribe `data/plan_paretos.json` y que
`decidir.py` fusiona al principio del plan. Ninguna estación posterior se toca.

**Dos estructuras soportadas.** El workbook de México y el de Colombia **no comparten ninguna
pestaña**: CR trae 9 y COL 7, sin una sola en común. Se detecta la estructura por los nombres de
las pestañas y se leen por NOMBRE DE COLUMNA, nunca por posición — los equipos renombran y cada
país cambia de columnas.

  México (`Decision_editorial_H2_2026` y compañía):
    · Decision_editorial_H2_2026  → el backlog ordenado (Orden de ejecución, Rol editorial, Mecanismo)
    · Evergreen_defensa           → qué defender y, sobre todo, QUÉ NO TOCAR
    · Calendario_temporal         → ventanas con FECHA LÍMITE REAL
    · Canibalizacion              → URLs que se pelean la misma query
    · Interlinking blog           → enlaces internos a construir
    · Interlink-producto          → puentes blog → landing de producto
    · Datos GSC_GA4_priorizacion  → métricas y el flag `Pareto 80`

  Colombia (`Resumen plan de Accion por URL` + `Brief x Clusters`): se mantiene soportado.

Uso:
    python3 scripts/paretos.py                       # el más reciente de data/paretos/
    python3 scripts/paretos.py --archivo ruta.xlsx
    python3 scripts/paretos.py --resumen             # solo reporta, no escribe
    python3 scripts/paretos.py --estructura          # muestra qué pestañas y columnas ve
"""
import json, os, re, sys, glob, zipfile, argparse, unicodedata
from xml.etree import ElementTree as ET

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

PESO_PRIORIDAD = {"critica": 0, "alta": 1, "media": 2, "baja": 3}
PESO_URGENCIA = {"inmediata": 0, "corto plazo": 1, "mediano plazo": 2, "largo plazo": 3}


# --------------------------------------------------------------------------- #
# Lector de xlsx sin dependencias
# --------------------------------------------------------------------------- #
# xlsx es un zip de XML: se lee con la stdlib a propósito. En el VPS no queremos instalar
# openpyxl ni pandas, y son 40 líneas.
def _norm(t: str) -> str:
    t = "".join(c for c in unicodedata.normalize("NFD", str(t or ""))
                if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", t).strip().lower()


def _letra_a_num(ref: str) -> int:
    letras = re.match(r"([A-Z]+)", ref or "")
    n = 0
    for ch in (letras.group(1) if letras else "A"):
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def leer_xlsx(ruta):
    z = zipfile.ZipFile(ruta)
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    nombres = [s.get("name") for s in wb.iter(f"{NS}sheet")]
    cadenas = []
    if "xl/sharedStrings.xml" in z.namelist():
        sh = ET.fromstring(z.read("xl/sharedStrings.xml"))
        cadenas = ["".join(t.text or "" for t in si.iter(f"{NS}t")) for si in sh.iter(f"{NS}si")]
    hojas = {}
    for idx, nombre in enumerate(nombres, 1):
        ruta_hoja = f"xl/worksheets/sheet{idx}.xml"
        if ruta_hoja not in z.namelist():
            continue
        filas = []
        for fila in ET.fromstring(z.read(ruta_hoja)).iter(f"{NS}row"):
            celdas = {}
            for c in fila.iter(f"{NS}c"):
                v = c.find(f"{NS}v")
                if v is None or v.text is None:
                    continue
                if c.get("t") == "s":
                    try:
                        val = cadenas[int(v.text)]
                    except Exception:
                        continue
                else:
                    val = v.text
                if str(val).strip():
                    celdas[_letra_a_num(c.get("r"))] = str(val).strip()
            if celdas:
                filas.append([celdas.get(i, "") for i in range(max(celdas) + 1)])
        hojas[nombre] = filas
    return hojas


def hoja(hojas, *pistas):
    """Busca una pestaña por nombre aproximado."""
    for pista in pistas:
        p = _norm(pista)
        for nombre, filas in hojas.items():
            if p in _norm(nombre):
                return nombre, filas
    return None, []


def con_encabezado(filas, *pistas_columna):
    """Encuentra la fila de encabezados.

    Necesario porque estos libros traen títulos y notas antes de la tabla real: quedarse con la
    fila 1 devuelve prosa, no columnas.
    """
    for i, fila in enumerate(filas[:20]):
        juntas = _norm(" ".join(str(c) for c in fila))
        if all(_norm(p) in juntas for p in pistas_columna):
            return i, [_norm(c) for c in fila]
    return None, []


def tabla(hojas, pistas_hoja, pistas_columna):
    """Devuelve (filas_como_dict, nombre_hoja)."""
    nombre, filas = hoja(hojas, *pistas_hoja)
    if not filas:
        return [], None
    i, enc = con_encabezado(filas, *pistas_columna)
    if i is None:
        return [], nombre
    datos = []
    for fila in filas[i + 1:]:
        if not any(str(c).strip() for c in fila):
            continue
        d = {}
        for j, c in enumerate(fila):
            if j < len(enc) and enc[j] and enc[j] not in d:
                d[enc[j]] = str(c).strip()
        if d:
            datos.append(d)
    return datos, nombre


def col(d, *pistas, exacto=False):
    """Valor de la primera columna cuyo nombre contenga alguna pista."""
    for pista in pistas:
        p = _norm(pista)
        for k, v in d.items():
            if (p == k) if exacto else (p in k):
                if str(v).strip():
                    return str(v).strip()
    return ""


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _url_limpia(u):
    """Normaliza una URL para poder cruzarla entre pestañas."""
    return str(u or "").strip().split("#")[0].rstrip("/").lower()


# --------------------------------------------------------------------------- #
# Estructura de México
# --------------------------------------------------------------------------- #
def _urgencia_por_orden(orden, total):
    """El equipo ya ordenó la ejecución: se respeta el orden y se traduce a bandas.

    No se inventa prioridad propia. Si SEO puso una URL primera, es primera; lo único que se
    hace es traducir ese orden al vocabulario de urgencia del pipeline.
    """
    if not total:
        return "MEDIA"
    tercio = max(1, total // 3)
    if orden <= tercio:
        return "URGENTE"
    if orden <= tercio * 2:
        return "ALTA"
    return "MEDIA"


def estructura_cr(hojas):
    """Lee el workbook de México. Devuelve (tareas, anexos, meta) o None si no es CR."""
    decisiones, n_dec = tabla(hojas, ("decision_editorial", "decision editorial"),
                              ("url", "orden de ejecucion"))
    if not decisiones:
        return None

    # --- Anexos por URL: lo que se aplica SOLO cuando se toca esa URL.
    evergreen, _ = tabla(hojas, ("evergreen_defensa", "evergreen"),
                         ("url", "accion defensa"))
    calendario, _ = tabla(hojas, ("calendario_temporal", "calendario"),
                          ("url", "fecha limite"))
    canibal, n_can = tabla(hojas, ("canibalizacion",),
                           ("query", "url primaria"))
    links, n_link = tabla(hojas, ("interlinking",), ("url origen", "url destino"))
    puentes, n_puente = tabla(hojas, ("interlink-producto", "interlink producto"),
                              ("url blog", "landing"))
    datos, n_datos = tabla(hojas, ("gsc_ga4", "priorizacion"), ("url", "pareto"))

    por_url_ev = {_url_limpia(col(e, "url")): e for e in evergreen if col(e, "url")}
    por_url_cal = {_url_limpia(col(c, "url a actualizar", "url")): c
                   for c in calendario if col(c, "url a actualizar", "url")}
    por_url_datos = {_url_limpia(col(d, "url")): d for d in datos if col(d, "url")}

    def enlaces_de(url):
        """Enlaces internos y puentes a producto que involucran esta URL."""
        u = _url_limpia(url)
        salida = {"internos": [], "producto": []}
        for l in links:
            if _url_limpia(col(l, "url origen")) == u or _url_limpia(col(l, "url destino")) == u:
                salida["internos"].append({
                    "id": col(l, "id enlace"), "prioridad": col(l, "prioridad"),
                    "origen": col(l, "url origen"), "destino": col(l, "url destino"),
                    "anchor": col(l, "anchor sugerido"),
                    "palabra_clave": col(l, "palabra clave destino"),
                })
        for p in puentes:
            if _url_limpia(col(p, "url blog")) == u:
                salida["producto"].append({
                    "id": col(p, "id puente"), "producto": col(p, "producto destino"),
                    "landing": col(p, "landing producto"),
                    "contexto": col(p, "contexto del cta"),
                    "copy": col(p, "copy sugerido"), "anchor": col(p, "anchor alternativo"),
                })
        return salida

    tareas = []

    def _orden(f):
        v = _num(col(f, "orden de ejecucion"))
        return v if v else 999

    decisiones_ord = sorted(decisiones, key=_orden)
    total = len(decisiones_ord)

    for f in decisiones_ord:
        url = col(f, "url")
        if not url.lower().startswith("http"):
            continue
        orden = int(_orden(f)) if _orden(f) != 999 else total
        ev = por_url_ev.get(_url_limpia(url), {})
        cal = por_url_cal.get(_url_limpia(url), {})
        dat = por_url_datos.get(_url_limpia(url), {})

        tareas.append({
            "task_id": f"dom-pareto-{len(tareas) + 1:03d}",
            "origen": "paretos-seo",
            "archivo_origen": None,          # lo completa el llamador
            "accion": "ACTUALIZAR",
            "url_objetivo": url,
            "slug": url.rstrip("/").split("/")[-1],
            "cluster": col(f, "cluster"),
            "tipo": col(f, "tipo url") or col(f, "rol editorial"),
            "prioridad": f"P{orden}",
            "orden_seo": orden,
            "urgencia": _urgencia_por_orden(orden, total),
            "rol_editorial": col(f, "rol editorial"),
            "tipo_impacto": col(f, "tipo de impacto"),
            "mecanismo": col(f, "mecanismo principal"),
            "mecanismo_secundario": col(f, "mecanismo secundario"),
            "evidencia_seo": col(f, "evidencia"),
            "metricas": {
                "clics": _num(col(f, "clics")), "impresiones": _num(col(f, "impresiones")),
                "ctr": col(f, "ctr"), "posicion": col(dat, "posicion"),
                "pareto_80": col(dat, "pareto"), "sesiones_ga4": _num(col(dat, "sesiones organicas")),
            },
            "riesgo": col(ev, "riesgo"),
            "accion_defensa": col(ev, "accion defensa"),
            # El campo más importante del anexo: qué NO tocar. Sin esto, un refresh agresivo
            # puede tumbar justo lo que el equipo quiere proteger.
            "que_no_tocar": col(ev, "que no tocar", "no tocar") or None,
            "queries_principales": col(ev, "queries principales"),
            # La fecha se conserva como CONTEXTO, no como vencimiento. El equipo aclaró
            # que estas fechas son del plan original y no hay que considerarlas: es
            # backlog que quedó pendiente, no trabajo atrasado. Por eso jamás entra en
            # el cálculo de urgencia (que sale del orden, no del calendario).
            "fecha_limite": col(cal, "fecha limite real") or None,
            "fecha_limite_es_vencimiento": False,
            "estado_ventana": col(cal, "estado ventana") or None,
            "ventana": {k: col(cal, k) for k in
                        ("primer mes", "mes de aceleracion", "mes pico", "mes de caida")
                        if col(cal, k)} or None,
            "enlaces_a_insertar": enlaces_de(url),
            "brief": None,
        })

    # --- Canibalización: no es «escribir un artículo», es decidir cuál URL se queda.
    consol = []
    for c in canibal:
        prim = col(c, "url primaria")
        if not prim.lower().startswith("http"):
            continue
        consol.append({
            "task_id": f"dom-pareto-can-{len(consol) + 1:03d}",
            "origen": "paretos-seo", "accion": "CONSOLIDAR",
            "query": col(c, "query"), "cluster": col(c, "cluster"),
            "url_objetivo": prim, "url_secundaria": col(c, "url secundaria"),
            "slug": prim.rstrip("/").split("/")[-1],
            "impresiones_combinadas": _num(col(c, "impresiones combinadas")),
            "clics_combinados": _num(col(c, "clics combinados")),
            "problema": col(c, "problema detectado"),
            "decision": col(c, "decision"),
            "accion_especifica": col(c, "accion en url primaria"),
            "prioridad": "P0", "urgencia": "ALTA",
        })

    meta = {"estructura": "mexico",
            "pestanas": {"decisiones": n_dec, "canibalizacion": n_can, "interlinking": n_link,
                         "producto": n_puente, "datos": n_datos},
            "acciones": len(tareas), "consolidaciones": len(consol),
            "con_fecha_limite": sum(1 for t in tareas if t.get("fecha_limite")),
            "con_enlaces": sum(1 for t in tareas if (t["enlaces_a_insertar"]["internos"]
                                                     or t["enlaces_a_insertar"]["producto"]))}
    return tareas, consol, meta


# --------------------------------------------------------------------------- #
# Estructura de Colombia (se mantiene soportada)
# --------------------------------------------------------------------------- #
def estructura_col(hojas):
    acciones, n_acc = tabla(hojas, ("plan de accion", "accion por url"), ("url", "prioridad"))
    if not acciones:
        return None
    briefs, n_brief = tabla(hojas, ("brief",), ("url", "intencion"))
    maestra, _ = tabla(hojas, ("tabla maestra", "clasificacion"), ("url", "slug"))
    glosario, n_glos = tabla(hojas, ("glosario",), ("url", "oleada"))

    por_brief = {_url_limpia(col(b, "url eje", "url propuesta", "url")): b
                 for b in briefs if col(b, "url eje", "url propuesta", "url")}
    por_maestra = {_url_limpia(col(m, "url completa", "url")): m
                   for m in maestra if col(m, "url completa", "url")}

    tareas = []
    for f in acciones:
        url = col(f, "url completa", "url")
        if not url.lower().startswith("http"):
            continue
        b = por_brief.get(_url_limpia(url), {})
        m = por_maestra.get(_url_limpia(url), {})
        brief = {}
        for etiqueta, pistas in {"rol": ("rol",), "intencion": ("intencion principal",),
                                 "queries_core": ("queries core",), "title": ("title propuesto",),
                                 "meta": ("meta propuesta",), "h1": ("h1 propuesto",),
                                 "h2s": ("h2",), "cta": ("cta",), "schema": ("schema",)}.items():
            v = col(b, *pistas)
            if v:
                brief[etiqueta] = v
        tareas.append({
            "task_id": f"dom-pareto-{len(tareas) + 1:03d}", "origen": "paretos-seo",
            "accion": "ACTUALIZAR", "url_objetivo": url,
            "slug": col(m, "slug") or url.rstrip("/").split("/")[-1],
            "cluster": col(f, "cluster") or col(b, "cluster"), "tipo": col(f, "tipo"),
            "prioridad": col(f, "prioridad"), "urgencia_seo": col(f, "urgencia"),
            "urgencia": {"critica": "URGENTE", "alta": "ALTA"}.get(
                _norm(col(f, "prioridad")), "MEDIA"),
            "accion_especifica": col(f, "accion especifica", "accion"),
            "owner": col(f, "owner"), "timing": col(f, "timing"), "contexto": col(f, "contexto"),
            "brief": brief or None,
        })
    glos = [{"url": col(g, "url glosario", "url"), "destino": col(g, "url destino"),
             "oleada": col(g, "oleada"), "prioridad": col(g, "prioridad migracion")}
            for g in glosario if col(g, "url glosario", "url").lower().startswith("http")]
    meta = {"estructura": "colombia",
            "pestanas": {"acciones": n_acc, "briefs": n_brief, "glosario": n_glos},
            "acciones": len(tareas), "consolidaciones": 0, "glosario": len(glos)}
    return tareas, glos, meta


# --------------------------------------------------------------------------- #
def convertir(ruta_xlsx):
    hojas = leer_xlsx(ruta_xlsx)
    for fn in (estructura_cr, estructura_col):
        r = fn(hojas)
        if r:
            tareas, anexos, meta = r
            for t in tareas:
                t["archivo_origen"] = os.path.basename(ruta_xlsx)
            meta["archivo"] = os.path.basename(ruta_xlsx)
            meta["pestanas_disponibles"] = list(hojas.keys())
            return {"plan": tareas, "anexos": anexos, "meta": meta}
    return {"plan": [], "anexos": [],
            "meta": {"archivo": os.path.basename(ruta_xlsx), "estructura": "desconocida",
                     "pestanas_disponibles": list(hojas.keys()), "acciones": 0}}


def main() -> int:
    ap = argparse.ArgumentParser(description="Plan de paretos del equipo de SEO → plan del pipeline")
    ap.add_argument("--archivo")
    ap.add_argument("--resumen", action="store_true")
    ap.add_argument("--estructura", action="store_true", help="muestra pestañas y encabezados")
    a = ap.parse_args()

    ruta = a.archivo
    if not ruta:
        cand = sorted(glob.glob(os.path.join(HOME, "data", "paretos", "*.xlsx")),
                      key=os.path.getmtime, reverse=True)
        if not cand:
            print("✗ no hay ningún .xlsx en data/paretos/ y no se pasó --archivo")
            return 1
        ruta = cand[0]
        print(f"  usando el más reciente: {os.path.basename(ruta)}")
    if not os.path.exists(ruta):
        print(f"✗ no existe {ruta}")
        return 1

    if a.estructura:
        for nombre, filas in leer_xlsx(ruta).items():
            if not filas:
                continue
            i, enc = con_encabezado(filas, "url")
            print(f"\n=== {nombre} · {len(filas)} filas ===")
            print("  encabezados:", " | ".join(enc[:14]) if enc else "(no se halló fila de URL)")
        return 0

    r = convertir(ruta)
    m = r["meta"]
    print(f"\n【 Plan de paretos · {m['archivo']} 】")
    print(f"  estructura detectada: {m['estructura']}")
    if m["estructura"] == "desconocida":
        print(f"  ✗ no se reconoce la estructura. Pestañas: {m.get('pestanas_disponibles')}")
        return 2
    print(f"  pestañas leídas: {m['pestanas']}")
    print(f"  tareas: {m['acciones']}"
          + (f" + {m['consolidaciones']} consolidaciones" if m.get("consolidaciones") else ""))
    if m.get("con_fecha_limite"):
        print(f"  con ventana de referencia (contexto, no vencimiento): {m['con_fecha_limite']}")
    if m.get("con_enlaces"):
        print(f"  con enlaces del equipo para insertar: {m['con_enlaces']}")

    for t in r["plan"][:10]:
        print(f"\n  [{t['prioridad']:5s}/{t['urgencia']:7s}] {str(t.get('cluster'))[:26]:28s} "
              f"{t['url_objetivo'].replace('https://siemprealdia.co/mexico/', '')[:40]}")
        for etq, val in (("rol", t.get("rol_editorial")), ("mecanismo", t.get("mecanismo")),
                         ("defensa", t.get("accion_defensa")), ("NO TOCAR", t.get("que_no_tocar")),
                         ("ventana ref.", t.get("fecha_limite"))):
            if val:
                print(f"        {etq:12s}: {str(val)[:78]}")
        enl = t.get("enlaces_a_insertar") or {}
        if enl.get("internos"):
            print(f"        {'enlaces':12s}: {len(enl['internos'])} interno(s) a insertar")
        if enl.get("producto"):
            print(f"        {'puentes':12s}: {len(enl['producto'])} a landing de producto")

    if len(r["plan"]) > 10:
        print(f"\n  … y {len(r['plan']) - 10} tareas más")

    if a.resumen:
        return 0

    destino = os.path.join(HOME, "data", "plan_paretos.json")
    json.dump(r, open(destino, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(f"\n  escrito: {os.path.relpath(destino, HOME)}")
    print("  Las tareas entran al plan en la próxima corrida de `decidir.py`,")
    print("  con prioridad sobre lo que calcule el agente.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
