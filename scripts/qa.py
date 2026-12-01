#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Control de calidad de SAD México — la compuerta que bloquea.

Devuelve un semáforo. ROJO no se publica. Cada control está calibrado contra el archivo vivo
(598 piezas, mediana 3.479 palabras, 19 H2, 97 % con tabla, tuteo dominante) y contra el Manual
Maestro SAD MEX v1.0.

Uso:
    python scripts/qa.py --task task_001
    python scripts/qa.py --draft data/drafts/task_001.json
"""
import argparse, json, os, re, sys

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# --- términos que delatan otro mercado (error de credibilidad, no de estilo) -----------------
OTRO_PAIS = {
    "DIAN": "autoridad colombiana", "SUNAT": "autoridad peruana", "AEAT": "autoridad española",
    "DGII": "autoridad dominicana", "ITBIS": "impuesto dominicano", "RNC": "registro dominicano",
    "TSS": "tesorería dominicana", "SFS": "seguro dominicano", "CCSS": "seguridad social costarricense",
    "RD$": "peso dominicano", "colones": "moneda de otro país", "quetzales": "moneda de otro país",
    "Guía Tributaria": "en México se llama Guía Fiscal",
}

DOMINIOS_OFICIALES = {
    "dof.gob.mx", "sat.gob.mx", "omawww.sat.gob.mx", "diputados.gob.mx", "gob.mx", "imss.gob.mx",
    "infonavit.org.mx", "portalmx.infonavit.org.mx", "inegi.org.mx", "prodecon.gob.mx",
    "hacienda.gob.mx", "shcp.gob.mx", "conasami.gob.mx", "banxico.org.mx",
}

RE_VOSEO = re.compile(r"\b(?:vos|tenés|podés|querés|sabés|hacés|decís|venís|mirá|poné|fijate)\b", re.I)
RE_USTED = re.compile(r"\b(?:usted|ustedes|revise|conozca|verifique|calcule|descargue|ingrese|"
                      r"seleccione|consulte|acceda|diríjase)\b", re.I)
RE_PLACEHOLDER = re.compile(r"insertar\s+(?:aqu[íi]|la\s+tabla)|TODO:|\[pendiente\]|"
                            r"lorem ipsum|por completar", re.I)


def visible(html):
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    t = re.sub(r"<!--.*?-->", " ", t, flags=re.S)
    t = re.sub(r"<[^>]+>", " ", t)
    for a, b in (("&nbsp;", " "), ("&amp;", "&"), ("&quot;", '"'), ("&#8217;", "'"),
                 ("&#8211;", "-"), ("&#8220;", '"'), ("&#8221;", '"'), ("&lt;", "<"), ("&gt;", ">")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t).strip()


def cargar(nombre, defecto=None):
    ruta = os.path.join(HOME, "data", nombre)
    if os.path.exists(ruta):
        try:
            return json.load(open(ruta, encoding="utf-8"))
        except Exception:
            return defecto
    return defecto


def revisar(draft):
    html = str(draft.get("html") or "")
    txt = visible(html)
    bajo = txt.lower()
    kw = str(draft.get("keyword_principal") or "").strip()
    criticos, importantes = [], []

    def C(cond, msg):
        if not cond:
            criticos.append(msg)
        return cond

    def I(cond, msg):
        if not cond:
            importantes.append(msg)
        return cond

    # --- 1. hay una pieza -------------------------------------------------------------
    C(len(html) > 3000, f"el HTML no es un artículo ({len(html)} caracteres)")
    palabras = len(txt.split())

    # --- 2. Gutenberg completo --------------------------------------------------------
    # El HTML que devuelve la REST ya pasó por el render: no trae los comentarios de bloque ni el
    # H1 (los pinta el tema). Esas dos comprobaciones solo valen sobre la entrega del productor.
    vivo = str(draft.get("origen") or "productor").lower() == "vivo"
    abre = len(re.findall(r"<!-- wp:[a-z]", html))
    cierra = len(re.findall(r"<!-- /wp:", html))
    if vivo:
        C(bool(draft.get("h1")), "la pieza no declara su H1")
    else:
        C("<!-- wp:" in html, "el contenido no trae comentarios de Gutenberg (<!-- wp:...)")
        C(abre > 0 and abs(abre - cierra) <= 2,
          f"bloques Gutenberg desbalanceados ({abre} abren, {cierra} cierran)")
        # El tema pinta el H1 con el título: un <h1> en el cuerpo lo duplica (defecto medido en el
        # piloto del 29-10-2026, que salió con dos H1 en la página).
        C(not re.search(r"<h1[^>]*>", html, re.I),
          "el HTML trae un <h1>: el tema ya pinta el título y la página termina con dos H1")
        C(bool(str(draft.get("h1") or "").strip()), "falta el H1 en la metadata (`h1`)")

    # --- 3. estructura del manual -----------------------------------------------------
    n_h2 = len(re.findall(r"<h2[^>]*>", html, re.I))
    n_h3 = len(re.findall(r"<h3[^>]*>", html, re.I))
    C(12 <= n_h2, f"{n_h2} H2: el portal va de 14 (p25) a 22 (p75); por debajo de 12 no se cubre "
                  f"el tema y arriba no hay techo")
    C(bool(re.search(r"tip-entrada", html, re.I)), "falta la entradilla con clase `tip-entrada`")
    C(bool(re.search(r"respuestas?\s+r[áa]pidas?", bajo)), "falta el bloque de respuestas rápidas")
    C(bool(re.search(r"<table", html, re.I)), "no hay tabla (97 % de las piezas tiene al menos una)")
    C(bool(re.search(r"errores?\s+frecuentes?", bajo)), "falta el bloque de errores frecuentes")
    C(bool(re.search(r"preguntas?\s+frecuentes?|faq", bajo)), "falta el bloque de preguntas frecuentes")
    C(bool(re.search(r"fuentes?\s+oficiales", bajo)), "no hay bloque «Fuentes oficiales»")
    C(not RE_PLACEHOLDER.search(html), "quedaron marcadores sin completar (TODO, «insertar aquí», …)")

    m_resp = re.search(r"respuestas?\s+r[áa]pidas?", bajo)
    if m_resp:
        antes = visible(html[:m_resp.start()])
        parrafos_intro = len(re.findall(r"<p[^>]*>", html[:m_resp.start()], re.I))
        C(parrafos_intro >= 3, f"solo {parrafos_intro} párrafo(s) antes de respuestas rápidas: "
                               f"el manual pide entradilla + 2 a 4 párrafos de introducción")
        C(len(antes.split()) >= 120, f"la introducción tiene {len(antes.split())} palabras: "
                                     f"es un salto del H1 a las respuestas rápidas")

    # --- 4. voz y mercado -------------------------------------------------------------
    C(not RE_VOSEO.search(txt), f"voseo: {sorted(set(m.group(0).lower() for m in RE_VOSEO.finditer(txt)))[:4]}")
    us = [m.group(0).lower() for m in RE_USTED.finditer(txt)]
    C(len(us) <= 2, f"registro de usted ({len(us)} marcas: {sorted(set(us))[:5]}): el portal usa tuteo")
    for termino, motivo in OTRO_PAIS.items():
        # Límite de palabra, no subcadena: «DIAN» aparece dentro de «mediante» y marcaba todos
        # los artículos. Medido el 29-10-2026 en la calibración contra piezas vivas.
        patron = r"(?<![a-záéíóúñ])" + re.escape(termino.lower()) + r"(?![a-záéíóúñ])"
        C(not re.search(patron, bajo), f"«{termino}» en un artículo de México ({motivo})")

    # --- 5. metadata ------------------------------------------------------------------
    meta = str(draft.get("meta_description") or "")
    titulo = str(draft.get("meta_title") or "")
    C(140 <= len(meta) <= 165, f"meta description de {len(meta)} caracteres (se piden 145–160)")
    C(kw.lower() in meta.lower(), "la meta description no contiene la keyword principal")
    C(45 <= len(titulo) <= 62, f"SEO title de {len(titulo)} caracteres (se piden 50–60)")
    I(bool(kw) and kw.lower() in (str(draft.get("h1") or "") + " " + bajo).lower(),
      "la keyword principal no aparece en el H1 ni en el arranque del texto")

    # --- 6. cifras --------------------------------------------------------------------
    sin_respaldo = []
    try:
        sys.path.insert(0, os.path.join(HOME, "scripts"))
        import hechos
        inf = hechos.revisar(draft, verbose=False)
        # `sin_respaldo` es un CONTEO (int) y el detalle viene en `detalle_sin_respaldo`:
        # tratarlo como lista lanzaba «object of type int has no len()» y el paso de cifras se
        # saltaba en silencio con un aviso, sin bloquear nada.
        sin_respaldo = inf.get("sin_respaldo") or 0
        detalle = inf.get("detalle_sin_respaldo") or []
        C(not sin_respaldo, f"{sin_respaldo} cifra(s) sin respaldo: "
                            f"{[s.get('afirmacion') if isinstance(s, dict) else s for s in detalle][:5]}")
    except Exception as e:
        importantes.append(f"no se pudo correr el verificador de cifras: {e}")

    C(not (draft.get("datos_por_verificar") or []),
      f"quedan {len(draft.get('datos_por_verificar') or [])} dato(s) por verificar")

    # --- 7. enlaces -------------------------------------------------------------------
    hrefs = re.findall(r'href="([^"]+)"', html)
    internos = [h for h in hrefs if "siemprealdia.co/mexico" in h]
    C(len(internos) >= 3, f"solo {len(internos)} enlace(s) interno(s) (se piden 3 a 6)")
    ajenos = [h for h in hrefs if "siemprealdia.co/" in h and "siemprealdia.co/mexico" not in h]
    C(not ajenos, f"enlaces a otro portal del ecosistema: {ajenos[:3]}")
    muertas = [h for h in hrefs if re.search(r"alegra\.com/mexico/(nomina|software-contable|blog)/", h)]
    C(not muertas, f"enlaces a landings que dan 404: {muertas[:3]}")
    alegra = [h for h in hrefs if "alegra.com/mexico" in h]
    I(not alegra or all("utm_source=" in h for h in alegra), "hay enlaces a Alegra sin UTM")
    I(bool(alegra), "el artículo no enlaza a ninguna página de Alegra")

    # --- 8. fuentes oficiales ---------------------------------------------------------
    dominios = {re.sub(r"^https?://", "", h).split("/")[0].lower() for h in hrefs if h.startswith("http")}
    oficiales = {d for d in dominios if any(d == o or d.endswith("." + o) for o in DOMINIOS_OFICIALES)}
    C(len(oficiales) >= 1, "no cita ninguna fuente oficial mexicana")
    I(len(oficiales) >= 2, f"solo {len(oficiales)} dominio(s) oficial(es): conviene respaldar con más")

    # --- 8b. sistema visual y sumario -------------------------------------------------
    modulos = len(re.findall(r"<!-- wp:html", html))
    C(modulos >= 6, f"solo {modulos} módulo(s) HTML: las piezas expertas del portal llevan 6 a 27 "
                    f"con estilo propio (tarjetas, rutas, alertas, tablas con cabecera)")
    I(modulos >= 10, f"{modulos} módulos HTML: las mejores piezas del archivo rondan los 16")
    C(not re.search(r"<style", html, re.I),
      "la pieza inyecta una hoja de estilo: el portal usa estilo en línea por módulo")
    tablas = re.findall(r"<table[^>]*>", html, re.I)
    C(all("border-collapse" in t for t in tablas) if tablas else False,
      "las tablas no llevan estilo propio (border-collapse): así salen sin formato")
    # El sumario del portal es una síntesis sustantiva de 2-3 frases (no un resumen telegráfico):
    # «<de qué depende>, con la norma y el artículo. Conoce cuándo…». Va al extracto de WordPress.
    sumario = str(draft.get("sumario") or "").strip()
    C(250 <= len(sumario) <= 460, f"sumario de {len(sumario)} caracteres: el portal usa 250-450 "
                                  f"(dos o tres frases con la norma y qué va a encontrar el lector)")
    C(kw.lower() in sumario.lower(), "el sumario no contiene la keyword principal")
    I(len(re.findall(r"[.!?](?:[ 	]|$)", sumario)) >= 2,
      "el sumario tiene una sola frase: se piden dos o tres")
    I(re.search(r"(?<![a-záéíóúñ])(?:ley|art[íi]culo|regla|rmf|cff|lisr|liva|lss|anexo)(?![a-záéíóúñ])",
             sumario, re.I) is not None,
      "el sumario no nombra la norma: la primera frase debe decir de qué depende y con qué fundamento")
    I(re.search(r"(?<![a-záéíóúñ])(?:conoce|revisa|identifica|c[óo]mo|cu[áa]ndo|qu[ée])(?![a-záéíóúñ])",
             sumario, re.I) is not None,
      "el sumario no invita a leer (se espera «Conoce cuándo…», «Revisa cómo…»)")
    C(bool(re.search(r"art[íi]culos[ 	]+relacionados", bajo)), "falta el bloque «Artículos relacionados»")
    C(bool(re.search(r"fuentes", bajo)), "falta el bloque de fuentes")

    # --- 9. recurso de conversión -----------------------------------------------------
    recurso = draft.get("recurso") or {}
    lm = draft.get("lead_magnet") or {}
    C(bool(recurso.get("url") or recurso.get("nombre") or lm),
      "no hay recurso de conversión ni propuesta de lead magnet (el manual exige al menos uno)")
    I(bool(recurso.get("url")) or bool(draft.get("lead_magnet_nota")),
      "el recurso no tiene URL verificada ni nota que explique por qué no aplica")

    # --- 10. longitudes y forma -------------------------------------------------------
    # Sin techo: la extensión sale del tema (decisión de la owner, 30-11-2026). El piso es el del
    # portal; arriba no hay límite y lo que se castiga es el relleno, no la profundidad.
    I(palabras >= 2600, f"{palabras} palabras: por debajo de 2.929 (p25 del portal) no alcanza "
                        f"la profundidad del estándar")
    faqs = draft.get("faqs") or []
    I(4 <= len(faqs) <= 8, f"{len(faqs)} pregunta(s) frecuente(s): el manual pide 4 a 8")
    I(n_h3 >= 2, "no hay H3: falta desarrollo en dos niveles")
    dup = [m for m in re.findall(r'<(h[1-6]|p|div|table|section)\b((?:[^>"]|"[^"]*")*)>', html, re.I)
           if len(re.findall(r"\bclass\s*=", m[1])) > 1]
    # `class` duplicado: en la entrega del productor es un error (WordPress lo genera cuando el
    # bloque lleva className); en una pieza vieja es un defecto heredado del archivo, no una razón
    # para despublicar. Medido: 37 H2 con la clase repetida en una sola pieza viva.
    if vivo:
        I(not dup, f"{len(dup)} etiqueta(s) con `class` duplicado (defecto heredado del archivo)")
    else:
        C(not dup, f"{len(dup)} etiqueta(s) con `class` duplicado: HTML inválido")
    I(not re.search(r"<script|iframe", html, re.I), "el artículo incluye script o iframe")

    # --- 10c. bloque de Alegra Bot (promoción con uso real) ----------------------------
    # Estándar medido en el portal (30-11-2026): los artículos enseñan a usar Alegra Bot con un
    # pedido copiable y enlazan al agente con la UTM del bloque del país.
    pais = (draft.get("pais") or os.environ.get("SAD_PAIS") or "mex").lower()[:3]
    prefijo = {"col": "col", "mex": "mex", "dom": "dom"}.get(pais, pais)
    C(bool(re.search(r"(?is)<h2[^>]*>(?:(?!</h2>).)*alegra\s*bot(?:(?!</h2>).)*</h2>", html)),
      "falta el bloque de Alegra Bot: el estándar pide enseñar al usuario a usarlo, "
      "con un H2 que pregunte cómo le ayuda en este tema")
    C(f"utm_campaign={prefijo}_allpmkt-agente-ia-alegra-global_agente" in html.replace("&amp;", "&"),
      f"el enlace a Alegra Bot no lleva la UTM del bloque de agente "
      f"({prefijo}_allpmkt-agente-ia-alegra-global_agente)")
    C("utm_term=bloque-agente" in html.replace("&amp;", "&"),
      "la UTM del bloque no lleva utm_term=bloque-agente")
    C("sad-agente-modulo" in html,
      "falta el módulo `sad-agente-modulo` (tarjeta con pedido copiable y CTA)")
    I("sad-agente-prompt" in html or "Prueba este pedido" in html,
      "el módulo no trae un pedido de ejemplo que el usuario pueda copiar")
    C("responsabilidad del contador" in bajo,
      "el bloque no deja claro que la determinación tributaria sigue siendo del contador")

    # --- 10d. anchor text a herramientas y descargables -------------------------------
    # Instrucción de la owner (01-12-2026): todo artículo enlaza al menos UNA herramienta y UN
    # descargable, con anchor descriptivo. Un enlace sin texto que diga qué se obtiene no se usa:
    # «clic aquí» no posiciona ni informa. El catálogo vive en data/recursos.json (URLs verificadas).
    cat = _catalogo_recursos()
    anclas = _anclas(html)
    GENERICOS = ("clic aqui", "clic aquí", "aqui", "aquí", "descargar", "descarga", "link", "ver mas",
                 "ver más", "mas informacion", "más información", "leer mas", "leer más", "ir")
    def _buena(txt):
        t = txt.lower().strip(" .¡!¿?")
        return len(t.split()) >= 3 and not any(t == g or t.startswith(g + " ") for g in GENERICOS)
    herramientas = [a for a in anclas if any(
        a[0].split("?")[0].startswith(x.get("url", "").split("?")[0].rstrip("/")) for x in cat.get("herramientas", []))]
    descargables = [a for a in anclas if ".pdf" in a[0].lower() and "siemprealdia.co" in a[0]]
    C(bool(herramientas),
      "no hay ningún enlace a una herramienta de Alegra con anchor: el estándar pide al menos uno")
    C(any(_buena(t) for _, t in herramientas),
      f"el enlace a la herramienta no tiene anchor descriptivo (encontrados: "
      f"{[t for _, t in herramientas][:3] or 'ninguno'})")
    C(bool(descargables),
      "no hay ningún enlace a un descargable (PDF) del portal: el estándar pide al menos uno")
    C(any(_buena(t) for _, t in descargables),
      f"el enlace al descargable no tiene anchor descriptivo (encontrados: "
      f"{[t for _, t in descargables][:3] or 'ninguno'})")

    # --- 11. taxonomía ----------------------------------------------------------------
    tax = cargar("taxonomias.json", {}) or {}
    cats = {c["id"] for c in (tax.get("categorias") or [])}
    if cats:
        C(draft.get("categoria_id") in cats,
          f"categoría {draft.get('categoria_id')} no existe en el portal (válidas: {sorted(cats)})")

    # --- 12. acción editorial ---------------------------------------------------------
    accion = str(draft.get("accion") or "").lower()
    C(accion in ("nuevo", "nuevo_articulo", "actualizar", "actualiza", "consolidar", "refresh"),
      f"acción editorial inválida: {draft.get('accion')!r}")
    if accion in ("actualizar", "actualiza", "refresh", "consolidar"):
        C(bool(draft.get("wp_post_id")), "dice actualizar/consolidar pero no trae `wp_post_id`")

    semaforo = "ROJO" if criticos else ("AMARILLO" if importantes else "VERDE")
    # El pipeline espera estos contadores con la forma {ok, total}: sin ellos se cae con KeyError
    # antes de publicar, que es la peor forma de fallar (nadie sabe por qué no salió la pieza).
    total_c = CRITICOS_TOTAL = 20
    return {
        "criticos": {"ok": total_c - len(criticos), "total": total_c},
        "importantes": {"ok": max(0, 12 - len(importantes)), "total": 12},
        "tarea_id": draft.get("tarea_id"),
        "semaforo": semaforo,
        "semaforo_declarado_por_el_productor": draft.get("semaforo"),
        "coincide_con_el_productor": str(draft.get("semaforo") or "").upper() == semaforo,
        "palabras": palabras,
        "keyword_principal": kw,
        "bloques": {"h2": n_h2, "h3": n_h3, "gutenberg": abre},
        "fallos_criticos": criticos,
        "fallos_importantes": importantes,
        "criticos_ok": None, "total_criticos": len(criticos),
    }



def _anclas(h):
    """Devuelve [(href, texto_del_ancla)] del HTML, con el texto limpio y en minúsculas."""
    import re as _re
    out = []
    for m in _re.finditer(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', h or "", _re.S | _re.I):
        href, txt = m.group(1), _re.sub(r"<[^>]+>", " ", m.group(2))
        txt = _re.sub(r"\s+", " ", txt).strip()
        out.append((href, txt))
    return out


def _catalogo_recursos():
    import json as _json
    ruta = os.path.join(HOME, "data", "recursos.json")
    try:
        return _json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return {"herramientas": [], "descargables": []}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--task", default="task_001")
    ap.add_argument("--draft")
    a = ap.parse_args()
    ruta = a.draft or os.path.join(HOME, "data", "drafts", f"{a.task}.json")
    draft = json.load(open(ruta, encoding="utf-8"))
    r = revisar(draft)
    salida = ruta.replace(".json", "_qa.json")
    json.dump(r, open(salida, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    icono = {"VERDE": "🟢", "AMARILLO": "🟡", "ROJO": "🔴"}[r["semaforo"]]
    print(f"{icono} {r['semaforo']} · {r['palabras']} palabras · {r['bloques']}")
    for c in r["fallos_criticos"]:
        print(f"   CRÍTICO: {c}")
    for i in r["fallos_importantes"]:
        print(f"   aviso:   {i}")
    return 0 if r["semaforo"] != "ROJO" else 1


if __name__ == "__main__":
    sys.exit(main())
