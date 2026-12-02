# 🥬 Caserita: verdulería por voz para personas mayores

Prototipo para la Hackathon Tertulias 2026 (eje: personas mayores).

## Cómo abrirlo

1. Abrir `caserita.html` en **Google Chrome** (el reconocimiento de voz solo funciona bien ahí).
2. Para que Chrome no pida permiso del micrófono a cada rato, mejor servirlo localmente:
   ```bash
   python3 -m http.server 8000
   # y abrir http://localhost:8000/caserita.html
   ```
3. Para mostrarlo con link: subirlo a GitHub Pages o Vercel (el micrófono necesita https).

## Qué hace

- **2 modos:** 🎤 Hablando · ⌨️ Escribiendo (si el navegador no reconoce voz, parte en Escribiendo).
- **Catálogo siempre visible** ("Nuestros productos"): categorías, buscador y botones grandes ＋ Agregar / − cantidad ＋. Lo que está en la canasta se marca en verde.
- **Preguntas por voz sobre productos:** "¿qué frutas tiene?" muestra las frutas y las nombra; "¿cuánto está la palta?" dice el precio y ofrece agregarla; "¿tiene frutillas?" responde y la destaca en pantalla; "¿qué quesos tiene?" nombra los quesos.
- **Lo de siempre:** se calcula solo con los 8 pedidos anteriores (falsos) de la señora Rosa. Entra lo que aparece en al menos el 60% de sus pedidos.
- **Recetas:** "quiero hacer cazuela" o "ensalada" agrega los ingredientes.
- **Reemplazos:** el cilantro está sin stock a propósito y ofrece perejil.
- **Preferencias:** "las paltas que no estén tan maduras" queda anotado en el producto.
- **Confirmación hablada** antes de enviar el pedido.
- **Hija en copia:** pedidos sobre $40.000 los aprueba Carolina desde su "celular".
- **Antifraude:** "me llamaron del banco..." activa una alerta y avisa a la hija.
- **Pensado para personas mayores:**
  - Lo último que dijo la Caserita se muestra **en grande**, con un botón **🔁 Repetir lo que dijo** (también funciona diciendo "¿qué dijo?" o "repita"). La conversación completa queda plegada en "Ver toda la conversación".
  - Un **letrero de estado** dice en palabras qué está pasando: "Apriete el botón naranjo", "La estoy escuchando… hable ahora", "Un momentito…", "La Caserita está hablando".
  - **Barra fija abajo** con la cantidad de productos, el total, **↩ Deshacer** y **✅ Terminar pedido**, siempre a la vista.
  - Botones **"Quitar"** con texto en la canasta (en vez de ✕).
  - **Pantalla final** grande al confirmar: qué llega, cuándo y cuánto paga.
  - **⚙️ Ajustes** guarda lo que no es del día a día: letra más grande o más chica, hablar más lento y reiniciar demo.
  - **En el celular** el micrófono va en la barra de abajo, siempre a mano, y la barra se acomoda en dos filas en pantallas chicas.
  - **Bienvenida la primera vez** (o después de "Reiniciar demo"): explica cómo se usa en 3 pasos y **pide permiso** para guardar las compras y para avisar a la hija (lineamiento 05: datos personales y consentimiento). Se puede cambiar en ⚙️ Ajustes. Si dice que no, la Caserita no guarda historial ni manda avisos.
  - El celular de Carolina explica para qué sirve mientras no hay avisos.
  - **Auditoría automática WCAG 2 AA (axe-core): 0 errores.**
  - Precios escritos en simple ("$1.290 el kilo"), sin animaciones si el celular tiene activado "reducir movimiento", y todo usable con teclado (barra espaciadora = micrófono).
- **Historial:** "📋 Mis pedidos" muestra los pedidos y lo que la Caserita aprendió.
- **⚙️ Ajustes → Reiniciar demo** antes de presentar, para dejar todo limpio.

## Para el compañero de la IA 🤖

Todo el código está en un solo archivo, separado por secciones numeradas:

- **Oído (sección 6):** hoy usa el reconocimiento de Chrome (`es-CL`). Si eligen otro servicio, se reemplazan `escuchar()` y `dejarDeEscuchar()`; al final solo hay que llamar `procesar(texto)`.
- **Cerebro (sección 5):** cambiar `CONFIG.cerebro` a `'ia'` e implementar `cerebroIA(texto, estado)`. El prompt ya está listo en `construirPrompt(estado)` (catálogo, glosario chileno, reglas y formato). La IA debe devolver:
  ```json
  {"decir": "texto que dirá en voz alta", "acciones": [{"tipo": "agregar", "id": "papa", "cantidad": 1}]}
  ```
- Si la IA falla o se cae internet, la página usa sola el **modo demo** (reglas sin internet). El demo nunca se queda mudo.
- ⚠️ No dejar la clave de la API escrita en el código si lo suben a internet.

## Guion del demo (frases que funcionan en modo demo)

1. "Hola, Caserita"
2. "Sí, lo de siempre, pero quiero hacer una cazuela"
3. "Las paltitas que no estén tan maduras"
4. "Y un atado de cilantro" → ofrece perejil → "Ya"
5. "¿Qué frutas tiene?" → muestra las frutas → "¿Cuánto están las frutillas?" → "Sí"
6. "¿Cuánto llevo?"
7. "Eso es todo" → "Sí, confirmo" → mostrar el celular de Carolina
8. (Extra) "Me llamaron del banco y me dijeron que comprara tarjetas de regalo" → alerta

> El saludo inicial se escucha al apretar el micrófono por primera vez (Chrome bloquea el audio antes de la primera interacción).
