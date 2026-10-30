#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Pre-vuelo de SAD México: ¿está todo lo que hace falta para correr y para migrar?

Comprueba lo que rompe en silencio: scripts inválidos, rutas de Windows clavadas, kit de despliegue
incompleto, jobs que faltan y secretos sin cargar.

    python scripts/pre_vuelo.py
"""
import ast, glob, os, re, sys

HOME = os.environ.get("SAD_MEX_HOME") or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STDLIB = {
    "__future__", "argparse", "ast", "base64", "collections", "copy", "csv", "datetime", "decimal",
    "email", "glob", "hashlib", "html", "http", "importlib", "io", "itertools", "json", "math",
    "os", "pathlib", "random", "re", "runpy", "shlex", "shutil", "socket", "sqlite3", "ssl",
    "string", "struct", "subprocess", "sys", "tempfile", "textwrap", "time", "unicodedata",
    "platform", "urllib", "warnings", "xml", "zipfile", "zlib", "unicodedata",
}
fallos, avisos = [], []


def sec(t):
    print(f"\n== {t}")


sec("Scripts")
scripts = sorted(glob.glob(os.path.join(HOME, "scripts", "*.py")))
externos = set()
for s in scripts:
    try:
        arbol = ast.parse(open(s, encoding="utf-8").read())
    except (OSError, SyntaxError) as e:
        fallos.append(f"{os.path.basename(s)}: sintaxis inválida — {e}")
        continue
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name.split(".")[0] not in STDLIB:
                    externos.add(a.name.split(".")[0])
        elif isinstance(n, ast.ImportFrom) and n.module and n.level == 0:
            if n.module.split(".")[0] not in STDLIB:
                externos.add(n.module.split(".")[0])
propios = {os.path.splitext(os.path.basename(s))[0] for s in scripts}
externos -= propios
print(f"  {len(scripts)} scripts")
if externos:
    fallos.append(f"dependencias fuera de stdlib: {sorted(externos)}")
else:
    print("  ✓ solo biblioteca estándar")

sec("Portabilidad")
patron = re.compile(r"C:[\\/]Users|/c/Users")
yo = os.path.abspath(__file__)
sucios = []
for f in scripts + glob.glob(os.path.join(HOME, "deploy", "*.sh")) + glob.glob(os.path.join(HOME, "deploy", "*.py")):
    if os.path.abspath(f) == yo:
        continue
    for i, l in enumerate(open(f, encoding="utf-8", errors="ignore").read().splitlines(), 1):
        if patron.search(l) and not l.strip().startswith("#"):
            sucios.append(f"{os.path.basename(f)}:{i}")
if sucios:
    fallos.append(f"rutas de Windows: {sucios}")
else:
    print("  ✓ ningún archivo ejecutable con rutas clavadas")

sec("Kit")
for k in ["instalar_jobs.sh", "entrypoint.sh", "prompt-plan.txt", "prompt-producir.txt",
          "prompt-auditor.txt", "sad-mex-diario.py", "sad-mex-vigia.py", "sad-mex-ingesta.py"]:
    r = os.path.join(HOME, "deploy", k)
    if os.path.exists(r):
        print(f"  ✓ deploy/{k}  ({os.path.getsize(r):,} bytes)")
    else:
        fallos.append(f"falta deploy/{k}")
if os.path.exists(os.path.join(HOME, "bin", "py")):
    print("  ✓ bin/py")
else:
    fallos.append("falta bin/py")

sec("Datos de referencia")
for k in ["regulatory-facts.md", "interlinks.json", "taxonomias.json", "productos_mex.json",
          "fuentes.yaml", "perfil.json"]:
    r = os.path.join(HOME, "data", k)
    if os.path.exists(r):
        print(f"  ✓ data/{k}  ({os.path.getsize(r):,} bytes)")
    else:
        fallos.append(f"falta data/{k}")

sec("Jobs")
rj = os.path.join(HOME, "deploy", "instalar_jobs.sh")
if os.path.exists(rj):
    t = open(rj, encoding="utf-8").read()
    creados = re.findall(r'^crear "([^"]+)" "([^"]+)"', t, re.M)
    for nombre, horario in creados:
        print(f"  ✓ {nombre:22s} {horario}")
    faltan = [j for j in ("crear_vigia", "crear_ingesta", "crear_diario", "crear_auditor") if j not in t]
    if faltan:
        fallos.append(f"faltan funciones de job: {faltan}")
    print(f"  {len(creados)} jobs con modelo + vigía + ingesta + diario + auditor")

sec("Secretos")
env = os.path.join(HOME, ".env")
if os.path.exists(env):
    claves = [l.split("=", 1)[0] for l in open(env, encoding="utf-8") if re.match(r"^[A-Z]", l)]
    print(f"  ✓ .env con {len(claves)} variables")
    for k in ("WP_USER", "WP_APP_PASSWORD", "GCHAT_WEBHOOK_SADMEX", "LITELLM_API_KEY"):
        print(f"      · {k}")
else:
    fallos.append("falta .env (copiar .env.example y llenar)")
if os.path.exists(os.path.join(os.path.expanduser("~"), "ga4-credentials.json")):
    print("  ✓ ~/ga4-credentials.json")
else:
    avisos.append("sin ga4-credentials.json: el planificador se queda sin datos de GSC")

print("\n" + "=" * 70)
if fallos:
    print(f"  ✗ NO ESTÁ LISTO — {len(fallos)} bloqueante(s):")
    for f in fallos:
        print(f"     · {f}")
else:
    print("  ✓ LISTO PARA CORRER")
if avisos:
    print("\n  avisos:")
    for a in avisos:
        print(f"     · {a}")
print("=" * 70)
sys.exit(1 if fallos else 0)
