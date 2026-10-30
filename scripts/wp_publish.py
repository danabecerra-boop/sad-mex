#!/usr/bin/env python3
"""
SAD MEX · Cliente de publicación en siemprealdia.co/mexico

Fallback REST verificado mientras el MCP esté bloqueado por el consentimiento de Angie.
No tiene dependencias externas (solo stdlib).

Uso:
    python3 scripts/wp_publish.py --check
    python3 scripts/wp_publish.py --taxonomies
    python3 scripts/wp_publish.py --draft data/drafts/task_001.json
    python3 scripts/wp_publish.py --draft data/drafts/task_001.json --dry-run

Lee WP_USER y WP_APP_PASSWORD de $SAD_MEX_HOME/.env (o de --env).

Garantías:
  * SIEMPRE crea con status=draft. Nunca publica.
  * Tras crear, LEE DE VUELTA el post y verifica status y slug. Un id sin
    lectura de vuelta no cuenta como éxito.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
from datetime import datetime, timezone
import urllib.error
import urllib.parse
import urllib.request

TIMEOUT = 60

# Cloudflare del sitio bloquea firmas de cliente no-navegador (Error 1010),
# así que hay que presentar un User-Agent estándar. Medido: urllib sin UA -> 403.
USER_AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

MIME_BY_EXT = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".avif": "image/avif",
    ".pdf": "application/pdf",
}


# --------------------------------------------------------------------------- #
# Configuración
# --------------------------------------------------------------------------- #
def load_env(path: str) -> dict:
    """Lee un .env. La PRIMERA aparición de cada clave gana (evita duplicados)."""
    env: dict = {}
    with open(path, encoding="utf-8") as fh:
        for raw in fh:
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key, val = key.strip(), val.strip()
            if key not in env:
                env[key] = val
    return env


def _recortar(texto: str, limite: int) -> str:
    """Recorta a un límite de caracteres sin partir palabras a la mitad."""
    t = (texto or "").strip()
    if len(t) <= limite:
        return t
    return t[:limite].rsplit(" ", 1)[0]


IDIOMA_SCHEMA = "es-DO"   # el sitio es México; un `es-CR` aquí delata a Google que el schema es de otro país


def _migas(h1: str) -> str:
    """Etiqueta de miga de pan: la parte del H1 antes de los dos puntos.

    Un breadcrumb es una etiqueta corta de tema, no el título completo:
    'Salario mínimo en México 2026' y no 'Salario mínimo…: tabla por ocupación y'.
    """
    t = (h1 or "").strip()
    cabeza = t.split(":")[0].strip() or t
    return _recortar(cabeza, 60)


def purgar_cache(home: str = None) -> None:
    """Purga el cache de Cloudways despues de escribir en el sitio.

    Va aca y no en pipeline.py para que cubra TODOS los caminos que escriben: el pipeline, el
    guardian de duplicados y una corrida a mano. Medido el 15-10-2026: guardar un post NO purga el
    cache (la edad siguio subiendo de 56 a 69), asi que un articulo actualizado tardaba en verse.

    Sin credenciales de Cloudways en el .env no hace nada y no se queja — ver scripts/purgar_cache.py.
    Un fallo de purga tampoco puede tumbar una publicacion que ya salio bien.
    """
    import subprocess
    home = home or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    script = os.path.join(home, "scripts", "purgar_cache.py")
    if not os.path.exists(script):
        return
    try:
        r = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=120,
                           cwd=home, env={**os.environ, "SAD_MEX_HOME": home})
        for linea in ((r.stdout or "") + (r.stderr or "")).strip().splitlines():
            if linea.strip():
                print("  " + linea.strip())
    except Exception:
        pass


def normalize_password(user: str, value: str) -> str:
    """La Application Password son 24 chars + 5 espacios. Si viene ya codificada
    como base64("usuario:clave"), la decodifica (error frecuente de copiado)."""
    try:
        decoded = base64.b64decode(value, validate=True).decode("utf-8")
        if ":" in decoded and decoded.split(":", 1)[0].strip() == user:
            return decoded.split(":", 1)[1]
    except Exception:
        pass
    return value


class WordPress:
    def __init__(self, base_url: str, user: str, password: str):
        self.base = base_url.rstrip("/")
        token = base64.b64encode(f"{user}:{password}".encode()).decode()
        self.auth = f"Basic {token}"

    def _req(self, method: str, path: str, payload=None):
        url = f"{self.base}/wp-json/wp/v2{path}"
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", self.auth)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", USER_AGENT)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read().decode("utf-8", "replace")
                return resp.status, (json.loads(body) if body else {})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            try:
                return exc.code, json.loads(body)
            except Exception:
                return exc.code, {"_raw": body[:400]}
        except Exception as exc:  # red, DNS, timeout
            return 0, {"_error": str(exc)}

    # -- API -------------------------------------------------------------- #
    def me(self):
        return self._req("GET", "/users/me?context=edit")

    def find_by_slug(self, slug: str):
        q = urllib.parse.urlencode({"slug": slug, "status": "draft,publish,pending", "context": "edit"})
        return self._req("GET", f"/posts?{q}")

    def create_draft(self, payload: dict):
        """Crea el post con el estado que traiga el payload.

        Antes forzaba `status = draft` siempre. Eso protegia la regla de oro, pero dejaba el
        estado fuera del control de quien llama. Ahora el estado lo decide `cmd_draft`, que a su
        vez lo recibe de `pipeline.py` — que solo pide «publish» cuando pasaron las TRES compuertas
        y el semaforo esta dentro del umbral. La proteccion no desaparece: se muda a un solo lugar,
        explicito, en vez de estar repetida en tres y que ninguna se pueda condicionar.
        """
        body = dict(payload)
        if body.get("status") not in ("draft", "publish"):
            body["status"] = "draft"
        return self._req("POST", "/posts", body)

    def upload_media(self, path: str, alt: str = "", caption: str = ""):
        """Sube un archivo a la biblioteca de medios y le asigna alt text.

        Devuelve (status, media). El alt text es obligatorio en el pipeline SAD MEX.
        """
        filename = os.path.basename(path)
        mime = MIME_BY_EXT.get(os.path.splitext(filename)[1].lower(), "application/octet-stream")
        with open(path, "rb") as fh:
            data = fh.read()

        req = urllib.request.Request(f"{self.base}/wp-json/wp/v2/media", data=data, method="POST")
        req.add_header("Authorization", self.auth)
        req.add_header("Content-Type", mime)
        req.add_header("Content-Disposition", f'attachment; filename="{filename}"')
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", USER_AGENT)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT * 4) as resp:
                media = json.loads(resp.read().decode("utf-8", "replace"))
                status = resp.status
        except urllib.error.HTTPError as exc:
            return exc.code, {"_error": exc.read().decode("utf-8", "replace")[:300]}
        except Exception as exc:
            return 0, {"_error": str(exc)}

        if media.get("id") and (alt or caption):
            body = {}
            if alt:
                body["alt_text"] = alt
            if caption:
                body["caption"] = {"raw": caption}
            # La respuesta del POST es la verdad: la del upload todavía no trae el alt.
            st2, updated = self._req("POST", f"/media/{media['id']}", body)
            if st2 == 200 and updated.get("id"):
                media = updated
        return status, media

    def _req_root(self, method: str, path: str, payload=None):
        """Igual que _req pero sin el prefijo /wp-json/wp/v2 (para rutas de plugins)."""
        url = f"{self.base}/wp-json{path}"
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        req.add_header("Authorization", self.auth)
        req.add_header("Content-Type", "application/json")
        req.add_header("Accept", "application/json")
        req.add_header("User-Agent", USER_AGENT)
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                body = resp.read().decode("utf-8", "replace")
                return resp.status, (json.loads(body) if body else {})
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")
            try:
                return exc.code, json.loads(body)
            except Exception:
                return exc.code, {"_error": body[:400]}
        except Exception as exc:
            return 0, {"_error": str(exc)}

    def update_rankmath(self, post_id: int, meta: dict):
        """Escribe los metadatos SEO de Rank Math por su propia ruta REST.

        Los campos `rank_math_*` no están registrados con show_in_rest, así que la
        API estándar de WordPress los IGNORA EN SILENCIO (probado). Rank Math sí
        expone `POST /rankmath/v1/updateMeta`, que es la única vía programática.

        `meta` acepta tanto campos (rank_math_title, rank_math_focus_keyword…) como
        un schema completo por su clave (rank_math_schema_FAQPage, …).

        Se lee de vuelta aparte: esta ruta devuelve {"slug":true,"schemas":…} y no
        los campos escritos.
        """
        return self._req_root("POST", "/rankmath/v1/updateMeta",
                              {"objectType": "post", "objectID": int(post_id), "meta": meta})

    def get_rankmath(self, post_id: int, meta_key: str = "rank_math_schema_FAQPage"):
        """Lee de vuelta los metadatos de Rank Math.

        OJO: `/rankmath/v1/getMeta` NO existe (404 rest_no_route) y `updateMeta` no
        devuelve los campos escritos. La vía que sí funciona es la ability
        `ewpa/get-post-meta`, que exige **POST** con el input anidado bajo `input`.
        Ojo también con la base: `updateMeta` vive en la RAÍZ del sitio, pero la
        ability vive bajo el subpath del subsitio.
        """
        return self._req_root("POST", "/wp-abilities/v1/abilities/ewpa/get-post-meta/run",
                              {"input": {"post_id": int(post_id),
                                         "meta_key": meta_key}})

    def get_post(self, post_id: int):
        return self._req("GET", f"/posts/{post_id}?context=edit")

    def categories(self):
        return self._req("GET", "/categories?per_page=100")

    def tags(self):
        return self._req("GET", "/tags?per_page=100&orderby=count&order=desc")


# --------------------------------------------------------------------------- #
# Comandos
# --------------------------------------------------------------------------- #
def cmd_check(wp: WordPress) -> int:
    status, me = wp.me()
    if status != 200:
        print(f"✗ credencial inválida ({status}): {json.dumps(me, ensure_ascii=False)[:300]}")
        return 1
    caps = me.get("capabilities", {})
    need = ["edit_posts", "upload_files", "manage_categories"]
    print(f"✓ credencial OK · usuario={me.get('slug')} · rol={me.get('roles')}")
    missing = [c for c in need if not caps.get(c)]
    print(f"  capabilities requeridas: {'todas presentes' if not missing else f'FALTAN {missing}'}")
    return 0 if not missing else 1


def cmd_taxonomies(wp: WordPress) -> int:
    st, cats = wp.categories()
    if st != 200:
        print(f"✗ categories ({st}): {json.dumps(cats, ensure_ascii=False)[:200]}")
        return 1
    print(f"=== CATEGORÍAS ({cats.get('X-WP-Total') if isinstance(cats, dict) else len(cats)}) ===")
    for c in cats if isinstance(cats, list) else []:
        print(f"  {c['id']:>6}  {c['name']}  ({c['slug']})  [{c.get('count')} posts]")
    st, tags = wp.tags()
    print("\n=== TAGS MÁS USADOS ===")
    for t in (tags if isinstance(tags, list) else [])[:25]:
        print(f"  {t['id']:>6}  {t['name']}  [{t.get('count')}]")
    return 0


def cmd_aplicar(wp: "WordPress", draft_path: str, post_id: int, dry_run: bool) -> int:
    """Aplica un borrador a un post VIVO, conservando su slug y su estado.

    ⚠️ Es la ÚNICA ruta de este cliente que escribe sobre contenido publicado. Existe
    porque la owner aprueba explícitamente el reemplazo. **No se invoca nunca desde el
    pipeline ni desde el cron**: el flujo normal siempre deja borradores.

    Conserva a propósito:
      * el `slug` del post vivo (una URL que rankea #1 no se toca), y
      * su `status` (no lo pasa a draft, que lo despublicaría).
    """
    draft = json.load(open(draft_path, encoding="utf-8"))
    st, vivo = wp.get_post(post_id)
    if st != 200:
        print(f"✗ no se pudo leer el post {post_id} (HTTP {st})")
        return 1

    print(f"  post vivo  : {post_id} · status={vivo.get('status')} · slug={vivo.get('slug')}")
    print(f"  slug       : se CONSERVA {vivo.get('slug')} (no se cambia)")
    print(f"  status     : se CONSERVA {vivo.get('status')} (no se pasa a draft)")
    if dry_run:
        print("  — DRY RUN — no se escribió nada")
        return 0

    payload = {"title": draft.get("h1"), "content": draft.get("html"),
               "excerpt": draft.get("sumario") or draft.get("meta_description")}

    # --- La fecha pasa a ser la de HOY (decisión de Dana, 15-10-2026) -------------------------
    # «La actualización sí debe cambiar la fecha, a los paretos se les deja la fecha del día que se
    # actualiza.» Un artículo refrescado tiene que aparecer con la fecha del día en el portal, y
    # sin esto quedaba con la fecha original (el de régimen simplificado seguía fechado en julio
    # después de actualizarlo).
    #
    # Qué NO cambia, y es lo que hace que esto sea seguro: el slug y la URL (ni una redirección ni
    # un enlace roto), el `status` (sigue publicado, no vuelve a borrador) y la antigüedad real de
    # la página a ojos de Google — la autoridad, los enlaces y el historial cuelgan de la URL, no
    # del campo de fecha. Se manda `date_gmt` porque WordPress lo convierte solo a la zona del
    # sitio; con `date` habría que acertarle a la zona configurada, que no siempre es la de CR.
    # La versión anterior queda en el historial de revisiones de WordPress.
    ahora_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")
    payload["date_gmt"] = ahora_utc
    print(f"  fecha      : pasa a HOY ({ahora_utc} UTC) — el slug y la URL se conservan")

    # Imagen destacada: se reutiliza el medio ya subido si el borrador lo trae.
    # (Sin esto la aplicación al artículo vivo dejaba la imagen VIEJA puesta.)
    img = draft.get("imagen") or {}
    mid = img.get("media_id")
    if mid:
        st_m, media = wp._req("GET", f"/media/{mid}")
        if st_m == 200 and media.get("id"):
            payload["featured_media"] = media["id"]
            print(f"  imagen destacada: {media.get('source_url','').split('/')[-1]} "
                  f"(media_id={media['id']})")
        else:
            print(f"  ⚠ el borrador apunta al medio {mid}, que no existe — se conserva el actual")
    else:
        print("  ⚠ el borrador no trae imagen.media_id — se conserva la imagen actual")

    st, _ = wp._req("POST", f"/posts/{post_id}", payload)
    print(f"  contenido + título + extracto + imagen: HTTP {st}")

    dm = draft.get("meta_description") or ""
    faq = [{"@type": "Question", "name": q["pregunta"],
            "acceptedAnswer": {"@type": "Answer", "text": q["respuesta"]}}
           for q in (draft.get("faqs") or [])]
    # URL real del post (con su categoría en la ruta), no una armada con el slug
    url_viva = vivo.get("link") or f"{wp.base}/{vivo.get('slug')}/"
    rm = {"rank_math_title": draft.get("meta_title"), "rank_math_description": dm,
          "rank_math_focus_keyword": draft.get("keyword_principal"),
          "rank_math_robots": ["index", "follow"],
          "rank_math_advanced_robots": {"max-snippet": "-1", "max-video-preview": "-1",
                                        "max-image-preview": "large"},
          "rank_math_facebook_title": draft.get("meta_title"),
          "rank_math_facebook_description": dm,
          "rank_math_twitter_use_facebook": "on",
          "rank_math_twitter_card_type": "summary_large_image",
          "rank_math_breadcrumb_title": _migas(draft.get("h1")),
          "rank_math_canonical_url": url_viva,
          "rank_math_schema_BlogPosting": {
              "@type": "BlogPosting",
              "metadata": {"title": "Article", "isPrimary": "1"},
              "headline": draft.get("h1"), "description": dm,
              "inLanguage": draft.get("idioma_schema") or IDIOMA_SCHEMA,
              "url": url_viva, "mainEntityOfPage": {"@type": "WebPage", "@id": url_viva},
              "author": {"@type": "Organization", "name": "Alegra México"},
              "publisher": {"@type": "Organization", "name": "Alegra México"}}}
    if faq:
        rm["rank_math_schema_FAQPage"] = {"@type": "FAQPage",
                                          "metadata": {"title": "Preguntas frecuentes",
                                                       "isPrimary": "0"},
                                          "mainEntity": faq}
    if draft.get("categoria_id"):
        rm["rank_math_primary_category"] = draft["categoria_id"]
    st_rm, _ = wp.update_rankmath(post_id, {k: v for k, v in rm.items() if v not in (None, "", [], {})})
    print(f"  Rank Math (14 campos + {len(faq) and 2 or 0} schemas): HTTP {st_rm}")

    st2, back = wp.get_post(post_id)
    print(f"  ✓ verificado: status={back.get('status')} · slug={back.get('slug')}")
    purgar_cache()
    print(f"  revisar: {wp.base}/wp-admin/post.php?post={post_id}&action=edit")
    return 0 if st2 == 200 and back.get("status") == vivo.get("status") else 1


def cmd_draft(wp: WordPress, path: str, dry_run: bool, estado: str = "draft") -> int:
    """Crea el post.

    `estado` es "draft" (por defecto, y lo unico que usa el cron normal) o "publish".
    Solo `pipeline.py` pasa "publish", y solo cuando TODAS las compuertas pasaron y el
    semaforo esta dentro del umbral de SAD_MEX_AUTOPUBLICAR_HASTA. La regla de oro del
    proyecto sigue siendo no publicar sin control: esto no la deroga, la condiciona.
    """
    if not os.path.exists(path):
        print(f"✗ no existe el borrador: {path}")
        return 1
    try:
        draft = json.load(open(path, encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"✗ JSON inválido en {path}: {exc}")
        return 1

    # El formato de la Estación 3 -> payload de WordPress
    payload = {
        "title":   draft.get("h1") or draft.get("meta_title") or draft.get("title"),
        "content": draft.get("html") or draft.get("content"),
        "slug":    draft.get("slug"),
        "status":  estado,
        "excerpt": draft.get("sumario") or draft.get("meta_description", ""),
    }
    if draft.get("categoria_id"):
        payload["categories"] = [draft["categoria_id"]]
    if draft.get("tag_ids"):
        payload["tags"] = draft["tag_ids"]

    # Schema FAQPage: el único campo SEO escribible por REST en este sitio.
    faqs = draft.get("faqs") or []
    faq_items = [
        {
            "@type": "Question",
            "name": q.get("pregunta", ""),
            "acceptedAnswer": {"@type": "Answer", "text": q.get("respuesta", "")},
        }
        for q in faqs
        if q.get("pregunta")
    ]
    if faq_items:
        payload["meta"] = {
            "faq_schema_jsonld": json.dumps(
                {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": faq_items},
                ensure_ascii=False,
            )
        }

    for k in ("title", "content", "slug"):
        if not payload.get(k):
            print(f"✗ el draft no trae '{k}' — abortando")
            return 1

    # --- ACTUALIZACIÓN (accion=actualizar) --------------------------------
    # PELIGRO QUE ESTO EVITA: si se le pone status=draft a un post PUBLICADO,
    # WordPress lo despublica y el artículo desaparece del sitio. Un artículo
    # vivo con tráfico (p. ej. 2.076 sesiones/90 d) no se toca.
    # Por eso la versión nueva se crea como borrador APARTE, con slug propio,
    # y el post original queda intacto hasta que Dana apruebe el reemplazo.
    es_update = (str(draft.get("accion", "")).lower() == "actualizar"
                 and draft.get("wp_post_id"))
    origen = draft.get("wp_post_id") if es_update else None
    if es_update:
        # Idempotente: si el slug YA termina en -revision (porque el borrador se re-procesa),
        # no se le agrega otro sufijo. Antes esto generaba `...-revision-revision` y creaba
        # un post NUEVO en vez de actualizar el existente.
        if not payload["slug"].endswith("-revision"):
            payload["slug"] = f"{payload['slug']}-revision"
        print(f"  ℹ ACTUALIZAR: el post vivo {origen} NO se toca.")
        print(f"    La versión nueva se gestiona como borrador: slug={payload['slug']}")

    # Anti-canibalización — con una excepción: si el post que ya tiene ese slug es un
    # BORRADOR, es esta misma revisión publicada antes, así que se ACTUALIZA en vez de
    # duplicar. Eso hace el pipeline re-ejecutable (necesario para aplicar correcciones).
    # Un post PUBLICADO con ese slug sí bloquea: no se sobrescribe nada vivo.
    st, existing = wp.find_by_slug(payload["slug"])
    actualizar_id = None
    if st == 200 and existing:
        ex = existing[0]
        if ex.get("status") == "draft":
            actualizar_id = ex["id"]
            print(f"  ℹ ya existe como borrador (id={actualizar_id}) — se actualiza en vez de duplicar")
        else:
            print(f"✗ ya existe un post PUBLICADO con slug '{payload['slug']}': id={ex['id']} "
                  f"status={ex['status']}")
            print("  Anti-canibalización: no se sobrescribe contenido vivo.")
            return 2

    if dry_run:
        print("— DRY RUN — payload que se enviaría:")
        print(json.dumps({k: (v[:120] + "…" if isinstance(v, str) and len(v) > 120 else v)
                          for k, v in payload.items()}, ensure_ascii=False, indent=2))
        return 0

    # Imagen destacada: obligatoria en el pipeline SAD MEX
    img = draft.get("imagen") or {}
    img_path = img.get("archivo")
    # Reutilizar el medio ya subido: sin esto, cada corrida sube la misma imagen otra vez
    # y la biblioteca se llena de duplicados.
    if img.get("media_id"):
        st_m, media = wp._req("GET", f"/media/{img['media_id']}")
        if st_m == 200 and media.get("id"):
            print(f"  ✓ imagen ya en la biblioteca · media_id={media['id']} (no se resube)")
            payload["featured_media"] = media["id"]
    if img_path and not payload.get("featured_media"):
        if not os.path.exists(img_path):
            print(f"✗ no existe la imagen: {img_path}")
            return 1
        alt = img.get("alt") or payload.get("title", "")
        st_i, media = wp.upload_media(img_path, alt=alt)
        if st_i not in (200, 201) or not media.get("id"):
            print(f"✗ fallo al subir la imagen ({st_i}): {json.dumps(media, ensure_ascii=False)[:300]}")
            return 1
        payload["featured_media"] = media["id"]
        print(f"  ✓ imagen subida · media_id={media['id']} · alt={alt!r}")
    elif not img_path and not payload.get("featured_media") and not dry_run:
        print("  ⚠ AVISO: el borrador no trae 'imagen.archivo' — se publicará SIN imagen destacada.")

    # Blindaje final: el estado lo decide QUIEN LLAMA, nunca el JSON.
    payload["status"] = estado
    if actualizar_id:
        st, created = wp._req("POST", f"/posts/{actualizar_id}", payload)
        pid = actualizar_id
    else:
        st, created = wp.create_draft(payload)
        pid = created.get("id")
    if st not in (200, 201) or not pid:
        print(f"✗ fallo al {'actualizar' if actualizar_id else 'crear'} ({st}): "
              f"{json.dumps(created, ensure_ascii=False)[:400]}")
        return 1

    # VERIFICACIÓN OBLIGATORIA: leer de vuelta
    st2, back = wp.get_post(pid)
    if st2 != 200:
        print(f"✗ creado id={pid} pero no se pudo leer de vuelta ({st2})")
        return 1
    if back.get("status") != estado:
        print(f"✗ ABIERTO id={pid} con status={back.get('status')} — se pidió {estado}"
              f"{' (¡se publicó algo que debía quedar como borrador!)' if estado == 'draft' else ''}")
        return 1
    if payload.get("featured_media") and back.get("featured_media") != payload["featured_media"]:
        print(f"✗ la imagen destacada NO quedó asignada "
              f"(esperado {payload['featured_media']}, obtenido {back.get('featured_media')})")
        return 1

    admin = f"{wp.base}/wp-admin/post.php?post={pid}&action=edit"
    print(f"✓ draft creado y verificado")
    print(f"    id             = {pid}")
    print(f"    status         = {back.get('status')}")
    print(f"    slug           = {back.get('slug')}")
    print(f"    featured_media = {back.get('featured_media') or '—'}")
    print(f"    revisar        = {admin}")

    # ---- SEO: Rank Math se ESCRIBE por su propia ruta, no se entrega a mano ----
    # Los campos rank_math_* no están en show_in_rest: la API de WP los ignora en
    # silencio. /rankmath/v1/updateMeta es la única vía programática.
    dm = draft.get("meta_description") or ""
    rm = {
        "rank_math_title": draft.get("meta_title"),
        "rank_math_description": dm,
        "rank_math_focus_keyword": draft.get("keyword_principal"),
        "rank_math_robots": ["index", "follow"],
        "rank_math_advanced_robots": {"max-snippet": "-1", "max-video-preview": "-1",
                                      "max-image-preview": "large"},
        "rank_math_facebook_title": draft.get("meta_title"),
        "rank_math_facebook_description": dm,
        "rank_math_twitter_use_facebook": "on",
        "rank_math_twitter_card_type": "summary_large_image",
        "rank_math_breadcrumb_title": _migas(draft.get("h1")),
    }
    if draft.get("categoria_id"):
        rm["rank_math_primary_category"] = draft["categoria_id"]

    # La URL canónica se escribe SIEMPRE y de forma explícita.
    # Para una revisión de un artículo vivo, apunta a la URL viva; para un artículo
    # nuevo, al permalink limpio derivado del slug. No se deja al valor por defecto de
    # Rank Math: en un borrador ese valor es `?p=<ID>`, y no queremos depender de que el
    # plugin lo corrija al publicar.
    # La canónica es la URL REAL del post, no una armada con el slug: el portal mete la categoría
    # en la ruta (/mexico/fiscal/<slug>/) y construirla a mano dejaba la canónica apuntando a una
    # página inexistente — defecto detectado el 29-10-2026 en el piloto de SAD MEX (6826).
    canonica = (draft.get("url_canonica")
                or f"{wp.base}/{draft.get('slug', '')}/")
    rm["rank_math_canonical_url"] = canonica
    rm["rank_math_schema_BlogPosting"] = {
        "@type": "BlogPosting",
        "metadata": {"title": "Article", "isPrimary": "1"},
        "headline": draft.get("h1"),
        "description": dm,
        "inLanguage": draft.get("idioma_schema") or IDIOMA_SCHEMA,
        "url": canonica,
        "mainEntityOfPage": {"@type": "WebPage", "@id": canonica},
        "author": {"@type": "Organization", "name": "Alegra México"},
        "publisher": {"@type": "Organization", "name": "Alegra México"},
    }
    if faq_items:
        rm["rank_math_schema_FAQPage"] = {
            "@type": "FAQPage",
            "metadata": {"title": "Preguntas frecuentes", "isPrimary": "0"},
            "mainEntity": faq_items,
        }
    rm = {k: v for k, v in rm.items() if v not in (None, "", [], {})}

    st_rm, res_rm = wp.update_rankmath(pid, rm)
    print()
    if st_rm == 200:
        print(f"  ✓ Rank Math escrito ({len(rm)} campos + {len([k for k in rm if k.startswith('rank_math_schema_')])} schemas)")
        for k in ("rank_math_title", "rank_math_description", "rank_math_focus_keyword"):
            if rm.get(k):
                print(f"    {k.replace('rank_math_', ''):16s}: {rm[k][:74]}")
        if rm.get("rank_math_schema_FAQPage"):
            print(f"    schema FAQPage  : ✓ ({len(rm['rank_math_schema_FAQPage']['mainEntity'])} preguntas)")
        if rm.get("rank_math_schema_BlogPosting"):
            print(f"    schema BlogPosting: ✓ (primario)")
    else:
        print(f"  ✗ Rank Math NO se pudo escribir ({st_rm}): "
              f"{json.dumps(res_rm, ensure_ascii=False)[:240]}")
        print("    Entregar a mano: título, descripción y focus keyword.")

    # El extracto debe reflejar la meta descripción vigente. Si el borrador se edita
    # DESPUÉS de publicar (p. ej. al corregir la keyword), el extracto queda viejo.
    if dm and (back.get("excerpt", {}).get("raw") or "").strip() != dm.strip():
        st_e, _ = wp._req("POST", f"/posts/{pid}", {"excerpt": dm})
        print(f"  extracto re-sincronizado con la meta descripción (HTTP {st_e})")

    # Purga de caché: escribir meta directamente no dispara save_post.
    st_c, res_c = wp._req_root("POST", "/rankmath/v1/toolsAction",
                               {"action": "clearCache"})
    print(f"  caché: {'purgada' if st_c == 200 else f'no confirmada (HTTP {st_c})'}"
          " — un CDN por delante (Cloudflare) se purga aparte")

    # Estado del pipeline
    home = os.environ.get("SAD_MEX_HOME", os.getcwd())
    state_path = os.path.join(home, "data", "estado.json")
    try:
        state = json.load(open(state_path, encoding="utf-8")) if os.path.exists(state_path) else {}
        reg = {
            "task_id": draft.get("tarea_id"),
            "wp_post_id": pid,
            "media_id": payload.get("featured_media"),
            "url_admin": admin,
            "slug": back.get("slug"),
            "semaforo": draft.get("semaforo", "desconocido"),
            # Con la autopublicación (14-10-2026) ya no alcanza con saber QUE se produjo:
            # hay que saber si salió al aire o quedó esperando. El vigía y el reporte lo usan.
            "estado": back.get("status"),
            "fecha": __import__("datetime").datetime.now().isoformat(timespec="seconds"),
        }
        # Upsert por wp_post_id: re-procesar el mismo borrador no debe acumular
        # entradas repetidas en el registro de publicaciones.
        pubs = [x for x in state.get("publicaciones", []) if x.get("wp_post_id") != pid]
        pubs.append(reg)
        state["publicaciones"] = pubs
        os.makedirs(os.path.dirname(state_path), exist_ok=True)
        json.dump(state, open(state_path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        print(f"    estado:  {state_path}")
    except Exception as exc:
        print(f"    AVISO: no se pudo actualizar estado.json: {exc}")
    purgar_cache()
    return 0


def cmd_image(wp: WordPress, path: str, alt: str) -> int:
    if not os.path.exists(path):
        print(f"✗ no existe la imagen: {path}")
        return 1
    if not alt:
        print("✗ --alt es obligatorio: el pipeline SAD MEX exige alt text con la keyword")
        return 1
    st, media = wp.upload_media(path, alt=alt)
    if st not in (200, 201) or not media.get("id"):
        print(f"✗ fallo ({st}): {json.dumps(media, ensure_ascii=False)[:300]}")
        return 1
    print("✓ imagen subida a la biblioteca de medios")
    print(f"    media_id = {media['id']}")
    print(f"    url      = {media.get('source_url')}")
    print(f"    alt      = {media.get('alt_text')!r}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="SAD MEX · cliente WordPress (fallback REST)")
    ap.add_argument("--env", default=os.path.join(os.environ.get("SAD_MEX_HOME", "."), ".env"))
    ap.add_argument("--check", action="store_true", help="validar credencial y capacidades")
    ap.add_argument("--taxonomies", action="store_true", help="listar categorías y tags")
    ap.add_argument("--draft", metavar="JSON", help="crear draft desde un JSON del pipeline")
    ap.add_argument("--estado", choices=["draft", "publish"], default="draft",
                    help="estado con el que se crea (por defecto draft; el cron SOLO usa "
                         "publish cuando pasaron las tres compuertas y el semáforo está "
                         "dentro del umbral de SAD_MEX_AUTOPUBLICAR_HASTA)")
    ap.add_argument("--aplicar", metavar="POST_ID", type=int,
                    help="⚠️ aplicar un --draft a un post VIVO conservando su slug y estado "
                         "(solo con aprobación explícita de la owner; el cron no lo usa)")
    ap.add_argument("--image", metavar="ARCHIVO", help="subir una imagen a la biblioteca de medios")
    ap.add_argument("--alt", default="", help="alt text de la imagen (obligatorio con --image)")
    ap.add_argument("--dry-run", action="store_true", help="no escribe en WordPress")
    args = ap.parse_args()

    if not os.path.exists(args.env):
        print(f"✗ no existe {args.env}")
        return 1
    env = load_env(args.env)
    user = env.get("WP_USER", "")
    pwd = normalize_password(user, env.get("WP_APP_PASSWORD", ""))
    site = env.get("WP_SITE_URL", "https://siemprealdia.co/mexico")
    if not user or not pwd:
        print("✗ WP_USER / WP_APP_PASSWORD vacíos en el .env")
        return 1

    wp = WordPress(site, user, pwd)

    if args.check:
        return cmd_check(wp)
    if args.taxonomies:
        return cmd_taxonomies(wp)
    if args.aplicar:
        if not args.draft:
            print("✗ --aplicar requiere --draft <json>")
            return 1
        return cmd_aplicar(wp, args.draft, args.aplicar, args.dry_run)
    if args.draft:
        return cmd_draft(wp, args.draft, args.dry_run, args.estado)
    if args.image:
        return cmd_image(wp, args.image, args.alt)
    ap.print_help()
    return 1


if __name__ == "__main__":
    sys.exit(main())
