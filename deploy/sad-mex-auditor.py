#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Job semanal sin modelo: audita los últimos artículos publicados y habla SOLO si hay algo que arreglar.

Un canal que reporta todo el tiempo deja de leerse: si todo está en verde, este job termina en
silencio. Cuando hay críticos, manda el detalle al espacio del equipo.

Uso (el instalador lo copia a la carpeta de scripts de Hermes):
    python sad-mex-auditor.py [N]
"""
import json, os, subprocess, sys
from datetime import datetime

HOME = os.environ.get("SAD_MEX_HOME") or os.path.expanduser("~/sad-mex")
N = int(sys.argv[1]) if len(sys.argv) > 1 else 5
LOG = os.path.join(HOME, "logs", "auditoria.log")


def main():
    os.makedirs(os.path.join(HOME, "logs"), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(HOME, "scripts", "auditar.py"),
                        "--ultimos", str(N), "--json"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    salida = r.stdout or ""
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] rc={r.returncode}\n{salida[-4000:]}\n")

    try:
        datos = json.loads(salida[salida.find("["): salida.rfind("]") + 1])
    except Exception:
        datos = []

    rojos = [d for d in datos if d.get("veredicto") == "ROJO"]
    amarillos = [d for d in datos if d.get("veredicto") == "AMARILLO"]

    if not rojos:
        print(f"auditoría: {len(datos)} piezas, sin críticos "
              f"({len(amarillos)} con avisos de manual). Sin aviso al canal.")
        return 0

    L = [f"🔴 *Auditoría SAD MEX · {len(rojos)} pieza(s) con hallazgos críticos*", ""]
    for d in rojos[:5]:
        L.append(f"*{d.get('slug')}*")
        for c in (d.get("criticos") or [])[:4]:
            L.append(f"· {c[:180]}")
        L.append(f"{d.get('url')}")
        L.append("")
    L.append("_El detalle completo está en `data/auditoria/`. Nada se editó automáticamente._")

    try:
        sys.path.insert(0, os.path.join(HOME, "scripts"))
        import notificar
        notificar.enviar("\n".join(L), notificar.cargar_env(), dry=False)
    except Exception as e:
        print(f"no se pudo avisar: {e}")
    print("\n".join(L))
    return 0


if __name__ == "__main__":
    sys.exit(main())
