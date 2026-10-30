#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Verificador independiente de un post de SAD MEX.

Sirve para NO tener que creerle al pipeline: lee lo que REALMENTE quedó guardado
en WordPress y lo compara contra el borrador local, campo por campo.

Uso:
    python3 scripts/verificar.py --post 231158 --draft task_001
    python3 scripts/verificar.py --post 231158          # solo lo que hay en WP
"""
import json, os, re, sys, argparse, base64, importlib.util, urllib.request, urllib.error

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = "https://siemprealdia.co/mexico"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")

OK, MAL, WARN = "  ✓", "  ✗", "  ⚠"


def cargar_wp():
    spec = importlib.util.spec_from_file_location(
        "wpp", os.path.join(HOME, "scripts", "wp_publish.py"))
    wpp = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wpp)
    env = wpp.load_env(os.path.join(HOME, ".env"))
    return wpp, wpp.WordPress(BASE, env["WP_USER"],
                              wpp.normalize_password(env["WP_USER"], env["WP_APP_PASSWORD"]))


def texto_visible(h):
    """El texto que ve el lector, sin etiquetas ni comentarios de bloque."""
    import html as _h
    h = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", h or "", flags=re.S | re.I)
    h = re.sub(r"<!--.*?-->", " ", h, flags=re.S)
    return " ".join(_h.unescape(re.sub(r"<[^>]+>", " ", h)).split())


def _ability(wp, nombre, **entrada):
    """Ejecuta una ability de WordPress por REST.

    Ruta medida a golpes, no documentada:
      · las abilities de SOLO LECTURA exigen método GET (con POST devuelven
        HTTP 405 «las capacidades de solo lectura requieren el método GET»);
      · el input va ANIDADO bajo `input[...]`; pasado suelto devuelve HTTP 400
        «post_id es una propiedad necesaria de input».

    Esto permite leer Rank Math —y cualquier otra ability— con solo la Application
    Password: sin MCP, sin plugin intermediario y sin abrir el editor.
    """
    q = urllib.parse.urlencode({f"input[{k}]": v for k, v in entrada.items()})
    st, d = wp._req_root("GET", f"/wp-abilities/v1/abilities/{nombre}/run?{q}")
    if st == 200 and isinstance(d, dict):
        return d.get("data", d)
    return d if st == 200 else None


def get_rankmath(wp, pid):
    """Lee los metadatos SEO y el schema de Rank Math por la vía de las abilities.

    Antes esto intentaba `/rankmath/v1/getMeta`, que **no existe** (404): el plugin
    solo expone `updateMeta` y `toolsAction`. Por eso el verificador decía «no se
    pudo leer» y había que mirar el editor a ojo.
    """
    seo = _ability(wp, "rank-math/get-post-seo-meta", post_id=pid) or {}
    esq = _ability(wp, "rank-math/get-post-schema", post_id=pid) or {}
    if not seo and not esq:
        return None
    return {"seo": seo, "schema": esq}


def revisar(pid, draft_path=None):
    wpp, wp = cargar_wp()
    st, post = wp.get_post(pid)
    if st != 200:
        print(f"✗ no se pudo leer el post {pid} (HTTP {st}): "
              f"{json.dumps(post, ensure_ascii=False)[:200]}")
        return 1

    print("=" * 74)
    print(f"VERIFICACIÓN INDEPENDIENTE · post {pid}")
    print("=" * 74)
    print(f"\n【 En WordPress 】")
    print(f"{OK} status          : {post.get('status')}"
          + ("   ← es borrador, no está publicado" if post.get("status") == "draft" else ""))
    print(f"{OK} slug            : {post.get('slug')}")
    print(f"{OK} título          : {re.sub('<[^>]+>', '', post.get('title', {}).get('rendered', ''))}")
    print(f"{OK} imagen destacada: {post.get('featured_media') or '— NINGUNA'}")
    print(f"{OK} categorías      : {post.get('categories')}")
    print(f"{OK} etiquetas       : {len(post.get('tags') or [])} etiquetas")
    html = (post.get("content", {}).get("raw")
            or post.get("content", {}).get("rendered", "") or "")
    nwp = len(re.findall(r"<!-- wp:", html))
    es_revision = draft_path and "revision" in (post.get("slug") or "")
    print(f"{OK if nwp else MAL} bloques wp:    : {nwp}"
          + ("" if nwp else "   ← HTML crudo, no bloques de WordPress"))
    print(f"{OK if post.get('featured_media') else MAL} "
          f"(sin imagen destacada el borrador NO cumple el estándar)")

    rm = get_rankmath(wp, pid)
    print(f"\n【 Rank Math 】")
    if not rm:
        print(f"{WARN} no se pudo leer Rank Math por las abilities. "
              f"Verifícalo a ojo en el editor → panel de Rank Math.")
    else:
        seo = rm.get("seo") or {}
        for k, etq in (("title", "meta título"), ("description", "meta descripción"),
                       ("focus_keyword", "keyword principal"), ("robots", "robots"),
                       ("canonical", "canónica")):
            v = seo.get(k)
            print(f"{OK if v else MAL} {etq:18s}: "
                  f"{json.dumps(v, ensure_ascii=False)[:74] if v else '— VACÍO'}")

        # La puntuación de Rank Math la calcula el navegador al abrir el editor. En un
        # borrador que nunca se abrió vale 0: no se puede confirmar la regla «>80» por
        # API en un artículo recién creado, y decirlo es parte de verificar bien.
        score = seo.get("seo_score") or 0
        if score:
            print(f"{OK if score > 80 else WARN} puntuación SEO    : {score} "
                  f"({'cumple la regla >80' if score > 80 else 'POR DEBAJO de 80'})")
        else:
            print(f"{WARN} puntuación SEO    : 0 — se calcula al abrir el editor; "
                  f"no se puede confirmar >80 desde acá")

        txt_schema = json.dumps(rm.get("schema"), ensure_ascii=False)
        tipos = [t for t in ("BlogPosting", "FAQPage", "Article") if t in txt_schema]
        print(f"{OK if tipos else WARN} schema            : "
              f"{', '.join(tipos) or '— ninguno'}")

    # comparación con el borrador local
    if draft_path:
        p = draft_path if os.path.isabs(draft_path) else \
            os.path.join(HOME, "data", "drafts", f"{draft_path}.json")
        if not os.path.exists(p):
            print(f"\n{WARN} no existe el borrador {p}")
            return 1
        d = json.load(open(p, encoding="utf-8"))
        print(f"\n【 Borrador local vs WordPress 】")
        es_actualizar = (str(d.get("accion") or "")).strip().lower() in \
            ("actualizar", "actualiza", "refresh")
        pruebas = [
            ("título (H1)",   d.get("h1"),          re.sub("<[^>]+>", "", post.get("title", {}).get("rendered", ""))),
            # El extracto de WordPress es el SUMARIO de la pieza, no la meta descripción: comparar
            # contra la meta producía una discrepancia falsa en cada verificación (29-10-2026).
            ("extracto",      d.get("sumario") or d.get("meta_description"),
             post.get("excerpt", {}).get("raw") or re.sub("<[^>]+>", "", post.get("excerpt", {}).get("rendered", ""))),
            ("texto visible", texto_visible(d.get("html", "")), texto_visible(html)),
        ]
        # En una ACTUALIZACIÓN el post vivo conserva su propio slug, categoría y etiquetas
        # (cmd_aplicar no los toca); el borrador local trae slug de trabajo `-revision` y
        # metadatos por defecto, así que comparar esos tres campos siempre da falsas
        # discrepancias. Solo se comparan para piezas CREAR.
        if not es_actualizar:
            pruebas.insert(0, ("categoría",     d.get("categoria_id"), (post.get("categories") or [None])[0]))
            pruebas.insert(1, ("nº etiquetas",  len(d.get("tag_ids") or []), len(post.get("tags") or [])))
            # En una revisión el slug de WordPress lleva sufijo a propósito. El borrador
            # puede traerlo ya (si se re-procesa), así que no se duplica.
            slug_wp = post.get("slug") or ""
            slug_d = d.get("slug") or ""
            esperado = slug_d if (not es_revision or slug_d.endswith("-revision")) \
                else slug_d + "-revision"
            pruebas.insert(0, ("slug", esperado, slug_wp))
        fallos = 0
        for nombre, esperado, real in pruebas:
            igual = str(esperado) == str(real)
            if not igual:
                fallos += 1
            print(f"{OK if igual else MAL} {nombre:14s}: local={str(esperado)[:42]:44s} wp={str(real)[:42]}")

        # la keyword en sus 6 lugares
        qa_p = p.replace(".json", "_qa.json")
        if os.path.exists(qa_p):
            q = json.load(open(qa_p, encoding="utf-8"))
            ubi = q.get("ubicaciones_keyword") or {}
            if ubi:
                print(f"\n【 Keyword principal 】«{q.get('keyword_principal')}»"
                      f" · densidad {q.get('densidad_keyword')} %")
                for k, v in ubi.items():
                    bien = v >= 1 if k.startswith("H2") else bool(v)
                    print(f"{OK if bien else MAL} {k}" + (f": {v}" if k.startswith("H2") else ""))
        print(f"\n{'✓ Coincide todo.' if not fallos else f'✗ {fallos} discrepancia(s) entre el borrador y WordPress.'}")
        return 0 if not fallos else 1
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--post", type=int, required=True, help="ID del post en WordPress")
    ap.add_argument("--draft", help="nombre del borrador local (sin .json), para comparar")
    a = ap.parse_args()
    sys.exit(revisar(a.post, a.draft))
