#!/usr/bin/env python3
"""Lanzador del vigia de SAD MEX.

Existe por una restriccion de Hermes: los scripts del planificador tienen que vivir en
~/AppData/Local/hermes/scripts/ (o ~/.hermes/scripts/ en Linux) y se referencian por nombre de
archivo, sin ruta. Todo el trabajo lo hace scripts/vigia.py del proyecto; esto solo lo encuentra
y lo ejecuta, para no tener el vigia duplicado en dos lugares y que se desincronicen.

Si el proyecto no esta donde se espera, NO falla: un vigia que no encuentra su proyecto no tiene
nada que vigilar, y un error aca generaria un aviso falso cada dia habil.
"""
import os
import runpy
import sys

# No se clava ninguna ruta absoluta: `expanduser("~/sad-mex")` resuelve igual en Windows
# (C:/Users/<usuario>/sad-mex) y en Linux (/home/<usuario>/sad-mex). Una ruta de Windows escrita a
# mano seria basura en el VPS y, peor, pareceria una configuracion valida.
CANDIDATOS = [
    os.environ.get("SAD_MEX_HOME"),
    os.path.expanduser("~/sad-mex"),
    "/opt/sad-mex",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sad-mex"),
]

for casa in CANDIDATOS:
    if not casa:
        continue
    ruta = os.path.join(casa, "scripts", "vigia.py")
    if os.path.exists(ruta):
        sys.argv = [ruta] + sys.argv[1:]
        runpy.run_path(ruta, run_name="__main__")
        break
