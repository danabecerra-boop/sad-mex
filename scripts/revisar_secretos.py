#!/usr/bin/env python3
"""Revisa que ninguna credencial este a punto de entrar al repositorio.

Por que existe: el 14-10-2026, al preparar el primer commit, un error en `.gitignore` casi sube el
token de Google. La causa fue sutil y vale la pena tenerla presente:

    data/.gsc_token.json          # token cacheado de Google

En `.gitignore`, **un comentario al final del renglon no es un comentario**: se lee como parte del
nombre del archivo, asi que el patron nunca coincidia y el archivo quedaba incluido. Revisar los
nombres obvios no alcanza — hay que mirar el CONTENIDO, porque una credencial puede estar pegada
dentro de un archivo con otro nombre.

Se usa de dos formas:
    bin/py scripts/revisar_secretos.py            # revisar lo que se va a commitear
    (como hook de pre-commit, para que no dependa de acordarse)

Devuelve 1 si encuentra algo, para que el commit se corte.
"""
import os
import re
import subprocess
import sys

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Archivos que NO pueden estar versionados, por nombre.
PROHIBIDOS = [
    ".env",
    "ga4-credentials.json",
    "data/.gsc_token.json",
]

# Credenciales buscadas DENTRO del contenido. El nombre del archivo no dice nada: una clave puede
# estar pegada en un .md, en un .txt de una prueba o en un JSON de estado.
PATRONES = [
    ("clave privada PEM",      r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    ("clave privada de Google", r"\"private_key\"\s*:\s*\"-----BEGIN"),
    ("cuenta de servicio",     r"\"client_email\"\s*:\s*\"[^\"]+\.iam\.gserviceaccount\.com\""),
    ("Application Password",   r"^[ \t]*WP_APP_PASSWORD[ \t]*=[ \t]*\S+"),
    ("llave del gateway",      r"^[ \t]*LITELLM_API_KEY[ \t]*=[ \t]*\S+"),
    ("webhook de Google Chat", r"chat\.googleapis\.com/v1/spaces/[A-Za-z0-9]+/messages\?key=[A-Za-z0-9]"),
    ("token de refresco",      r"\"refresh_token\"\s*:\s*\"[A-Za-z0-9_\-]{20,}"),
    ("claves de terceros",     r"BOOMR_API_key|window\.__[A-Z_]{3,}KEY"),
    ("Authorization Basic",    r"Authorization[\"']?\s*[:=]\s*[\"']Basic [A-Za-z0-9+/=]{30,}"),
]


def archivos_a_commitear():
    r = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
                       capture_output=True, text=True, cwd=HOME)
    if r.returncode == 0 and r.stdout.strip():
        return [l for l in r.stdout.splitlines() if l.strip()]
    r = subprocess.run(["git", "ls-files"], capture_output=True, text=True, cwd=HOME)
    return [l for l in r.stdout.splitlines() if l.strip()]


def main():
    archivos = archivos_a_commitear()
    problemas = []

    for f in archivos:
        base = os.path.basename(f)
        if base in [os.path.basename(p) for p in PROHIBIDOS] and f in PROHIBIDOS:
            problemas.append((f, "archivo de credenciales versionado"))
            continue
        # Este mismo archivo contiene los patrones como texto: se delataria a si mismo.
        if os.path.normpath(f) == os.path.normpath("scripts/revisar_secretos.py"):
            continue
        if not os.path.isfile(os.path.join(HOME, f)):
            continue
        try:
            t = open(os.path.join(HOME, f), encoding="utf-8", errors="ignore").read()
        except OSError:
            continue
        for nombre, pat in PATRONES:
            if re.search(pat, t, re.M):
                problemas.append((f, nombre))

    if problemas:
        print("\n  ✗✗ COMMIT DETENIDO: hay credenciales en lo que se iba a subir.\n")
        for f, n in problemas:
            print(f"     · {f}  →  {n}")
        print("\n  Sacá el archivo del commit (`git restore --staged <archivo>`) y agregalo a")
        print("  .gitignore. Si la credencial YA se subió alguna vez, hay que revocarla: borrarla")
        print("  de un commit no la borra del historial.\n")
        return 1

    print(f"  ✓ {len(archivos)} archivos revisados: ninguna credencial")
    return 0


if __name__ == "__main__":
    sys.exit(main())
