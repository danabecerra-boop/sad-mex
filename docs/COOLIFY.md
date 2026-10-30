# Desplegar SAD México en Coolify

Objetivo: el pipeline corre sin depender de la PC. Repo `danabecerra-boop/sad-mex` (privado, rama
`main`), Build Pack **Dockerfile**, **sin puertos y sin dominio** (no atiende peticiones: corre cron),
con volúmenes para el estado de trabajo y la configuración de Hermes.

> El `Dockerfile` se apoya en la imagen oficial `nousresearch/hermes-agent` y el entrypoint
> reconstruye el `.env` desde las variables del panel. El primer deploy es la validación real.

## 1. Llave de despliegue

```bash
ssh-keygen -t ed25519 -N '' -C 'coolify-sad-mex' -f coolify_sad_mex
gh api repos/danabecerra-boop/sad-mex/keys -X POST \
  -f title="coolify-sad-mex-$(date +%Y%m%d)" \
  -f key="$(cat coolify_sad_mex.pub)" -F read_only=true
GIT_SSH_COMMAND="ssh -i coolify_sad_mex -o IdentitiesOnly=yes -o StrictHostKeyChecking=no \
  -o UserKnownHostsFile=/dev/null" \
  git ls-remote git@github.com:danabecerra-boop/sad-mex.git refs/heads/main
```

Si no devuelve el SHA, el problema es la llave; no sigas al panel.

## 2. Crear el recurso

```
+ New → Private Git Repository (with Deploy Key)
  Server          agentes-autoservicio
  Private Key     ← el selector (solo aparece al CREAR, no al editar)
  Repository URL  git@github.com:danabecerra-boop/sad-mex.git
  Branch          main
  Build Pack      Dockerfile
```

## 3. Volúmenes

| Volumen | Monta en | Por qué |
|---|---|---|
| `sad-mex-data` | `/opt/sad-mex/data` | plan, borradores, estado, publicaciones |
| `sad-mex-hermes` | `/opt/data` | config de Hermes, cron registrado, skills |

Sin el segundo, cada redeploy olvida los jobs.

## 4. Variables

En *Environment Variables*, en vista de texto: `WP_SITE_URL`, `WP_USER`, `WP_APP_PASSWORD`,
`GCHAT_WEBHOOK_SADMEX`, `LITELLM_BASE_URL`, `LITELLM_API_KEY`, `SAD_MEX_AUTOPUBLICAR_HASTA=VERDE`,
`GA4_CREDENTIALS_PATH`, `GSC_SITE`, `GSC_PREFIX=/mexico/`, `TZ=America/Mexico_City`.

El JSON del service account de Google va como *Secret File* en
`/opt/secrets/ga4-credentials.json`.

## 5. Log esperado

```
[sad-mex] variables escritas en .env: N
[sad-mex] estado de trabajo en /opt/sad-mex/data
[sad-mex] jobs verificados: 8 nuevo(s), 0 ya existían
[sad-mex] arrancando el árbol de supervisión
```

Un `AVISO: WP_APP_PASSWORD sin valor` significa que falta cargar esa variable.

## 6. Verificación

1. Runtime Logs con esas cuatro líneas.
2. Una tarea programada de diagnóstico: `cd /opt/sad-mex && sh bin/py deploy/sad-mex-diario.py --revisar`
   (frecuencia `0 0 29 2 *`, sin redirección).
3. Al día siguiente, en el canal: la pieza de las 08:00 con su enlace.
4. En WordPress: el post con fecha de hoy y `status=publish`.

## 7. Cache

Guardar un post **no purga el Varnish** del sitio (`X-Cache: HIT`). Para ver el cambio al instante
hacen falta `CLOUDWAYS_EMAIL` y `CLOUDWAYS_API_KEY` en el `.env`; sin ellas la página se actualiza
cuando expira el cache.
