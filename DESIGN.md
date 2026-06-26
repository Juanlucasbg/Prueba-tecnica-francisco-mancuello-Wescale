# Notas de diseño

## El problema real (y el que NO es)

A ~1.000 items/día el sistema procesa **un item cada ~86 segundos**. Un solo worker
con generación de ~0,1s está sobre-provisto cientos de veces. Por eso el reto **no es
throughput** — es **correr sin supervisión de forma confiable** y **cerrar el loop de
aprendizaje** que hoy está abierto. Toda decisión de abajo optimiza eso. Cualquier broker
de mensajes o autoscaling sería resolver un problema que no tenemos.

## Qué estaba roto (verificado leyendo el código)

1. **Race en el claim** (`queue.py`): `SELECT ... LIMIT 1` seguido de un `UPDATE` aparte.
   Dos workers podían reclamar el mismo job y duplicar items.
2. **Fallos tragados** (`worker.py`): `except Exception` marcaba el job como `done` y
   seguía. El 10% de fallos del modelo desaparecía sin retry, sin estado `failed`, sin
   alerta — en contra directa del "cuando algo se rompe, queremos enterarnos".
3. **Zombies**: si el worker moría entre el `INSERT` del item y el `_finish`, el job
   quedaba `running` para siempre, sin recuperación.
4. **QA decorativo**: el resultado de `check()` se ignoraba; se imprimía y se seguía igual,
   alimentando los priors con generaciones malas.
5. **Loop de aprendizaje ABIERTO**: `learn.py` escribía pesos por nicho que **nadie leía**.
   `generate.py` nunca consultaba `priors`. Aprendíamos hacia un cajón cerrado.
6. **Señal de aprendizaje débil**: se usaba `self_confidence`, el modelo calificándose a sí
   mismo; el peso crecía sin cota y se actualizaba aun con QA fallido.
7. **Sin gate humano**: `publish.py` era `NotImplementedError`. La regla de negocio
   ("nada en vivo ni gasto sin aprobación de una persona") no estaba materializada.

## Qué construí y por qué

### Confiabilidad sin supervisión
- **Claim atómico con `FOR UPDATE SKIP LOCKED`** (`queue.py`): un único statement reclama
  el próximo job *y* recupera los huérfanos (`status='running' AND locked_until < now()`),
  e incrementa `attempts`. Postgres como cola es correcto y suficiente a esta escala.
- **Lease (`jobs.locked_until`)**: única forma de distinguir un job sano de uno zombie tras
  un kill. El lease acota cuánto tiempo un job queda trabado.
- **Taxonomía de errores explícita** (`worker.py`), reemplazando el "tragar todo":
  - *Error transitorio* (timeout del modelo) → **retry** con `seed=attempts` para muestrear
    distinto (el stub es determinístico sobre `(prompt, seed)`: sin variar el seed, un brief
    que falla fallaría idéntico para siempre y el retry sería teatro).
  - *Intentos agotados* (`>= MAX_ATTEMPTS`) → **dead-letter** a `failed`, se guarda
    `last_error`, y se **alerta** vía el seam `Notifier`.
  - *Rechazo de calidad* (QA falla) → **no es error**: el job termina `done`, el item queda
    `rejected` y se registra señal negativa. Reintentar no tendría sentido.
  - *Job veneno* que crashea el worker antes del `except` → el guard `attempts > MAX_ATTEMPTS`
    al inicio lo dead-lettea en vez de re-procesarlo infinitamente.
- **Una transacción por job**: item + outcome de QA + prior + cierre del job commitean
  juntos o se revierten juntos. Un crash en el medio no deja un item a medio escribir que
  se duplique al recuperar. (El código anterior commiteaba el item *antes* del `_finish`,
  exactamente el bug de duplicación que el lease habría destapado.)

### El paso de aprendizaje, con el loop CERRADO
- **Lectura** (`generate.choose_model`): la generación ahora **lee `priors`**. Un nicho se
  promueve al modelo barato sólo con evidencia suficiente (`MIN_TRIALS`) y una tasa de
  aprobación probada (`PROMOTE_THRESHOLD`). Esta es la línea que faltaba: lo que el
  aprendizaje escribe ahora **cambia la generación**.
- **Escritura** (`learn.record_outcome`): `priors.weight` es un **EWMA acotado a [0,1]** de
  la tasa de aprobación de QA — la señal es el **outcome real del gate**, no el autograde del
  modelo. `LEAST/GREATEST` lo mantienen en rango (se acabó la deriva no acotada).
- **Feedback genuino**: si un nicho promovido empieza a fallar QA, su EWMA decae bajo el
  umbral y la política **vuelve sola al modelo seguro**. Loop cerrado de verdad.

### Gate de aprobación humana
- Ciclo de vida del item (`items.py`, máquina de estados en un solo lugar con transiciones
  guardadas): `new → ready → approved → published`, o `new → rejected`.
- La generación es autónoma **hasta `ready`** — sin plata, nada en vivo. El worker **nunca**
  llama a `publish` (ni siquiera lo importa).
- `publish.py` exige `status == 'approved'` con un assert duro; sólo es alcanzable desde el
  CLI de revisión (`scripts/review.py`: `list` / `approve` / `reject` / `publish`).

### Control de costo
- `items.cost_usd` y `items.model` persistidos por item (atribución y auditoría).
- La elección de modelo atada a priors es la palanca principal: una flota totalmente
  promovida baja el techo diario de ~$40 (todo `big`) a ~$2 (todo `small`).
- **Budget guard** en el loop: si el gasto del día alcanza `DAILY_BUDGET_USD`, el worker
  pausa y alerta en vez de seguir gastando.

### Arquitectura (seams, sin abstraer de más)
- Ports como `Protocol`: `LLMClient` (`llm.py`), `Notifier` (`notify.py`), `Clock`
  (`clock.py`). El stub local es **un adapter** detrás de `LLMClient`; cambiarlo por una API
  real es una línea en el composition root. `config.py` centraliza la política (todo
  override-able por entorno).
- El `Worker` es un dataclass que recibe sus colaboradores inyectados (testeable con fakes);
  un `process(job_id)` a nivel de módulo preserva el contrato del que dependen los scripts y
  el smoke test.
- **Decisión deliberada:** mantuve la estructura *flat* de módulos del repo en vez de una
  jerarquía `ports/adapters/core/`. Para ~14 archivos chicos, anidar carpetas es ceremonia,
  no arquitectura, y sería el "enterprise code" que el README pide evitar. La separación está
  en la **responsabilidad** de cada módulo, no en la profundidad de carpetas.

## Caveat honesto sobre el aprendizaje contra el stub

En este stub, `self_confidence` (y por ende el resultado de QA) es **independiente del
modelo elegido**: el seed depende de `(prompt, seed)`, no del modelo. Así que el loop, tal
como queda cableado contra el stub, **optimiza costo bajo un piso de calidad**, no calidad.
Con un modelo real donde la variante barata es genuinamente peor en ciertos nichos, el
**mismo código** mejora calidad: los fallos arrastran al nicho de vuelta a `big`. Lo digo
explícito en vez de fingir que el stub demuestra una mejora de calidad.

Para que esto no quede sólo argumentado, el test `test_loop_reverts_to_protect_quality`
inyecta un modelo donde el barato SÍ falla QA en un nicho y verifica que el loop lo detecta y
**revierte solo** al modelo seguro — la protección de calidad queda **demostrada**, no supuesta.

## Qué decidí NO construir (y por qué)

- **Broker real (SQS/Rabbit/Celery)** — Postgres con `SKIP LOCKED` + lease es correcto y
  suficiente a 1k/día; un broker agrega superficie de operación a cambio de nada.
- **Autoscaling / multi-worker para escala** — 1 item/86s; un worker sobra. `SKIP LOCKED`
  igual queda por seguridad durante deploys solapados, no por throughput.
- **Stack de métricas (Prometheus/Grafana/OTel)** — reemplazado por logs estructurados + el
  seam `Notifier`; un backend real es cambiar un adapter.
- **UI de revisión** — el CLI (`scripts/review.py`) satisface el gate humano; la UI es
  presentación, fuera de alcance.
- **Bandit/RL contextual** — el EWMA con warmup y umbral es un bandit-lite deliberado;
  Thompson sampling no se justifica con una señal que, contra el stub, es independiente del
  modelo.
- **LLM real / gasto real de publish** — el stub se queda; `publish` implementa el *gate*,
  no el gasto.
- **AuthN/Z, ledger de migraciones, gestión de secretos** — herramienta interna de un solo
  operador. Nota: `migrate.py` re-ejecuta todos los `.sql` en cada corrida, por eso `0002`
  es idempotente (`IF NOT EXISTS`); un ledger real es lo primero a sumar si el equipo crece.
- **Exactly-once** — elegí *at-least-once* + una transacción por job: sin duplicados en el
  camino feliz, y reprocesamiento limpio ante crash. Es la postura de consistencia correcta
  para este dominio (la idempotencia importaría más con un publish real que gaste dinero).
- **`cost_usd` como `REAL`** — single-precision alcanza para el techo diario a esta escala
  (~$40, ~7 dígitos significativos). Con gasto real y acumulación a largo plazo, lo correcto
  sería `NUMERIC(10,4)` (sin drift binario). Lo dejo en `REAL` por simplicidad y lo señalo:
  es lo primero a cambiar cuando el costo deje de ser de un stub.

## Cómo verificar

```bash
make reset && make setup     # aplica 0001 + 0002 (idempotente)
make seed                    # carga briefs y encola un job por cada uno
make worker                  # corre el worker (Ctrl-C para frenar); ver items 'ready'
make review                  # lista items esperando aprobación humana
python scripts/review.py approve <id> && python scripts/review.py publish <id>
make test                    # smoke original + 22 tests nuevos
```
