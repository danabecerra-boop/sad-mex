#!/usr/bin/env bash
# Instala los jobs del pipeline SAD MEX.
# Se puede correr varias veces: si el job ya existe, `hermes cron create` lo rechaza y seguimos.
#
# Los horarios se interpretan en la zona del sistema. Ver deploy/crontab.md: la referencia es
# America/Costa_Rica.
set -u
# La ruta del proyecto se deriva de la ubicación de ESTE archivo, no se escribe a mano:
# clavarla en C:/Users/danaa/... rompe la migración al VPS, donde esa ruta no existe.
# OJO: si alguien corre este archivo con `sh` (dash), BASH_SOURCE no existe y la ruta se resolvía
# como `/`, con dos consecuencias mudas: los jobs quedaban con Workdir `/` —donde `bin/py` y
# `scripts/` no existen— y las copias de los scripts fallaban, así que los jobs --no-agent
# (ingesta, vigía, diario) nunca se creaban. Paso medido el 29-10-2026 en el contenedor.
_ORIGEN="${BASH_SOURCE[0]:-$0}"
SAD_MEX="$(cd "$(dirname "$_ORIGEN")/.." && pwd)"
if [ "$SAD_MEX" = "/" ] || [ ! -d "$SAD_MEX/scripts" ]; then
  echo "  ✗ no pude resolver la ruta del proyecto (¿se corrió con sh en vez de bash?)" >&2
  exit 1
fi

crear() {
  local nombre="$1" horario="$2" prompt="$3"; shift 3
  if hermes cron list 2>/dev/null | grep -q "$nombre"; then
    echo "  = $nombre ya existe, no se toca"
    return 0
  fi
  # Todo job cierra mandando su reporte al canal. El job se crea con --deliver local (Hermes no
  # entrega a Google Chat por su propio canal: este proyecto usa el webhook del canal), asi que
  # sin este paso el reporte se guarda en disco y NADIE lo lee — que es lo que pasaba: el
  # pipeline llevaba 4 dias sin producir y no hubo un solo aviso.
  prompt="$prompt

(CIERRE OBLIGATORIO) Tu respuesta final se guarda en disco y nadie la lee. Antes de terminar,
manda tu reporte al canal con:
    bin/py scripts/avisar.py --prefijo 'SAD MEX · $nombre' \"<tu reporte>\"
Maximo 15 lineas. Si algo fallo, dilo ahi: un job que falla en silencio es peor que no tenerlo."
  if hermes cron create "$horario" "$prompt" --name "$nombre" --skill sad-mex-blog \
       --workdir "$SAD_MEX" --deliver local "$@" >/dev/null 2>&1; then
    echo "  + $nombre creado  [$horario]"
  else
    echo "  ✗ $nombre FALLÓ — revísalo a mano"
  fi
}

# El vigia es distinto: no usa modelo (no_agent), corre un script y solo habla si hay problema.
# Sin el, una falla que impide que el pipeline corra no dispara ningun aviso — porque el aviso de
# borrador lo manda el pipeline mismo, y si el pipeline no corre, no hay quien avise.
crear_vigia() {
  local nombre="sad-mex-vigia"
  if hermes cron list 2>/dev/null | grep -q "$nombre"; then
    echo "  = $nombre ya existe, no se toca"
    return 0
  fi
  # El lanzador tiene que vivir en la carpeta de scripts de Hermes: el planificador solo acepta
  # nombres de archivo, no rutas. Se copia desde deploy/ para no tenerlo duplicado a mano.
  local dir_h="${HERMES_HOME:-$HOME/.hermes}/scripts"
  mkdir -p "$dir_h"
  cp "$SAD_MEX/deploy/sad-mex-vigia.py" "$dir_h/sad-mex-vigia.py"
  if hermes cron create "5 8,16 * * 1-5" \
       "Vigia del pipeline SAD MEX: avisa solo cuando algo esta mal." \
       --name "$nombre" --script sad-mex-vigia.py --no-agent --deliver local >/dev/null 2>&1; then
    echo "  + $nombre creado  [5 8,16 * * 1-5]  (sin modelo)"
  else
    echo "  ✗ $nombre FALLÓ — revísalo a mano"
  fi
}

echo "Instalando jobs de SAD MEX…"

# La ingesta NO usa modelo: lee lo que el agente de monitoreo normativo deja en data/inbox/.
# Este pipeline no vigila normas — otro agente lo hace para todas las versiones de SAD y le pasa
# a este lo que hay que producir en DOM.
crear_ingesta() {
  local nombre="sad-mex-ingesta"
  if hermes cron list 2>/dev/null | grep -q "$nombre"; then
    echo "  = $nombre ya existe, no se toca"
    return 0
  fi
  local dir_h="${HERMES_HOME:-$HOME/.hermes}/scripts"
  mkdir -p "$dir_h"
  cp "$SAD_MEX/deploy/sad-mex-ingesta.py" "$dir_h/sad-mex-ingesta.py"
  if hermes cron create "15 4 * * 1-5"        "Ingesta de tareas del agente de monitoreo normativo: lee data/inbox/*.json y las deja en la cola entrante."        --name "$nombre" --script sad-mex-ingesta.py --no-agent --deliver local >/dev/null 2>&1; then
    echo "  + $nombre creado  [15 4 * * 1-5]  (sin modelo)"
  else
    echo "  ✗ $nombre FALLÓ — revísalo a mano"
  fi
}

crear_ingesta

crear "sad-mex-plan" "40 4 * * 1-5" \
"$(cat deploy/prompt-plan.txt)"

# Producción: primera ola a las 04:50 para que a las 07:30 haya algo publicable; segunda
# ola a las 13:00 solo si el agente decide que hay una segunda pieza que vale la pena.
crear "sad-mex-producir" "50 4,13 * * 1-5" \
"$(cat deploy/prompt-producir.txt)" \
--continuity

crear "sad-mex-fuentes" "0 15 * * 5" \
'CIERRE DE FUENTES del pipeline SAD MEX. (1) Recorre data/investigacion/_pendientes_*.md y data/drafts/*_hechos.json: son afirmaciones sin respaldo en los archivos del proyecto. (2) Por cada una, busca la fuente PRIMARIA (texto legal en consultoria.gov.do, o la institucion que administra el tema), pega la frase textual y escribe el bloque completo en el archivo data/investigacion/TEMA.md correspondiente. (3) Si una afirmacion no se puede respaldar con fuente primaria, marcala como NO PUBLICABLE y anotala en data/investigacion/_no_publicable.md: esas frases hay que sacarlas de los articulos que las usen. (4) Consolida lo estable en data/regulatory-facts.md (cifras fiscales y laborales que aplican a todo el blog), seccionado por tema, siempre con su URL. (5) No toques articulos publicados. Devuelve maximo 15 lineas: cuantas afirmaciones se respaldaron, cuantas quedaron como no publicables, y que articulos vivos quedan afectados.' \
--continuity

crear "sad-mex-reporte" "30 8 * * 1" \
'REPORTE SEMANAL de SAD MEX. Lee data/estado.json, data/plan_editorial.json y data/drafts/. Cuenta: articulos publicados como borrador esta semana, borradores esperando revision de Dana, y bloqueos (QA rojo, cifras sin fuente, verificacion semantica fallida). Suma la variacion de trafico organico del blog (GA4 property 416558949 (siemprealdia.co)) y el plan de la semana que empieza. Se honesto con los bloqueos: si algo lleva mas de una semana parado, dilo explicitamente. Devuelve maximo 15 lineas en formato de mensaje listo para el canal sad-mex.'

# Auditor de credibilidad: con modelo, porque verificar una norma exige leer el acto.
# El script hace lo determinista (cifras, enlaces, vigencia, extracción de afirmaciones normativas);
# el agente va al acto y clasifica cada una. Habla solo si hay algo FALSO o desactualizado.
crear_auditor() {
  local nombre="sad-mex-auditor"
  if hermes cron list 2>/dev/null | grep -q "$nombre"; then
    echo "  = $nombre ya existe, no se toca"
    return 0
  fi
  local prompt
  prompt="$(cat "$SAD_MEX/deploy/prompt-auditor.txt")"
  if hermes cron create "0 10 * * 5" "$prompt" --name "$nombre" --skill sad-mex-auditor \
       --workdir "$SAD_MEX" --deliver local >/dev/null 2>&1; then
    echo "  + $nombre creado  [0 10 * * 5]"
  else
    echo "  ✗ $nombre FALLÓ — revísalo a mano"
  fi
}

# Garantía diaria: a las 08:00 tiene que haber una pieza publicada y el aviso dado.
# Sin modelo: mira lo publicado, rescata un borrador con las tres compuertas en verde y, si no
# hay nada rescatable, lo dice con el motivo. Es la red que evita un día en blanco.
crear_diario() {
  local nombre="sad-mex-diario"
  if hermes cron list 2>/dev/null | grep -q "$nombre"; then
    echo "  = $nombre ya existe, no se toca"
    return 0
  fi
  local dir_h="${HERMES_HOME:-$HOME/.hermes}/scripts"
  mkdir -p "$dir_h"
  cp "$SAD_MEX/deploy/sad-mex-diario.py" "$dir_h/sad-mex-diario.py"
  # Dos pasadas: a las 07:30 rescata si hace falta; a las 07:55 cierra el margen y avisa.
  if hermes cron create "30,55 7 * * 1-5" \
       "Garantia diaria SAD MEX: una pieza publicada antes de las 08:00 y el aviso en el canal." \
       --name "$nombre" --script sad-mex-diario.py --no-agent --deliver local >/dev/null 2>&1; then
    echo "  + $nombre creado  [30,55 7 * * 1-5]  (sin modelo)"
  else
    echo "  ✗ $nombre FALLÓ — revísalo a mano"
  fi
}

crear_diario
crear_auditor
crear_vigia

echo
echo "Jobs registrados:"
hermes cron list 2>&1 | head -30
