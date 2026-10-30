#!/bin/sh
# Marca de arranque: si este archivo no existe, el entrypoint no se ejecutó y entonces el problema
# no está en los jobs ni en el planificador. Se escribe antes de cualquier otra cosa.
mkdir -p /var/log 2>/dev/null || true
printf '%s arranque (SAD_MEX_HOME=%s)\n' "$(date -Is 2>/dev/null || date)" "${SAD_MEX_HOME:-/opt/sad-mex}" \
    >> /var/log/sad-mex-arranque.log 2>/dev/null || true
