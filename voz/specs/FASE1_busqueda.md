# Spec Fase 1 — Búsqueda de productos

Python: usar SIEMPRE `.venv/bin/python` (Python 3.11). No instalar paquetes nuevos sin avisar.
Datos: `data/catalogo.json` (lista de 39 productos) y `data/negocio.json`. NO modificarlos.

## 1. `app/search.py`

### Constantes (arriba del archivo, para iterar pesos)
```python
MODEL_NAME = "intfloat/multilingual-e5-base"
W_SEM = 0.5      # peso coseno semántico
W_FUZZ = 0.3     # peso fuzzy
BONUS_EXACTO = 0.3  # bonus si un sinónimo aparece como palabra(s) completa(s) en la consulta
```

### `normalizar(texto: str) -> str`
- minúsculas, quitar tildes (unicodedata NFKD, dejar ñ como n está bien), quitar puntuación
  (conservar el apóstrofo solo para aplicar el glosario, luego quitarlo), colapsar espacios.
- aplicar reemplazos del `glosario` de negocio.json (normalizando también las claves), por palabra completa,
  ordenando por largo de clave descendente (ej. "pan frances" → "marraqueta", "culantro" → "cilantro", "pa'" → "para").

### `limpiar_consulta(texto_normalizado: str) -> str`
Quita palabras que no identifican el producto, por palabra completa:
- números en dígitos y en palabra (un, una, uno, dos, tres, ... diez, medio, media, mitad, cuarto, docena? NO: "docena de huevos" es sinónimo; quitar solo si queda algo),
- unidades: kilo(s), kg, gramos, litro(s), paquete(s), bolsa(s), atado(s), malla(s), bandeja(s), caja(s) (cuidado: "caja de te" es sinónimo → limpiar sólo para el canal fuzzy/semántico, el bonus exacto se evalúa sobre el texto normalizado SIN limpiar),
- muletillas/pronombres: quiero, quisiera, deme, dame, me, te, le, pido, necesito, agrega(me), ponga(me), echa(me), por favor, unas, unos, un, una, el, la, los, las, de, del, para, hoy, manana, mijito, mijita, caserita, porfa, tambien, y, mas, poquito, maduritas, maduras, frescos/frescas (OJO: "fresco" NO se quita porque identifica queso fresco; sí quitar "frescos", "frescas", "fresquitos").
- Regla dura: la palabra suelta "te" NUNCA debe hacer match con el producto `te` (té). Sólo cuenta si aparece "tecito", "caja de te", "bolsitas de te", "te en bolsita(s)" o la palabra "té" con tilde en el texto ORIGINAL (detectar antes de normalizar: si el original contiene "té", reemplazar por "tecito" antes de normalizar).

### Clase `Buscador`
```python
class Buscador:
    def __init__(self, catalogo_path="data/catalogo.json", negocio_path="data/negocio.json", model_name=MODEL_NAME): ...
    def buscar(self, frase: str, k: int = 3) -> dict: ...
```
- Indexación: por producto, texto = `"passage: " + nombre + ". " + categoria + ". " + ", ".join(sinonimos)`.
  Embeddings normalizados (`normalize_embeddings=True`). Cachear en `data/cache/emb_<modelo>_<hash catálogo>.npy`.
- Consulta: `"query: " + consulta_limpia` (si queda vacía usar la normalizada).
- Score por producto:
  - `sem` = coseno (numpy dot).
  - `fuzz` = máx sobre (sinónimos normalizados + nombre normalizado) de `rapidfuzz.fuzz.WRatio(consulta_limpia, s)/100`;
    ignorar fuzzy para tokens de largo ≤ 2 (evita "te").
  - `exacto` = BONUS_EXACTO si algún sinónimo normalizado aparece como secuencia de palabras completas en el texto normalizado;
    bonus extra pequeño proporcional al nº de palabras del sinónimo (para que "queso fresco" gane a "fresco" y "leche sin lactosa" gane a "leche").
  - `score = W_SEM*sem + W_FUZZ*fuzz + exacto`.
- Devuelve top-k ordenado.

### Aclaraciones (antes del ranking; se devuelven igual los resultados)
- **queso**: si el texto normalizado contiene "queso"/"quesito" y NO contiene ninguna variedad (gauda, mantecoso, chanco, cabra, fresco) → `{"tipo":"queso","pregunta":<negocio.aclaraciones.queso.preguntar>,"opciones":[ids de productos con grupo=="queso"]}`.
- **queso_formato**: si menciona gauda/mantecoso/chanco y NO menciona formato (laminado, lamina(s), rebanado, tajado, trozo, pedazo) → `{"tipo":"queso_formato","pregunta":...,"opciones":[id_lam, id_trozo]}` de esa variedad.
- **pan**: si contiene la palabra completa "pan"/"pancito"/"panes" (después del glosario, así "pan batido"/"pan frances" ya son "marraqueta") y no contiene marraqueta/hallulla → `{"tipo":"pan","pregunta":...,"opciones":["marraqueta","hallulla"]}`.
- Ojo trampa: "tomates frescos" NO dispara queso (no contiene "queso").

### Salida de `buscar`
```python
{
  "consulta": "<texto limpio usado>",
  "aclaracion": None | {"tipo": "queso"|"queso_formato"|"pan", "pregunta": str, "opciones": [ids]},
  "resultados": [
    {"id": str, "nombre": str, "precio": int, "unidad_venta": str, "stock": bool, "score": float,
     "detalle": {"sem": float, "fuzz": float, "exacto": float}}
  ]
}
```
Además: función de módulo `get_buscador()` que devuelve un singleton (carga el modelo una sola vez).

## 2. `scripts/eval_busqueda.py`
- Carga `data/eval_busqueda.json` (lista de `{"frase","esperado"}`; `esperado` es un id o `"ACLARAR:queso"|"ACLARAR:queso_formato"|"ACLARAR:pan"`).
- Flags: `--modelo <nombre>` (override de MODEL_NAME), `--verbose`.
- Para casos con id: Hit@1 / Hit@3 sobre `resultados`; si el buscador devolvió una aclaración en un caso con id esperado, cuenta como fallo de Hit@1 (y como "aclaración espuria"), salvo que el id esperado esté en `aclaracion.opciones` (entonces solo se reporta como aviso).
- Para casos ACLARAR: acierto si `aclaracion.tipo` coincide.
- Imprime: N casos, Hit@1, Hit@3 (sobre casos con id), aciertos de aclaración (x/y), aclaraciones espurias, tiempo medio por consulta, y lista de fallos: `frase | esperado | top3 (id:score) | aclaracion`.
- Exit code 0 siempre. También escribir resultados en `data/cache/eval_busqueda_ultimo.json`.

## Criterio de aceptación
- `.venv/bin/python scripts/eval_busqueda.py` corre sin errores.
- Objetivo de métricas (lo itera el orquestador): Hit@3 ≥ 95 %, Hit@1 ≥ 85 %.
