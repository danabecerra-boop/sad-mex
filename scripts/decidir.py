#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Estación 2 — Selección (radar triple) para SAD MEX.

Lee datos REALES y decide, para cada pieza:
    CREAR       → artículo nuevo
    ACTUALIZAR  → artículo existente que hay que corregir/refrescar
    REDIRIGIR   → artículo cuya URL hay que migrar (301) a un slug perenne

Salidas:
    data/plan_editorial.json   (decisión, con razones y evidencia)
    stdout                     (tabla legible para el humano)

Uso:
    python3 scripts/decidir.py            # decisión completa
    python3 scripts/decidir.py --json     # solo el JSON
"""
import json, re, sys, os, urllib.request, urllib.error, ssl, html
from itertools import zip_longest
from datetime import datetime, timezone

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Enfriamiento editorial: un artículo que el equipo actualizó hace pocas semanas NO se vuelve a
# tocar, aunque tenga clics recuperables. Volver a escribirlo borra el trabajo del equipo, cambia
# la fecha y descoloca lo que ya estaba revisado. La única excepción es una novedad normativa.
ENFRIAMIENTO_DIAS = int(os.environ.get("SAD_MEX_ENFRIAMIENTO_DIAS", "21"))


def dias_desde(iso):
    """Días transcurridos desde una fecha ISO de WordPress. None si no se puede leer."""
    if not iso:
        return None
    try:
        t = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        if t.tzinfo is None:
            t = t.replace(tzinfo=timezone.utc)
        return (datetime.now(timezone.utc) - t).days
    except Exception:
        return None
BASE = "https://siemprealdia.co/mexico"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

# ---------------------------------------------------------------- utilidades

def _req(url, timeout=60):
    r = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Accept": "application/json, text/xml, */*",
        "Accept-Language": "es-DO,es;q=0.9",
    })
    return urllib.request.urlopen(r, timeout=timeout, context=ssl.create_default_context()).read()

def cargar_env():
    env = {}
    p = os.path.join(HOME, ".env")
    if os.path.exists(p):
        for line in open(p, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def wp_get(env, path):
    import base64
    user = env.get("WP_USER", "")
    pw = env.get("WP_APP_PASSWORD", "")
    if pw and not pw.startswith(" ") and len(pw) > 30:
        try:
            dec = base64.b64decode(pw + "=" * (-len(pw) % 4)).decode()
            if ":" in dec:
                user, pw = dec.split(":", 1)
        except Exception:
            pass
    tok = base64.b64encode(f"{user}:{pw}".encode()).decode()
    r = urllib.request.Request(f"{BASE}/wp-json/wp/v2/{path}", headers={
        "User-Agent": UA, "Authorization": f"Basic {tok}", "Accept": "application/json",
    })
    return json.loads(urllib.request.urlopen(r, timeout=90).read().decode())

def strip_tags(h):
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h, flags=re.S | re.I)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", " ", h))

# ---------------------------------------------------------------- fuentes

def sitemap_posts():
    x = _req(f"{BASE}/post-sitemap.xml").decode("utf-8", "ignore")
    return re.findall(r"<loc>([^<]+)</loc>", x)

def posts_wp(env):
    out, page = [], 1
    # El tope de 12 páginas (1.200 posts) dejaba invisibles los artículos viejos: los de cierre
    # contable de 2025 de México nunca entraban al plan y por eso seguían sin actualizar el 30-11-2026.
    # Se pagina hasta agotar el archivo; el tope de 60 es solo una red contra un bucle infinito.
    while page <= 60:
        try:
            b = wp_get(env, f"posts?per_page=100&page={page}&status=publish,draft"
                              "&_fields=id,slug,link,title,date,modified,status,content,categories,tags")
        except Exception:
            break
        if not b:
            break
        out += b
        if len(b) < 100:
            break
        page += 1
    return out

def ga4_paginas():
    p = os.path.join(HOME, "data", "ga4_baseline_dom.json")
    if not os.path.exists(p):
        return {}
    d = json.load(open(p, encoding="utf-8"))
    out = {}
    for row in d.get("paginas", []):
        u = row.get("pagina") or row.get("page") or row.get("url") or ""
        s = row.get("sesiones") or row.get("sessions") or 0
        if u:
            out[u.rstrip("/").split("/mexico/")[-1]] = s
    return out

# ---------------------------------------------------------------- señales

# Nomenclatura tributaria RD: SOLO formularios/portales que NO son dominicanos.
# IR-1, IR-2, IR-3, IR-4, IR-13, IR-17, IT-1, IT-2, RC-01, RC-02 y la Oficina
# Virtual (OFV) son TODOS oficiales y vigentes en el SAT. Marcarlos como
# «obsoletos» construyó tareas URGENTE sobre una señal falsa (p. ej. la tarea
# dom-cola2-005, que acusaba de obsoleto lo que está vigente).
# Aquí solo van nombres EXTRANJEROS (D-101/D-150 de Centroamérica, ATV de Perú…).
PATRONES_NOMBRE = [
    (r"\bD-\d{3}\b", "formulario D-", "formulario no dominicano"),
    (r"\bATV\b", "ATV", "OFV / e-CF"),
]
GATILLOS_EXPLICATIVOS = re.compile(r"(?:antes|antiguo|anterior|ya no|reemplaz\w+|dej[oó] de|no se llama|se llamaba|migr\w*|nomenclatura|obsolet\w*|Costa\s+Rica)", re.I)


def _numeros_de(texto):
    return set(re.findall(r"\d{2,3}", texto))


def escanear_texto(txt):
    """Hallazgos de nomenclatura, distinguiendo ERROR REAL de mención histórica/comparativa.

    Una mención es legítima si en el contexto cercano aparece:
      - un gatillo explicativo ("antes", "reemplazó", "ya no"…)
      - el número del formulario que lo sustituye (150, 101, 102, 270…)
      - el portal vigente (NCF / e-CF (SAT))
    """
    errores, historicos = [], []
    for pat, termino, correcto in PATRONES_NOMBRE:
        for m in re.finditer(pat, txt, re.I):
            ini, fin = max(0, m.start() - 260), min(len(txt), m.end() + 260)
            ctx = txt[ini:fin]
            legítimo = (
                bool(GATILLOS_EXPLICATIVOS.search(ctx))
                or bool(_numeros_de(correcto) & _numeros_de(ctx))
                or bool(re.search(r"\bTRIBU-?CR\b|\bOVI\b", ctx, re.I))
            )
            item = {"termino": termino, "correcto": correcto,
                    "contexto": " ".join(ctx.split())[:150]}
            (historicos if legítimo else errores).append(item)
    return errores, historicos

RE_CARGAS = re.compile(r"7[.,]09|7[.,]10|3[.,]04|2[.,]87|SRL|SFS|AFP|IMSS|IMSS", re.I)

def revisar_cargas(txt):
    """Comprueba que un artículo de IMSS no arrastre terminología de otro país."""
    if not RE_CARGAS.search(txt):
        return None
    if re.search(r"26[.,]83|CCSS|FODESAF|INS\b|30[.,]42", txt, re.I):
        return "contiene cifras o terminología de cargas de Costa Rica"
    return None

def anio_en_slug(slug):
    return bool(re.search(r"(?:^|-)(20\d{2})(?:-|$)", slug))


# ---------------------------------------------------------------- Cola 3

VACIAS = {"de", "la", "el", "en", "dominicana", "republica", "para", "y", "o", "a", "los", "las", "del"}


def _raices(texto):
    """Palabras significativas de una keyword, para cruzarla contra los slugs."""
    return {w for w in re.findall(r"[a-záéíóúñ]{3,}", texto.lower()) if w not in VACIAS}


def _slug_de(keyword):
    """Slug a partir de una keyword: minúsculas, sin tildes, con guiones y SIN AÑO.

    El año está prohibido en el slug (es lo que lo hace perenne): `sad-mex-formulario-150` sí,
    `sad-mex-formulario-150-2026` no. Los números de formulario sí se conservan.
    """
    import unicodedata
    t = unicodedata.normalize("NFKD", str(keyword or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    t = re.sub(r"\b(19|20)\d{2}\b", "", t)          # fuera el año
    return re.sub(r"-{2,}", "-", t).strip("-")[:70]



def _url_limpia(u):
    """Normaliza una URL para cruzarla con las de GSC.

    GSC devuelve la misma página varias veces, una por ancla, y con o sin barra final. Sin
    normalizar, el cruce con las URLs del sitemap no encuentra nada y toda la Cola 2 se queda
    sin métricas — en silencio, que es la peor forma de fallar.
    """
    return str(u or "").strip().split("#")[0].rstrip("/").lower()


def _slug(texto, limite=60):
    """Slug legible a partir de un título.

    Ojo con las tildes: quitar todo lo que no sea [a-z0-9] convierte «pública» en «p-blica».
    Hay que transliterar primero. Y sin años ni números de versión, por la regla de slugs
    perennes del blog.
    """
    import unicodedata as _u
    t = "".join(c for c in _u.normalize("NFD", str(texto or ""))
                if _u.category(c) != "Mn").lower()
    t = re.sub(r"[^a-z0-9]+", "-", t).strip("-")
    return re.sub(r"-+", "-", t)[:limite].strip("-")


def cola1_normativa(posts):
    """Convierte las novedades normativas del radar en tareas del plan.

    Sin esto el radar escribe `data/radar_latest.json` y **nadie lo lee**: detecta la novedad,
    la deja en un archivo y no pasa nada. Cubrir novedades era el objetivo, y no estaba
    conectado.

    Decisión de acción por novedad:
      · Si ya existe un artículo del blog sobre el tema → ACTUALIZAR (no se duplica; se
        actualiza lo que ya rankea, que además es lo que pide el dato de GSC).
      · Si no existe → CREAR.

    La urgencia sale del **peso de la fuente**, no de una corazonada: una novedad del Secretaría del Trabajo o de
    SAT (peso 10) es URGENTE; una de prensa (peso 5) es ALTA.
    """
    ruta = os.path.join(HOME, "data", "radar_latest.json")
    if not os.path.exists(ruta):
        return []
    try:
        d = json.load(open(ruta, encoding="utf-8"))
    except Exception as e:
        print(f"  ⚠ radar_latest.json ilegible: {e}")
        return []

    slugs = {p.get("slug") for p in posts if p.get("slug")}
    tareas = []
    for n in (d.get("novedades") or []):
        if not n.get("es_normativa"):
            continue
        try:
            peso = int(float(n.get("peso") or 0))
        except (TypeError, ValueError):
            peso = 0
        if peso < 5:
            continue
        titulo = str(n.get("titulo") or "").strip()
        if not titulo:
            continue

        # ¿Ya hay un artículo del blog de este tema? El emparejamiento por palabras es
        # peligroso: dos coincidencias genéricas («pagar», «cuentas») convierten un artículo
        # nuevo en una actualización del artículo EQUIVOCADO, que es peor que no emparejar.
        # Exigimos 3 coincidencias, o 2 si una es un término específico (largo).
        raices = _raices(titulo)
        existente, mejor = None, 0
        for s in slugs:
            comunes = raices & _raices(s)
            if not comunes:
                continue
            especifica = any(len(w) >= 7 for w in comunes)
            if len(comunes) >= 3 or (len(comunes) >= 2 and especifica):
                if len(comunes) > mejor:
                    existente, mejor = s, len(comunes)

        # Señal de plazo: si el título o el contexto mencionan un vencimiento, es una novedad
        # con fecha. No se inventa la fecha: se marca para que el productor la verifique.
        texto = f"{titulo} {n.get('contenido_corto') or ''}"
        con_plazo = bool(re.search(r"vence|plazo|cierra el|antes del|hasta el", texto, re.I))

        # -----------------------------------------------------------------------------
        # IMPACTO EN EL NEGOCIO, que NO es lo mismo que el peso de la fuente.
        #
        # El peso mide la autoridad de la fuente: una consulta pública de SAT pesa 10 y
        # una condonación de el IMSS pesa 9. Pero para el dueño de una empresa no valen igual:
        # la consulta no cambia NINGUNA obligación hoy —es un borrador que quizá nunca salga—
        # y la condonación es plata que puede ahorrar y que vence.
        #
        # Ordenar solo por peso ponía las dos consultas públicas ARRIBA de la condonación, que
        # es el peor orden posible: se cubre lo que todavía no rige y se deja enfriar lo que
        # caduca. La urgencia sale del impacto, y el peso entra como un componente más.
        # -----------------------------------------------------------------------------
        en_consulta = bool(re.search(
            r"consulta\s+p[úu]blica|proyecto\s+de\s+ley|anteproyecto|borrador\s+de\s+(ley|reglamento)",
            texto, re.I))
        impacto = peso
        if con_plazo:
            impacto += 2          # caduca: si no se cubre a tiempo, la pieza pierde sentido
        if re.search(r"condonaci[óo]n|multas?|intereses|recargos?|exoneraci[óo]n|"
                     r"salario|impuesto|tasa|morosidad", texto, re.I):
            impacto += 1          # le toca el bolsillo al lector
        if en_consulta:
            impacto -= 4          # todavía no obliga a nadie: es una propuesta, no una norma

        if impacto >= 9:
            urgencia = "URGENTE"
        elif impacto >= 6:
            urgencia = "ALTA"
        else:
            urgencia = "MEDIA"

        tareas.append({
            "task_id": f"mex-cola1-{len(tareas) + 1:03d}",
            "origen": "radar",
            "accion": "ACTUALIZAR" if existente else "CREAR",
            "cola": "Cola 1 · Normativa",
            "urgencia": urgencia,
            "impacto": impacto,
            # ¿Le gana el turno al plan de paretos? Solo si caduca o si la fuente es de peso 9-10.
            # El resto de las novedades espera su turno detrás del equipo de SEO (ver _pase()).
            "al_frente": bool(con_plazo or peso >= 9),
            "slug_sugerido": existente,
            "slug": existente or _slug(titulo),
            "titulo": titulo[:130],
            "url_novedad": n.get("url"),
            "fuente": n.get("fuente"),
            "peso": peso,
            "fecha_novedad": n.get("fecha"),
            "con_plazo": con_plazo,
            "contexto": str(n.get("contenido_corto") or "")[:400],
            "razones": [r for r in [
                f"Novedad normativa detectada por el radar: {titulo[:100]}",
                f"Fuente {n.get('fuente')} (peso {peso}/10) · {n.get('fecha') or 'sin fecha'}",
                ("⚠ Menciona un plazo o vencimiento: **verificar la fecha en la fuente oficial "
                 "antes de publicar**." if con_plazo else ""),
                f"Acción decidida: {'ACTUALIZAR el artículo existente ' + existente
                                   if existente else 'CREAR pieza nueva (no hay artículo del tema)'}",
            ] if r],
            "evidencia": [{
                "senal": "novedad_normativa", "fuente": n.get("fuente"), "peso": peso,
                "url": n.get("url"), "fecha": n.get("fecha"), "con_plazo": con_plazo,
                "contexto": n.get("contenido_corto"),
            }],
        })
    return [t for t in tareas if all(t["razones"])] if tareas else []


def gsc_metricas():
    """Métricas reales de Search Console por página canónica, para priorizar la Cola 2.

    El criterio que cambia todo: **una caída se prioriza por las impresiones que se pueden
    recuperar, no por el tráfico que tuvo**. Una página con 50.000 impresiones y 0,1 % de CTR
    vale mucho más que una con 5.000 y 3 %, y el heurístico viejo las trataba igual.

    Devuelve {} si GSC no responde: la decisión sigue, solo que sin esta señal. Un fallo de
    una fuente no puede tumbar la corrida.
    """
    try:
        import importlib.util
        ruta = os.path.join(HOME, "scripts", "gsc.py")
        spec = importlib.util.spec_from_file_location("gsc", ruta)
        g = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(g)
        filas, ini, fin = g.consultar(["page"], dias=28, limite=1000)
        paginas, _ = g.agrupar_por_pagina(filas)
        out = {}
        for url, d in paginas.items():
            out[url] = {"impresiones": d["impresiones"], "clics": d["clics"],
                        "ctr": d["ctr"], "pos": d["pos"], "ventana": f"{ini}→{fin}"}
        print(f"  GSC: {len(out)} páginas con datos reales ({ini} → {fin})")
        return out
    except Exception as e:
        print(f"  ⚠ GSC no disponible: {str(e)[:80]} — la Cola 2 va sin esa señal")
        return {}


def cola3_gaps(posts):
    """Huecos de keyword: volumen alto, dificultad baja, sin artículo que lo cubra.

    Cruza `data/keywords_dom.json` (Ahrefs) contra los slugs reales del blog.
    """
    p = os.path.join(HOME, "data", "keywords_dom.json")
    if not os.path.exists(p):
        return []
    data = json.load(open(p, encoding="utf-8"))
    slugs = [x.get("slug") or "" for x in posts]

    gaps = []
    for k in data.get("keywords", []):
        if k.get("cubierto"):
            continue
        vol, dif = k.get("volumen", 0), k.get("dificultad", -1)
        if vol < 500:
            continue
        if dif > 40:            # demasiado competida para un blog de nicho
            continue
        # ¿algún slug existente cubre la keyword?
        raices = _raices(k["keyword"])
        if any(raices <= _raices(s.replace("-", " ")) for s in slugs if s):
            continue
        # urgencia por la tabla de §3 de la skill
        if vol > 500 and (dif == -1 or dif < 40):
            urgencia = "ALTA"
        elif 100 <= vol <= 500 and dif < 30:
            urgencia = "MEDIA"
        else:
            continue

        ev = [{"senal": "gap_de_keyword", "keyword": k["keyword"], "volumen": vol,
               "dificultad": dif, "posicion_blog": k.get("posicion_blog", -1)}]
        raz = [f"keyword «{k['keyword']}» con {vol:,} búsquedas/mes y dificultad {dif}".replace(",", "."),
               "el blog no está en el top 10 (SERP vacancy)"]
        if dif == 0:
            raz.append("dificultad 0: es una oportunidad que se escapa hoy")
        # El slug se deriva de la keyword. Antes iba en None y la tarea quedaba inservible: el
        # productor no tenia sobre que escribir. Se veia en el plan como «CREAR» sin slug.
        # Sin año, que es la regla perenne del blog (los numeros de formulario si van).
        gaps.append({
            "task_id": f"mex-cola3-{len(gaps)+1:03d}",
            "accion": "CREAR", "urgencia": urgencia,
            "slug": _slug_de(k["keyword"]), "titulo": k["keyword"].strip().capitalize(),
            "wp_post_id": None, "url": None, "sesiones_90d": 0,
            "keyword_principal": k["keyword"],
            "categoria_id": categorizar(k["keyword"]),
            "razones": raz, "evidencia": ev, "redirect_301": None,
        })
    return gaps


# ---------------------------------------------------------------- categoría

CATS = {"impuestos": 1, "contabilidad": 19, "derecho-laboral": 31,
        "finanzas": 20, "estudiantes": 33}

def categorizar(texto):
    """Categoría del portal según el vocabulario del tema (IDs medidos en data/taxonomias.json).

    El portal solo tiene cinco categorías de contenido; el desempate importa: si el tema tiene
    componente laboral primario va a derecho-laboral; si es fiscal, a impuestos; si es registro y
    conciliación, a contabilidad.
    """
    t = (texto or "").lower()
    if any(p in t for p in ("nomina", "nómina", "salario", "empleado", "trabajador", "prestacion",
                            "prestación", "vacacion", "vacación", "regalia", "regalía", "tss",
                            "infotep", "srl", "seguridad social", "jornada", "despido",
                            "renuncia", "cesantia", "cesantía", "código de trabajo", "codigo de trabajo")):
        return CATS["derecho-laboral"]
    if any(p in t for p in ("itbis", "isr", "dgii", "e-cf", "ecf", "factura", "comprobante",
                            "retencion", "retención", "declaracion", "declaración", "impuesto",
                            "ir-1", "ir-2", "ir-17", "it-1", "606", "607", "608", "aviso",
                            "ley 32-23", "ley 30-26")):
        return CATS["impuestos"]
    if any(p in t for p in ("estado financiero", "balance", "flujo de caja", "presupuesto",
                            "margen", "rentabilidad", "inversion", "inversión")):
        return CATS["finanzas"]
    return CATS["contabilidad"]


# ---------------------------------------------------------------- entrantes

def cola0_entrantes():
    """Tareas que llegan del agente de monitoreo normativo (otro proceso, otro país a la vez).

    Este agente NO vigila normas: las recibe. La cola externa es la de mayor prioridad del plan
    porque nace de un cambio normativo con ventana de vigencia, pero **no** decide crear o
    actualizar: eso se comprueba contra el archivo vivo en el productor, que es quien ve la
    canibalización.
    """
    ruta = os.path.join(HOME, "data", "tareas_entrantes.json")
    if not os.path.exists(ruta):
        return []
    try:
        d = json.load(open(ruta, encoding="utf-8"))
    except Exception:
        return []
    # Una tarea entrante se cierra cuando la pieza se publica. Antes nadie marcaba
    # `atendida`, así que la misma novedad volvía a entrar al plan todos los días y el
    # productor reescribía artículos recién actualizados. Acá se cruza contra
    # `data/estado.json`, que es el registro de lo que sí se publicó, y se deja marcada.
    hechas = set()
    try:
        est = json.load(open(os.path.join(HOME, "data", "estado.json"), encoding="utf-8"))
        for p in (est.get("publicaciones") or []):
            if p.get("task_id") and p.get("estado") in ("publish", "draft"):
                hechas.add(p["task_id"])
    except Exception:
        pass
    out, cambios = [], False
    for t in (d.get("tareas") or []):
        if t.get("atendida"):
            continue
        if t.get("task_id") in hechas:
            t["atendida"] = True
            t["cerrada_por"] = "estado.json"
            cambios = True
            continue
        out.append({**t, "cola": t.get("cola") or "Cola 0 · Entrante del monitoreo"})
    if cambios:
        try:
            d["tareas"] = d.get("tareas") or []
            json.dump(d, open(ruta, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
            print(f"  entrantes cerradas: {len(hechas) & len([1])} (registro en estado.json)")
        except Exception:
            pass
    return out

# ---------------------------------------------------------------- decisión

def decidir():
    env = cargar_env()
    ga4 = ga4_paginas()

    try:
        urls = sitemap_posts()
    except Exception as e:
        urls = []
        print(f"  ! sitemap inaccesible: {e}", file=sys.stderr)

    try:
        posts = posts_wp(env)
    except Exception as e:
        posts = []
        print(f"  ! REST inaccesible: {e}", file=sys.stderr)

    # completar con el sitemap lo que REST no traiga
    vistos = {p["slug"] for p in posts}
    for u in urls:
        s = u.rstrip("/").split("/")[-1]
        if s and s not in vistos:
            posts.append({"slug": s, "link": u, "title": {"rendered": s},
                          "content": {"rendered": ""}, "id": None, "status": "publish"})
            vistos.add(s)

    tareas, resumen = [], {"crear": 0, "actualizar": 0, "redirigir": 0}

    # Una sola consulta a GSC para toda la corrida: se reusa en cada página de la Cola 2.
    metricas_gsc = gsc_metricas()

    for p in posts:
        slug = p.get("slug") or ""
        if not slug:
            continue
        titulo = (p.get("title") or {}).get("rendered", slug)
        crudo = (p.get("content") or {}).get("rendered", "") or ""
        txt = strip_tags(crudo)
        sesiones = ga4.get(slug, 0)
        ev, razones, urgencia = [], [], None
        # --- señal: TEMPORADA / ACTUALIDAD ------------------------------------------------
        # El planificador no distinguía lo que caduca de lo que ya pasó: en diciembre proponía
        # «obligaciones fiscales de abril» y dejaba en el fondo el cierre contable y fiscal, que es
        # lo que el cliente busca hoy. Instrucción de la owner (30-11-2026): priorizar actualidad y
        # tendencia (cierre, calendario, vencimientos del mes), no declaraciones ya vencidas.
        temporada, motivo_temporada, obsoleta_por_fecha = False, None, False
        _tit = strip_tags(titulo)
        _m_anio = re.search("(?<![0-9])20[0-9]{2}(?![0-9])", _tit)
        _anio_hoy = datetime.now().year
        _mes_hoy = datetime.now().month
        _MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6,
                  "julio": 7, "agosto": 8, "septiembre": 9, "setiembre": 9, "octubre": 10,
                  "noviembre": 11, "diciembre": 12}
        _m_mes = re.search("(?<![a-z])(" + "|".join(_MESES) + ")(?![a-z])", _tit.lower())
        _anio_viejo = bool(_m_anio and int(_m_anio.group(0)) < _anio_hoy)
        if _anio_viejo:
            ev.append({"senal": "anio_viejo_en_titulo", "valor": int(_m_anio.group(0)),
                       "anio_actual": _anio_hoy})
            razones.append(f"el título dice {_m_anio.group(0)} y estamos en {_anio_hoy}: "
                           f"la pieza se lee como vencida")
            urgencia = urgencia or "ALTA"
        if _m_mes:
            _mes_tit = _MESES[_m_mes.group(1)]
            _delta = (_mes_tit - _mes_hoy) % 12
            if _delta == 0:
                temporada, motivo_temporada = True, f"mes en curso ({_m_mes.group(1)})"
            elif _delta == 1:
                temporada, motivo_temporada = True, f"mes próximo ({_m_mes.group(1)})"
            elif _delta >= 7:
                obsoleta_por_fecha = True
                razones.append(f"habla de {_m_mes.group(1)} y ese mes ya pasó: "
                               f"no se produce hasta que vuelva la temporada")
        if re.search(r"cierre|precierre|pre-cierre|conciliaci[oó]n|calendario|vencimientos|"
                     r"obligaciones fiscales|declaraci[oó]n anual", _tit, re.I):
            if (not obsoleta_por_fecha) and (_mes_hoy in (10, 11, 12, 1) or _anio_viejo):
                temporada, motivo_temporada = True, (motivo_temporada or
                                                     "temporada de cierre y calendario")
                ev.append({"senal": "temporada_cierre", "mes": _mes_hoy})
                razones.append("temporada de cierre, calendario y vencimientos: es lo que el "
                               "cliente busca hoy, va antes que cualquier actualización")
        if temporada:
            urgencia = "ALTA"

        temporada_cierre = False

        # --- señal: año en el slug  → REDIRIGIR
        if anio_en_slug(slug) and not slug.startswith("salario-minimo"):
            anio = re.search(r"(20\d{2})", slug).group(1)
            perenne = re.sub(r"-(?:20\d{2})(?=-|$)", "", slug)
            ev.append({"senal": "anio_en_slug", "valor": anio, "slug_actual": slug,
                       "slug_propuesto": perenne})
            razones.append(f"URL con el año {anio} → queda obsoleta el 1 de enero y pierde el link juice")
            urgencia = "ALTA"

        # --- señal: año VIEJO en el título → ACTUALIZAR (el slug no lo delata) ----------
        # Los artículos de cierre contable y fiscal de México viven sin año en la URL, así que la
        # señal de `anio_en_slug` no los ve: seguían en 2025 y el planificador los ignoraba. La
        # pieza que dice «cierre 2025» en noviembre de 2026 se lee como vencida y pierde el clic
        # contra el competidor que ya publicó la de 2026.
        m_anio_t = re.search(r"\b(20\d{2})\b", strip_tags(titulo))
        if m_anio_t:
            anio_t = int(m_anio_t.group(1))
            anio_hoy = datetime.now().year
            if anio_t < anio_hoy:
                ev.append({"senal": "anio_viejo_en_titulo", "valor": anio_t, "anio_actual": anio_hoy})
                razones.append(f"el título dice {anio_t} y estamos en {anio_hoy}: "
                               f"la pieza se lee como vencida")
                urgencia = "ALTA"
                if re.search(r"cierre|conciliaci[oó]n|precierre|pre-cierre|anual", titulo, re.I)                         and datetime.now().month in (10, 11, 12, 1):
                    temporada_cierre = True
                    ev.append({"senal": "temporada_cierre", "mes": datetime.now().month})
                    razones.append("temporada de cierre contable y fiscal: es lo que el "
                                   "cliente busca hoy, va antes que cualquier actualización")

        # --- señal: nomenclatura de OTRO país en un artículo dominicano → ACTUALIZAR
        if txt:
            errores, historicos = escanear_texto(txt)
            if errores:
                terminos = sorted({e["termino"] for e in errores})
                ev.append({"senal": "nomenclatura_extranjera", "terminos": terminos,
                           "ocurrencias": len(errores),
                           "muestras": [e["contexto"] for e in errores[:2]]})
                razones.append(f"usa nomenclatura de otro país, no de el SAT: {', '.join(terminos)}")
                urgencia = "URGENTE"

            # --- señal: desglose de cargas que no cuadra  → ACTUALIZAR
            if slug == "salario-minimo-mexico":
                d = revisar_cargas(txt)
                if d:
                    ev.append({"senal": "tabla_cargas_inconsistente", "detalle": d})
                    razones.append(f"tabla de cargas patronales: {d}")
                    urgencia = "ALTA"

        # --- señal: tráfico alto (peso para priorizar) ---
        if sesiones:
            ev.append({"senal": "trafico_90d", "sesiones": sesiones})

        # --- señal REAL de GSC: impresiones recuperables → ACTUALIZAR ---
        # Esto va ANTES del corte por `razones`, y ese orden es el arreglo: GSC se calculaba
        # después de `if not razones: continue`, así que NUNCA podía originar una tarea; solo
        # enriquecía las que ya existían por otra señal. Al corregir la señal falsa de
        # nomenclatura, la Cola 2 quedó en 0 porque GSC no estaba mirando.
        #
        # El criterio es el que documenta el comentario de abajo: una página con muchas
        # impresiones y CTR bajo tiene clics recuperables. Ese potencial ES la razón para
        # actualizarla — no hace falta que además tenga un año en el slug.
        g = metricas_gsc.get(_url_limpia(p.get("link")), {})
        impr, ctr = g.get("impresiones", 0), g.get("ctr", 0.0)
        # Techo conservador: un 8 % de CTR es lo típico al llegar a la posición 3. Es una
        # ESTIMACIÓN, no una promesa: sirve para ordenar, no para reportar resultados.
        potencial = max(0.0, impr * 0.08 - g.get("clics", 0)) if impr else 0.0
        # Umbral medido, no inventado: por debajo de 80 clics/mes recuperables el trabajo de
        # reescribir un artículo cuesta más de lo que devuelve. 80 ≈ 3 clics/día.
        if potencial >= 80:
            ev.append({"senal": "gsc_real", "impresiones": impr, "clics": g.get("clics"),
                       "ctr": ctr, "posicion": g.get("pos"), "ventana": g.get("ventana"),
                       "potencial_clics_mes": round(potencial)})
            razones.append(f"GSC: {impr:,.0f} impresiones · CTR {ctr:.2f} % · "
                           f"pos {g.get('pos', 0):.1f} · potencial ≈ {potencial:,.0f} clics/mes")
            if urgencia is None:
                urgencia = "ALTA" if potencial >= 250 else "MEDIA"

        if not razones:
            continue

        # --- enfriamiento: no se toca lo que el equipo acaba de actualizar ---
        edad = dias_desde(p.get("modified"))
        if edad is not None and edad < ENFRIAMIENTO_DIAS:
            resumen["enfriamiento"] = resumen.get("enfriamiento", 0) + 1
            continue

        accion = "REDIRIGIR" if any(e["senal"] == "anio_en_slug" for e in ev) else "ACTUALIZAR"
        resumen[accion.lower()] += 1

        tareas.append({
            "task_id": f"mex-cola2-{len(tareas)+1:03d}",
            "accion": accion,
            "cola": "Cola 2 · Actualización",
            "urgencia": urgencia,
            "slug": slug,
            "titulo": strip_tags(titulo)[:110],
            "wp_post_id": p.get("id"),
            "temporada": temporada, "motivo_temporada": motivo_temporada, "obsoleta_por_fecha": obsoleta_por_fecha,
            # Campos que el productor necesita y que antes no viajaban en la tarea:
            # categoría real del post vivo, cluster derivado y el tamaño que hay que superar.
            "categoria_id": (p.get("categories") or [None])[0],
            "url_canonica": p.get("link"),
            "palabras_original": len(strip_tags((p.get("content") or {}).get("rendered", "")).split()),
            "url": p.get("link"),
            "sesiones_90d": sesiones,
            "gsc": g or None,
            "potencial_clics_mes": round(potencial),
            "razones": razones,
            "evidencia": ev,
            "redirect_301": ({"de": p.get("link"),
                              "a": f"{BASE}/"
                                   f"{re.sub(r'-(?:20[0-9]{2})(?=-|$)', '', slug)}/"}
                             if accion == "REDIRIGIR" else None),
        })

    # --- Cola 1: novedades normativas del radar.
    # Va antes que la Cola 0 a propósito: una novedad normativa tiene ventana de vigencia y
    # pierde valor al envejecer, mientras que una instrucción de SEO espera. Si hay una novedad
    # urgente, es lo primero que hay que cubrir.
    cola1 = cola1_normativa(posts)
    if cola1:
        print(f"  Cola 1 (novedades normativas): {len(cola1)} tareas "
              f"({sum(1 for t in cola1 if t['accion']=='CREAR')} nuevas, "
              f"{sum(1 for t in cola1 if t['accion']=='ACTUALIZAR')} a actualizar)")
    tareas += cola1
    resumen["normativa"] = len(cola1)

    # --- Cola 0: lo que manda el agente de monitoreo normativo (otro proceso).
    # Va primero: un cambio de norma pierde valor al envejecer. No reemplaza la comprobación
    # contra el archivo vivo — el productor decide crear o actualizar mirando las 506 URLs.
    entrantes = cola0_entrantes()
    if entrantes:
        print(f"  Cola 0 (entrante del monitoreo): {len(entrantes)} tareas")
        tareas = entrantes + tareas
    resumen["entrantes"] = len(entrantes)

    # --- Cola 0: plan de paretos del equipo de SEO.
    # Esto NO lo calcula el agente: es una instrucción del equipo y manda sobre todo lo
    # demás. `scripts/paretos.py` traduce el Excel a data/plan_paretos.json y acá se
    # fusiona al principio del plan. Si SEO marca una URL como CRÍTICA, es crítica: el
    # agente prioriza lo suyo por debajo.
    #
    # Nada de esto salta ninguna compuerta: las tareas entran al plan y recorren el mismo
    # camino (borrador → QA → hechos → verificación semántica → aprobación humana).
    paretos = []
    ruta_par = os.path.join(HOME, "data", "plan_paretos.json")
    if os.path.exists(ruta_par):
        try:
            pr = json.load(open(ruta_par, encoding="utf-8"))
        except Exception as e:
            print(f"  ⚠ data/plan_paretos.json ilegible: {e}")
            pr = {}
        # `plan` son las tareas editoriales (actualizar/defender una URL) y `anexos` las
        # consolidaciones por canibalización, que son otra cosa: ahí la decisión no es
        # «actualizar», es «cuál URL se queda».
        for t in list(pr.get("plan", [])) + list(pr.get("anexos", [])):
            t = dict(t)
            t["cola"] = "Cola 0 · Paretos (SEO)"
            # La prioridad del equipo se traduce a la urgencia del pipeline. El orden lo puso
            # SEO: acá solo se traduce a vocabulario, no se reordena.
            _pr = (str(t.get("prioridad", "")).strip().lower()
                   .replace("í", "i").replace("á", "a").replace("ó", "o"))
            t.setdefault("urgencia", {"critica": "URGENTE", "alta": "ALTA",
                                      "media": "MEDIA", "baja": "BAJA"}.get(_pr, "MEDIA"))
            if t.get("accion") == "CONSOLIDAR":
                t["urgencia"] = "URGENTE"
                t["razones"] = [
                    f"Canibalización detectada por el equipo de SEO: «{t.get('query','—')}»",
                    f"Decisión: {t.get('decision','—')}",
                    f"Acción en la URL primaria: {t.get('accion_especifica','—')}",
                    f"Afecta también a {t.get('url_secundaria','—')}",
                ]
            else:
                t["razones"] = [
                    f"Instrucción del equipo de SEO (plan de paretos): "
                    f"{t.get('prioridad','')} · orden {t.get('orden_seo','?')}",
                    f"Rol editorial: {t.get('rol_editorial','—')} · "
                    f"mecanismo {t.get('mecanismo','—')}",
                    f"Acción de defensa: {t.get('accion_defensa','—')}",
                ]
                if t.get("fecha_limite"):
                    # Referencia, NO vencimiento. El equipo aclaró que esas fechas son del
                    # plan original y no se deben considerar: es backlog que quedó pendiente,
                    # no trabajo atrasado. Se muestran como contexto y nada más.
                    t["razones"].append(
                        f"Ventana de referencia del plan original (no vinculante): "
                        f"{t['fecha_limite']}")
                if t.get("que_no_tocar"):
                    t["razones"].append(f"NO TOCAR: {t['que_no_tocar']}")
            t["evidencia"] = [{
                "senal": "plan_de_paretos_seo",
                "archivo": pr.get("meta", {}).get("archivo"),
                "prioridad": t.get("prioridad"), "orden_seo": t.get("orden_seo"),
                "cluster": t.get("cluster"), "tipo": t.get("tipo"),
                "rol_editorial": t.get("rol_editorial"), "mecanismo": t.get("mecanismo"),
                "metricas": t.get("metricas"), "riesgo": t.get("riesgo"),
                "fecha_limite": t.get("fecha_limite"),
                "que_no_tocar": t.get("que_no_tocar"),
                "enlaces_a_insertar": t.get("enlaces_a_insertar"),
            }]
            paretos.append(t)
        if paretos:
            print(f"  Cola 0 (paretos SEO): {len(paretos)} tareas del equipo "
                  f"({len(pr.get('plan', []))} editoriales + {len(pr.get('anexos', []))} consolidaciones)")

    tareas += paretos
    resumen["paretos_seo"] = len(paretos)

    # --- Cola 3: huecos de keyword (Ahrefs), se suman a las tareas
    gaps = cola3_gaps(posts)
    tareas += gaps
    resumen["crear"] = len(gaps)

    # Orden global de §3 de la skill:
    # --- Qué ya se produjo ----------------------------------------------------------------
    # Cruce de estado.json y los borradores en disco. Se guardan los slugs TAL CUAL, sin
    # normalizar, porque el cruce tiene una sutileza que casi me come 136 tareas: un pareto es
    # ACTUALIZAR una URL que YA EXISTE en el blog. Si se comparara contra los posts publicados,
    # todos los paretos aparecerían como «ya producidos» y ninguno se haría nunca.
    #   · una tarea de CREAR   -> ya está hecha si existe el slug pelado
    #   · una tarea de ACTUALIZAR -> ya está hecha si existe <slug>-revision
    _PRODUCIDAS = set()
    try:
        _est = json.load(open(os.path.join(HOME, "data", "estado.json"), encoding="utf-8"))
        for _p in _est.get("publicaciones", []):
            _s = str(_p.get("slug") or "").strip()
            if _s:
                _PRODUCIDAS.add(_s)
    except (OSError, ValueError):
        pass
    _dir_d = os.path.join(HOME, "data", "drafts")
    if os.path.isdir(_dir_d):
        for _f in os.listdir(_dir_d):
            if _f.endswith(".json") and not any(x in _f for x in ("_qa", "_hechos", "_verificacion")):
                try:
                    _d = json.load(open(os.path.join(_dir_d, _f), encoding="utf-8"))
                    _s = str(_d.get("slug") or "").strip()
                    if _s:
                        _PRODUCIDAS.add(_s)
                except (OSError, ValueError):
                    pass

    # ORDEN DE ATENCIÓN: lo define _pase() acá abajo — novedades que caducan primero, después el
    # plan de paretos del equipo de SEO, después el resto. Ver el docstring de _pase().
    orden = {"URGENTE": 0, "ALTA": 1, "MEDIA": 2, "BAJA": 3}

    def _pase(t):
        """En qué turno se atiende la tarea. Decisión de Dana (13-10-2026).

        El orden anterior ponía TODA la Cola 1 por delante de la Cola 0, y el resultado fue que los
        paretos del equipo de SEO nunca llegaban a su turno: el radar encuentra entre 4 y 9
        novedades por día, así que siempre había una novedad «más urgente» y las 136 URLs del plan
        de paretos se quedaron en 1 atendida (0,7 %) después de una semana.

        La regla ahora:
          0. Novedades que CADUCAN o vienen de fuente de peso 9-10: van primero, sin discusión.
             Una condonación que vence el 11 de noviembre no puede esperar a mañana.
          1. El plan de paretos del equipo de SEO: es una instrucción del equipo, no una sugerencia.
          2. El resto de las novedades: se cubren, pero no le roban el turno a lo que ya rankea.
          3. Cola 2 · y 4. Cola 3 (huecos de keyword).

        OJO: que los paretos vayan antes que el resto de las novedades NO significa que un día con
        novedades se los salte. El orden de esta función se INTERCALA después (ver más abajo, en
        `intercalar`): con dos turnos por día sale una novedad y un pareto, y en un día sin
        novedades salen los dos paretos. Dana lo pidió explícito el 15-10-2026: «los días sin
        novedades debes abordar los paretos».

        El 15-10-2026 esta función tuvo un `return 1` para los CREAR (para garantizar la fecha del
        día). Se sacó: en un día sin noticia, el turno es del equipo de SEO, no de un artículo nuevo
        por hueco de keyword.
        """
        cola = str(t.get("cola", ""))
        if cola.startswith("Cola 1") and t.get("al_frente"):
            return 0
        if cola.startswith("Cola 0"):
            return 1
        if cola.startswith("Cola 1"):
            return 2
        if t.get("temporada_cierre"):
            return 1
        if t.get("temporada"):
            return 1
        if t.get("obsoleta_por_fecha"):
            return 5
        if cola.startswith("Cola 2"):
            return 3
        return 4

    def _ya_producida(t):
        """¿Esta tarea ya tiene su pieza hecha?

        El plan se rearma todos los dias, asi que sin esto vuelve a listar como pendiente lo que ya
        se produjo — y el productor la toma otra vez. Paso dos veces: el 09-10-2026 quedaron DOS
        borradores del mismo tema (posts 231182 y 231184) compitiendo en Google, y el plan de hoy
        encabezaba con «precios de transferencia» y «pago de liquidacion», que ya estaban hechos.
        El cruce se hace por slug: una tarea de ACTUALIZAR produce <slug>-revision.
        """
        s = str(t.get("slug") or "")
        if not s:
            return False
        return (s in _PRODUCIDAS) or (f"{s}-revision" in _PRODUCIDAS)

    def peso(t):
        # El valor de una tarea no se mide igual en cada cola:
        #  · Cola 3 (gaps): volumen de búsqueda dividido por dificultad.
        #  · Cola 2 (actualizar): **impresiones recuperables** medidas con GSC. Ordenar por
        #    tráfico pasado ponía arriba páginas que ya no tienen margen y dejaba abajo las
        #    que tienen 50.000 impresiones con 0,1 % de CTR.
        #  · Cola 0 (paretos): manda el orden del equipo; no se recalcula nada.
        ev = t.get("evidencia") or []
        vol = next((e.get("volumen", 0) for e in ev if e.get("senal") == "gap_de_keyword"), 0)
        dif = next((e.get("dificultad", 1) for e in ev if e.get("senal") == "gap_de_keyword"), 1)
        #  · Cola 1 (novedades): manda el **impacto en el negocio**. No compite por tráfico
        #    todavía —nadie busca lo que acaba de salir— así que ordenarla por volumen o por
        #    sesiones la hundiría. Y ordenarla por peso de fuente sube los borradores de ley
        #    por encima de lo que ya rige y caduca.
        if str(t.get("cola", "")).startswith("Cola 0"):
            # Entrantes del monitoreo normativo: manda la urgencia que fijó el otro agente.
            score = t.get("impacto", 0)
        elif t.get("cola") == "Cola 1 · Normativa":
            score = t.get("impacto", 0)
        elif vol:
            score = vol * (1 / max(dif, 1))
        elif t.get("potencial_clics_mes"):
            score = t["potencial_clics_mes"]
        else:
            score = t.get("sesiones_90d", 0)
        return (_pase(t), orden.get(t["urgencia"], 9), -score)

    # Las ya producidas van al final (no se borran: quedan como registro de lo hecho).
    tareas.sort(key=lambda t: (_ya_producida(t),) + peso(t))
    for _t in tareas:
        _t["ya_producida"] = _ya_producida(_t)

    # --- INTERCALADO: que ninguna cola le tape el turno a la otra -------------------------
    # Los dos objetivos del pipeline importan igual —cubrir novedades y posicionar lo que ya
    # rankea— y con un orden estricto uno de los dos se queda sin turno. Pasó en las dos
    # direcciones: con las novedades primero, un día de 4-9 novedades dejaba a los paretos en 1
    # atendida de 136; con los paretos primero, las novedades se atrasaban. Alternando, con dos
    # turnos por día sale una novedad y un pareto, y en un día SIN novedades salen los dos paretos
    # —que es lo que Dana pidió el 15-10-2026: «los días sin novedades debes abordar los paretos».
    pendientes = [t for t in tareas if not t["ya_producida"]]
    producidas = [t for t in tareas if t["ya_producida"]]

    def grupo(t):
        cola = str(t.get("cola", ""))
        if cola.startswith("Cola 1") and t.get("al_frente"):
            return "urgente"
        if cola.startswith("Cola 0"):
            return "pareto"
        if cola.startswith("Cola 1"):
            return "novedad"
        return "resto"

    urgentes = [t for t in pendientes if grupo(t) == "urgente"]
    paretos = [t for t in pendientes if grupo(t) == "pareto"]
    novedades = [t for t in pendientes if grupo(t) == "novedad"]
    resto = [t for t in pendientes if grupo(t) == "resto"]

    alternado = []
    for nov, par in zip_longest(novedades, paretos):
        if nov is not None:
            alternado.append(nov)
        if par is not None:
            alternado.append(par)

    tareas = urgentes + alternado + resto + producidas

    plan = {
        "generado": datetime.now(timezone.utc).isoformat(),
        "universo": {"posts_analizados": len(posts), "urls_sitemap": len(urls)},
        "resumen": resumen,
        "tareas": tareas,
        "fuentes_pendientes": [
            "Ahrefs/GSC — caída de posiciones (GSC aún sin conectar en Ahrefs; "
            "solo afecta a esta señal, no a Cola 3)",
            "radar_latest.json — normativa nueva (Cola 1, aún sin primer ciclo)",
        ],
    }
    os.makedirs(os.path.join(HOME, "data"), exist_ok=True)
    # Escritura atómica: se vuelca a un temporal y se renombra. Si una corrida lenta termina
    # mientras alguien editó el plan a mano, el rename evita dejarlo a medias o pisarlo con
    # un archivo truncado. En Windows os.replace es atómico igual que en Linux.
    destino = os.path.join(HOME, "data", "plan_editorial.json")
    tmp = destino + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, destino)

    # --- Digest del dia ---------------------------------------------------------------------
    # El plan completo pesa ~750.000 caracteres (253 tareas de ~2.200 cada una) y el productor
    # usa el 5%: las primeras. Pero lo lee ENTERO, y eso se paga en cada una de las ~156 llamadas
    # al modelo de una corrida — el contexto llega a 148.000 tokens y cada respuesta tarda ~21 s.
    # Medido el 14-10-2026: el 91% del tiempo de la corrida es esperando al modelo, y la causa
    # principal es este archivo.
    #
    # Este digest lleva SOLO las tareas pendientes que de verdad pueden tocarle hoy, con los campos
    # que necesita para decidir y trabajar. El plan completo sigue existiendo para auditar.
    # Cada tarea trae campos que el productor NO usa y que pesan: `evidencia` (las señales crudas
    # de GSC/keywords) y `razones` (la explicación de por qué se eligió). Se recortan: para decidir
    # y escribir alcanza con esto. Baja el digest a la mitad otra vez.
    # `wp_post_id`, `url_canonica` y `categoria_id` son imprescindibles: sin ellos el productor no
    # sabe sobre qué URL trabajar y la ACTUALIZAR termina creando un `<slug>-revision`, que es la
    # URL duplicada que hay que evitar. Se perdían al adelgazar el plan (29-10-2026).
    CAMPOS_QUE_SIRVEN = (
        "task_id", "cola", "origen", "accion", "accion_especifica", "urgencia", "slug",
        "slug_sugerido", "titulo", "keyword_principal", "contexto", "brief", "tipo",
        "con_plazo", "al_frente", "peso", "impacto", "orden_seo", "prioridad",
        "wp_post_id", "url_canonica", "url", "categoria_id", "palabras_original", "gsc",
        "potencial_clics_mes", "razones", "temporada", "motivo_temporada", "obsoleta_por_fecha",
    )

    def _adelgazar(t):
        return {k: v for k, v in t.items() if k in CAMPOS_QUE_SIRVEN and v not in (None, "", [], {})}

    # --- FILTRO DURO: lo que se tocó hace poco no vuelve a entrar al plan ---------------
    # El enfriamiento de la Cola 2 no alcanzaba a las colas 0 y 1, ni a las tareas que ya
    # venían del plan del día anterior: el productor podía reescribir una pieza recién
    # publicada y borrar el trabajo del equipo. Acá se descarta toda tarea cuyo post se haya
    # modificado dentro de la ventana, salvo que venga pedida por la owner (origen «owner»
    # o tarea forzada `ext-`).
    _mod = {p.get("id"): p.get("modified") for p in posts if p.get("id")}
    _estado_pub = {}
    try:
        _est = json.load(open(os.path.join(HOME, "data", "estado.json"), encoding="utf-8"))
        for _p in (_est.get("publicaciones") or []):
            if _p.get("wp_post_id") and _p.get("fecha"):
                _estado_pub[_p["wp_post_id"]] = _p["fecha"]
    except Exception:
        pass
    _conservar = []
    for _t in tareas:
        _forzada = (_t.get("origen") == "owner") or str(_t.get("task_id", "")).startswith("ext-")
        _pid = _t.get("wp_post_id")
        if _forzada or not _pid:
            _conservar.append(_t)
            continue
        _d = dias_desde(_estado_pub.get(_pid) or _mod.get(_pid))
        if _d is not None and _d < ENFRIAMIENTO_DIAS:
            continue
        _conservar.append(_t)
    if len(_conservar) != len(tareas):
        print(f"  enfriamiento: {len(tareas) - len(_conservar)} tareas descartadas "
              f"(piezas tocadas en los últimos {ENFRIAMIENTO_DIAS} días)")
    tareas = _conservar

    PENDIENTES_EN_EL_DIGEST = 8
    pendientes = [_adelgazar(t) for t in tareas if not t.get("ya_producida")][:PENDIENTES_EN_EL_DIGEST]
    digest = {
        "generado": plan["generado"],
        "resumen": plan.get("resumen"),
        "nota": ("Solo las primeras tareas pendientes y con los campos que hacen falta, para no "
                 "cargar el plan completo. El plan entero esta en data/plan_editorial.json: NO "
                 "hace falta leerlo."),
        "tareas": pendientes,
        "total_tareas_en_el_plan": len(tareas),
        "tareas_pendientes_en_total": sum(1 for t in tareas if not t.get("ya_producida")),
    }
    ruta_digest = os.path.join(HOME, "data", "plan_del_dia.json")
    with open(ruta_digest, "w", encoding="utf-8") as f:
        json.dump(digest, f, ensure_ascii=False, indent=2)
    print(f"\n  digest del dia: {os.path.getsize(ruta_digest):,} caracteres "
          f"({len(pendientes)} tareas) — el plan completo pesa "
          f"{os.path.getsize(os.path.join(HOME, 'data', 'plan_editorial.json')):,}")
    return plan

# ---------------------------------------------------------------- salida

def imprimir(plan):
    print("=" * 78)
    print("ESTACIÓN 2 — DECISIÓN (radar triple)")
    print("=" * 78)
    u = plan["universo"]
    print(f"Analizados: {u['posts_analizados']} posts  ·  sitemap: {u['urls_sitemap']} URLs")
    r = plan["resumen"]
    print(f"Decisión: {r['crear']} CREAR · {r['actualizar']} ACTUALIZAR · {r['redirigir']} REDIRIGIR")
    print()
    if not plan["tareas"]:
        print("Sin tareas.")
        return
    for i, t in enumerate(plan["tareas"]):
        if i >= 25:
            print(f"  … y {len(plan['tareas']) - 25} tareas más (ver data/plan_editorial.json)")
            break
        print(f"[{t['urgencia']:7s}] {t['accion']:11s} {t['slug']}")
        # Las tareas del plan de paretos vienen del Excel del equipo de SEO y no traen
        # `titulo` ni `sesiones_90d`: traen la acción pedida y el contexto. Se imprimen
        # con .get() para que un origen nuevo nunca tumbe el informe.
        if t.get("titulo"):
            print(f"          «{t['titulo']}»")
        if t.get("url_objetivo"):
            print(f"          URL del equipo: {t['url_objetivo']}")
        if t.get("sesiones_90d"):
            print(f"          tráfico 90 d: {t['sesiones_90d']:,} sesiones")
        # Se deduplican y se cortan las razones: el plan de paretos trae 200 tareas y las
        # consolidaciones repiten la misma frase. Volcar todo convierte el informe en algo
        # que nadie lee, y un informe ilegible no sirve para decidir.
        vistas, mostradas = set(), 0
        for rz in t.get("razones", []):
            clave = rz[:60]
            if clave in vistas:
                continue
            vistas.add(clave)
            print(f"          · {rz[:118]}")
            mostradas += 1
            if mostradas >= 6:
                break
        rd = t.get("redirect_301")
        if rd:
            print(f"          ↳ 301: {rd['de']}  →  {rd['a']}")
        print()

if __name__ == "__main__":
    p = decidir()
    if "--json" in sys.argv:
        print(json.dumps(p, ensure_ascii=False, indent=2))
    else:
        imprimir(p)
