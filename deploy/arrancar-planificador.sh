#!/bin/sh
# Arranca el planificador a mano, desde una tarea programada del panel.
#
# Para qué: si el entrypoint no lo dejó vivo (el contenedor no lo ejecutó, o el proceso murió),
# los jobs no se disparan y `hermes cron run` falla con «No scheduler is serving». Este script
# levanta el planificador por tres vías, en orden, y dice cuál funcionó.
#
#     cd /opt/sad-mex && sh deploy/arrancar-planificador.sh
set -u
cd "${SAD_MEX_HOME:-/opt/sad-mex}" 2>/dev/null || { echo "FALLA: no existe ${SAD_MEX_HOME:-/opt/sad-mex}"; exit 1; }

# El gateway hereda el entorno del proceso que lo lanza: si la llave del proveedor no está
# exportada, el modelo de los jobs responde 401 «Virtual Key expected... no-key-configured».
# No se hace `. ./.env`: la contraseña de aplicación de WordPress lleva espacios y el shell
# intenta ejecutar la segunda palabra («pSHH: not found»). Se lee clave=valor línea por línea.
if [ -f .env ]; then
    while IFS= read -r linea; do
        case "$linea" in ''|'#'*) continue;; esac
        clave=${linea%%=*}; valor=${linea#*=}
        case "$clave" in *[!A-Za-z0-9_]*) continue;; esac
        export "$clave=$valor"
    done < .env
fi

# Solo el latido CON número vale: el mensaje de error también dice «ticker heartbeat».
vivo() { hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; }

if vivo; then
    echo "ya estaba vivo: $(hermes cron status 2>/dev/null | grep -iE 'ticker heartbeat: *[0-9]' | head -1)"
    exit 0
fi

echo "sin planificador; probando vías…"

# --- vía 1: gateway en primer plano, en segundo plano -----------------------------------
echo "1) gateway"
nohup hermes --profile default gateway run >/var/log/sad-mex-gateway.log 2>&1 &
i=0; while [ "$i" -lt 25 ]; do vivo && break; i=$((i+1)); sleep 2; done
if vivo; then
    echo "   ✓ gateway: $(hermes cron status 2>/dev/null | grep -iE 'ticker heartbeat: *[0-9]' | head -1)"
    exit 0
fi
echo "   ✗ no dio latido"; tail -4 /var/log/sad-mex-gateway.log 2>/dev/null | sed 's/^/     /'

# --- vía 2: el backend en proceso --------------------------------------------------------
echo "2) backend en proceso"
nohup hermes serve --port 0 >/var/log/sad-mex-serve.log 2>&1 &
i=0; while [ "$i" -lt 25 ]; do vivo && break; i=$((i+1)); sleep 2; done
if vivo; then
    echo "   ✓ backend: $(hermes cron status 2>/dev/null | grep -iE 'ticker heartbeat: *[0-9]' | head -1)"
    exit 0
fi
echo "   ✗ no dio latido"; tail -4 /var/log/sad-mex-serve.log 2>/dev/null | sed 's/^/     /'

# --- vía 3: tick propio -------------------------------------------------------------------
# No depende de ningún servicio: ejecuta lo vencido cada 60 s.
echo "3) tick propio cada 60 s"
if pgrep -f "sad-mex-tick-loop" >/dev/null 2>&1; then
    echo "   ya estaba corriendo"
else
    ( while true; do hermes cron tick >>/var/log/sad-mex-tick.log 2>&1; sleep 60; done ) &
    # El patrón del bucle no es visible en `pgrep -f` (es un subshell), así que se deja rastro:
    echo "sad-mex-tick-loop iniciado $(date -Is)" >>/var/log/sad-mex-tick.log
fi
sleep 4
if hermes cron status 2>/dev/null | grep -qiE "ticker heartbeat: *[0-9]"; then
    echo "   ✓ tick propio con latido"
else
    echo "   ! el tick corre aunque el estado no reporte latido: los jobs se ejecutan igual."
    echo "     Comprobación real: hermes cron run sad-mex-plan; esperar 70 s; hermes cron runs"
fi
echo
echo "estado final:"
hermes cron status 2>/dev/null | head -5 | sed 's/^/  /'
