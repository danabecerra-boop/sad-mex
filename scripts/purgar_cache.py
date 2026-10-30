#!/usr/bin/env python3
"""Purga el cache de Cloudways despues de publicar o actualizar.

Por que existe: medido el 15-10-2026, **guardar un post no purga el cache**. Se comprobo calentando
el cache (Age subiendo 35 → 56) y guardando el post: la edad siguio subiendo hasta 69. O sea que el
articulo actualizado tarda en verse. Dana lo noto justamente asi: entro al blog despues de una
actualizacion y vio la version vieja — la fecha de hoy estaba aplicada en la base de datos y el
cache seguia sirviendo lo de antes.

El sitio esta en Cloudways y lo que cachea es su Varnish (`cache-provider: CLOUDWAYS-CACHE-DE`,
`x-cache: HIT`). Cloudflare NO cachea el HTML (`CF-Cache-Status: DYNAMIC`), asi que purgar Cloudflare
no habria servido de nada.

**Sin credenciales este script no hace nada y no se queja.** Es a proposito: el pipeline tiene que
funcionar sin la API de Cloudways, solo que con la demora del cache. Las credenciales salen del
`.env` (nunca del codigo ni del chat):

    CLOUDWAYS_EMAIL=tu-correo
    CLOUDWAYS_API_KEY=la-llave-de-la-api

Opcionales, para no tener que descubrirlos en cada corrida:

    CLOUDWAYS_SERVER_ID=123456
    CLOUDWAYS_APP_ID=789012
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.cloudways.com/api/v1"


def env_de(ruta_env):
    env = {}
    try:
        for linea in open(ruta_env, encoding="utf-8"):
            linea = linea.strip()
            if "=" in linea and not linea.startswith("#"):
                k, v = linea.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        pass
    return env


def pedir(url, datos=None, cabeceras=None):
    cuerpo = urllib.parse.urlencode(datos).encode() if datos else None
    req = urllib.request.Request(url, data=cuerpo, headers=cabeceras or {})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def token(env):
    """El token dura ~1 hora; se pide uno nuevo en cada corrida, que es lo simple y suficiente."""
    r = pedir(f"{API}/oauth/access_token",
              {"email": env["CLOUDWAYS_EMAIL"], "api_key": env["CLOUDWAYS_API_KEY"]})
    return r["access_token"]


def ubicar(env, cab):
    """Devuelve (server_id, app_id). Si no vienen en el .env, busca la app del blog por dominio."""
    if env.get("CLOUDWAYS_SERVER_ID") and env.get("CLOUDWAYS_APP_ID"):
        return int(env["CLOUDWAYS_SERVER_ID"]), int(env["CLOUDWAYS_APP_ID"])

    host = urllib.parse.urlparse(env.get("WP_SITE_URL", "")).netloc.lower()
    servidores = pedir(f"{API}/server", cabeceras=cab).get("servers", [])
    for s in servidores:
        for a in s.get("apps", []):
            dominios = " ".join(str(a.get(k, "")) for k in ("app_fqdn", "application", "app_label")).lower()
            if host and host in dominios:
                return int(s["id"]), int(a["id"])
    return None, None


def main():
    home = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = env_de(os.path.join(home, ".env"))

    if not (env.get("CLOUDWAYS_EMAIL") and env.get("CLOUDWAYS_API_KEY")):
        # Sin credenciales no hay purga posible, y no es un error: es el estado normal mientras no
        # se configure. Se sale en silencio para no ensuciar la salida del pipeline.
        return 0

    try:
        cab = {"Authorization": f"Bearer {token(env)}"}
        server_id, app_id = ubicar(env, cab)
        if not server_id or not app_id:
            print(f"  ⚠ purga de caché: no pude ubicar la app de {env.get('WP_SITE_URL')}")
            return 0
        r = pedir(f"{API}/app/cache/purge", {"server_id": server_id, "app_id": app_id}, cab)
        print(f"  ✓ caché de Cloudways purgado (server {server_id}, app {app_id})"
              f"{' · ' + str(r) if r else ''}")
    except (urllib.error.URLError, KeyError, ValueError, OSError) as e:
        # Un fallo de purga no puede tumbar una publicación que ya salió bien.
        print(f"  ⚠ no se pudo purgar el caché: {str(e)[:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
