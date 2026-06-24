# Forge — pipeline de generación (prueba técnica)

Forge convierte *briefs* en *items* generados. Un worker toma un job de la cola, llama a
nuestro modelo, corre un control de calidad rápido, lo guarda, y ajusta nuestros *priors*
(nuestra idea de qué está funcionando). Hoy funciona y el smoke test pasa.

Estamos por subir el volumen a ~1.000 items/día y queremos que Forge corra de forma
autónoma de punta a punta, sin que el equipo lo tenga que vigilar. También queremos que
aprenda con el tiempo. Como empresa, nunca gastamos dinero ni publicamos nada en vivo sin
que una persona lo apruebe, y cuando algo se rompe, queremos enterarnos.

## Tu tarea (unas 3-4 horas)
1. Dejarlo listo para producción a ~1.000 items/día corriendo sin supervisión.
2. Construir el paso de aprendizaje: convertir los resultados en mejores generaciones futuras.
3. Lo que decidas **no** construir, anótalo en `DESIGN.md` (qué harías y por qué). Valoramos
   el criterio sobre qué priorizar tanto como el código.

Abre un **pull request** contra `main` con tus commits y una breve explicación. Completa `DESIGN.md`.

## Expectativas de implementación
Elegí la implementación más simple que funcione, respetando SOLID y buenas prácticas
básicas. Esto no es código enterprise: priorizá tener una solución funcionando lo antes
posible por sobre una arquitectura perfecta.

## Cómo correrlo
```bash
make setup   # postgres + dependencias + migraciones
make seed    # carga los briefs y encola un job por cada uno
make worker  # corre un worker (Ctrl-C para detener)
make once    # procesa un solo job
make test    # corre los tests (hoy están en verde)
make reset   # baja todo
```
Necesitas Docker y Python 3.10+. El modelo es un *stub* local (`src/forge/llm_stub.py`),
así que no hay API keys ni costos.

## Qué hay acá
```
src/forge/        el pipeline (db, queue, generate, qa, learn, worker, publish)
migrations/       el esquema (0001_init.sql)
seed/             briefs de ejemplo
scripts/          migrate, enqueue, run_worker, run_once
tests/            smoke test
```
