# Estado de SAD México

Última actualización: **29 de octubre de 2026**.

## Qué funciona hoy (verificado, no declarado)

| Pieza | Cómo se comprobó |
|---|---|
| Pipeline completo | Corrida de punta a punta sobre el post 6826: plan → producción → tres compuertas → publicación en la misma URL → imagen → Rank Math → aviso al canal |
| QA | `test_qa.py` en verde: la pieza correcta pasa y **13 rupturas** se bloquean por su motivo |
| Cifras | `hechos.py` en verde sobre la pieza publicada |
| Verificación semántica | 7 afirmaciones CONFIRMADO contra la ficha 128/CFF del SAT |
| Auditor | `auditar.py --post 6826`: 🟢 VERDE, 4.402 palabras |
| Credenciales | `wp_publish.py --check`: `danabecerra`, administrator |
| Plan | 175+ tareas desde GSC con prefijo `/mexico/`; el digest del día lleva `wp_post_id`, `url_canonica` y `categoria_id` |
| Pre-vuelo | `pre_vuelo.py`: LISTO PARA CORRER |

## Qué falta

1. **Desplegar en Coolify.** El `Dockerfile`, el `entrypoint.sh` y los 8 jobs están listos, pero no
   hay contenedor corriendo: hoy nada se ejecuta solo. Pasos en `docs/COOLIFY.md`.
2. **Purga de cache.** WordPress tiene la versión nueva, el Varnish del sitio sigue sirviendo la
   anterior hasta que expire. `scripts/purgar_cache.py` existe y necesita `CLOUDWAYS_EMAIL` y
   `CLOUDWAYS_API_KEY` en el `.env`; sin credenciales no hace nada y no se queja.
3. **Archivo normativo corto.** Solo UMA y salario mínimo 2026 están verificados. ISR, IMSS,
   INFONAVIT, RESICO y CFDI están marcados 🟨: se puede nombrar la figura, no la cifra. El job de
   fuentes los transcribe del acto, y hasta entonces las piezas que dependen de esos números se
   bloquean (es el comportamiento correcto, no un defecto).
4. **Contenido de diciembre.** El manual fija 5 piezas semanales del 3 al 23 de diciembre; el plan
   actual es de actualizaciones, no tiene ese calendario cargado.

## Decisiones tomadas

- **No duplicar URL.** Toda ACTUALIZAR viaja con `wp_post_id` y `url_canonica`; el pipeline escribe
  sobre el post vivo, conserva slug y canónica y actualiza la fecha. El caso contrario —un
  `<slug>-revision`— se detectó y se corrigió el 29-10-2026.
- **Sin H1 en el cuerpo.** El tema pinta el título.
- **Sumario en el extracto.** 250–450 caracteres con la norma y la invitación a leer.
- **Sistema visual medido.** 6–27 módulos con estilo en línea; el QA cuenta y bloquea.
- **La fuente es el acto.** El archivo interno es un atajo: si el DOF o el SAT lo contradicen, manda
  el acto.
