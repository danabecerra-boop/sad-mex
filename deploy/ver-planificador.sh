#!/bin/sh
# ¿Está el contenedor sano y con el planificador vivo?
#
# Existe porque el campo «Command» de las tareas programadas del panel tiene un tope de
# caracteres: en vez de pegar un comando largo, se llama a este archivo.
#
#     cd /opt/sad-mex && sh deploy/ver-planificador.sh
set -u
cd "${SAD_MEX_HOME:-/opt/sad-mex}" 2>/dev/null || { echo "FALLA: no existe ${SAD_MEX_HOME:-/opt/sad-mex}"; exit 1; }

echo "== código en el contenedor"
if grep -q "sad-mex-tick.log" deploy/entrypoint.sh 2>/dev/null; then
    echo "  ✓ entrypoint nuevo (trae el tick propio)   commit esperado: 9c64a52"
else
    echo "  ✗ entrypoint VIEJO: la imagen no se reconstruyó con el último commit"
fi

echo
echo "== planificador"
hermes cron status 2>/dev/null | head -6 | sed 's/^/  /'

echo
echo "== últimos errores"
for f in /var/log/sad-mex-gateway.log /var/log/sad-mex-serve.log /var/log/sad-mex-tick.log; do
    if [ -f "$f" ]; then
        printf '  --- %s\n' "$f"
        tail -5 "$f" 2>/dev/null | sed 's/^/      /'
    else
        printf '  --- %s (no existe)\n' "$f"
    fi
done

echo
echo "== variables en .env"
echo "  $(grep -c '=' .env 2>/dev/null || echo 0) (se esperan 11)"

echo
if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
    echo "===================== PLANIFICADOR VIVO ====================="
else
    echo "===================== SIN PLANIFICADOR ====================="
fi
