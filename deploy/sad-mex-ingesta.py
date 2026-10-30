#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Job sin modelo: ingesta de las tareas que deja el agente de monitoreo normativo.

Se ejecuta antes del planificador. No habla por el canal salvo que haya un error: las tareas
nuevas las anuncia el agente de monitoreo, que es quien las detectó. Un canal que avisa en cada
corrida deja de leerse.

Uso (lo pone el instalador en la carpeta de scripts de Hermes):
    python sad-mex-ingesta.py
"""
import json, os, subprocess, sys
from datetime import datetime

HOME = os.environ.get("SAD_MEX_HOME") or os.path.expanduser("~/sad-mex")
LOG = os.path.join(HOME, "logs", "ingesta.log")


def main():
    os.makedirs(os.path.join(HOME, "logs"), exist_ok=True)
    r = subprocess.run([sys.executable, os.path.join(HOME, "scripts", "ingesta.py")],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    salida = (r.stdout or "") + (r.stderr or "")
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] rc={r.returncode}\n{salida}\n")

    if r.returncode != 0:
        # Solo acá se habla: una ingesta rota deja al productor sin tareas y nadie se entera.
        msg = ("🔴 *SAD MEX · falló la ingesta de tareas del monitoreo*\n\n"
               "El planificador va a correr sin novedades entrantes. Detalle:\n"
               + salida.strip()[:1200])
        try:
            sys.path.insert(0, os.path.join(HOME, "scripts"))
            import notificar
            notificar.enviar(msg, notificar.cargar_env(), dry=False)
        except Exception as e:
            print(f"no se pudo avisar: {e}")
        print(salida)
        return 1

    print(salida.strip() or "(sin novedades en el inbox)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
