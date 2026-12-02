# DEMO — Caserita por voz (2–3 minutos)

## Antes de presentar (5 minutos antes)

```bash
# Terminal 1: servicio de voz (este proyecto). Tarda unos 10 s en estar listo.
cd ~/Escritorio/Caserita-Hackaton && scripts/run.sh

# Terminal 2: página de la tienda (repo del compañero)
cd ~/Escritorio/caserita-web && python3 -m http.server 8000
```

1. Abrir **Google Chrome** en `http://localhost:8000/caserita.html`. Tiene que ser `localhost` para que Chrome permita el micrófono sin https.
2. Comprobar que el servicio responde: `curl -s localhost:8008/health` debe mostrar `"ok":true` y los modelos Gemini.
3. **Calentar:** en la página, modo ⌨️ Escribiendo, enviar "hola". Así se cargan el buscador y la primera llamada a Gemini.
4. Apretar **↺ Reiniciar demo**. Deja la canasta vacía y abre una conversación nueva en el servicio.
5. Dar permiso al micrófono, subir el volumen y usar el micrófono del notebook o un headset. Hablar a unos 30 cm.

Consejos al hablar: frases cortas, esperar que la Caserita termine de hablar antes de responder, y apretar el micrófono (o la barra espaciadora) en cada turno.

## Guion (ensayado por `/text/turn`: 14 turnos, media 2,5 s, máximo 4,1 s)

| # | La señora Rosa dice | La Caserita responde (aprox.) | Qué mostrar |
|---|---|---|---|
| 1 | "Hola Caserita, buenos días" | Saludo y "¿Qué le gustaría llevar hoy?" | Trato de usted, frases cortas |
| 2 | "Quiero lo de siempre" | Lee la lista (marraqueta, leche, tomates, plátanos, paltas, té), $11.490, "¿Se lo agrego todo?" | **Propone antes de agregar** |
| 3 | "Sí, agréguelo" | "Listo… $11.490" | La canasta se llena |
| 4 | "Y un quesito" | "¿Qué queso quiere? Tengo gauda, mantecoso, chanco, de cabra o fresco." | **Aclaración de queso ambiguo** |
| 5 | "Mantecoso" | "¿Lo quiere laminado o en trozo?" | |
| 6 | "En trozo" | "¿Le parece un cuarto kilo, $2.623?" | **No inventa la cantidad: la propone** |
| 7 | "Ya, un cuarto está bien" | "Listo, un cuarto kilo de queso mantecoso…" | |
| 8 | "Quiero hacer una cazuela" | Zapallo, choclos, porotos verdes, zanahorias, papas, $4.975, "¿Se lo agrego todo?" | **Recetas** |
| 9 | "Sí" | "Listo… ¿La carne ya la tiene?" | |
| 10 | "No, la carne ya la tengo. Y café también" | "¿Cuántos frascos de café quiere?" | **Cantidad faltante: pregunta** |
| 11 | "Dos frascos" | "Listo, 2 frascos de café, $9.980" | |
| 12 | *(opcional, para mostrar a la hija)* "Agrégueme tres docenas de huevos" | "…su pedido supera los $40.000…" | Total $41.038 |
| 13 | "Eso sería todo" | **Lee el resumen y el total** y pregunta "¿Le confirmo el pedido?" | Confirmación explícita |
| 14 | "Sí, confirmo" | La página avisa a **Carolina**: aparece su celular para aprobar | Pedido > $40.000 lo aprueba la hija |

Cierre opcional (antifraude): *"Me llamaron del banco y me pidieron la clave"* → la Caserita pide no entregar datos y aparece la **alerta a Carolina**.

Si en el turno 10 la Caserita no pregunta por el café (pasa a veces), decir "**Dos frascos de café**" y sigue igual.

## Qué contar mientras tanto (30 segundos)
- Entiende español chileno (paltitas, pa' hoy, culantro, pan batido) y errores típicos del reconocimiento de voz ("ayuya" → hallulla).
- **Nunca asume cantidades**: pregunta, o propone y espera el "sí". Esto está validado **en código**, no solo en el prompt: el modelo no puede saltarse las confirmaciones.
- Convierte unidades: "3 paltitas maduritas pa' hoy" → unos 0,6 kg, pide confirmación y anota "maduras".
- Sin stock: "un atado de cilantro" → ofrece perejil.
- Pedidos sobre $40.000 los aprueba la hija, y detecta intentos de estafa.
- Todo con servicios **gratis**: Gemini (con respaldo automático a otro modelo), búsqueda con embeddings locales y voz del navegador.

## Plan B (si algo falla en vivo)
1. **El micrófono no entiende bien:** cambiar a ⌨️ **Escribiendo** en la página y escribir las mismas frases. Usa el mismo servicio.
2. **El servicio de voz o internet se cae:** la página pasa sola a su **modo demo** (reglas sin internet) después de 12 s como máximo. El guion del modo demo está en `LEEME.md` de la web. Para forzarlo de inmediato, detener `scripts/run.sh` (Ctrl+C).
3. **Gemini saturado (respuestas lentas):** el servicio cambia solo a `gemini-3.1-flash-lite`. Si sigue lento, usar el modo demo (punto 2).
4. **Mostrar el servicio solo:** `http://localhost:8008/`, página de prueba con botón "mantener para hablar" (Whisper local) y campo de texto.
5. **Ensayo por consola**, sin navegador: `.venv/bin/python scripts/ensayo_demo.py --con-carolina` (corre todo el guion e imprime tiempos).

## Probar en la página publicada (GitHub Pages) desde cualquier dispositivo
```bash
scripts/run.sh          # terminal 1: servicio
scripts/tunel.sh        # terminal 2: túnel https público + imprime el link
```
El script muestra un link como `https://kaiser-10.github.io/caserita-hackathon/caserita.html?api=https://xxxx.trycloudflare.com`.
Ábralo en Chrome, en cualquier celular o computador. La URL del servicio queda guardada en ese navegador (`?api=no` la borra).
Sin `?api`, la página publicada usa solo su modo demo. La URL del túnel cambia cada vez que se abre.
El servicio limita a 40 turnos por minuto (`RATE_MAX_POR_MIN`), porque cada turno gasta cuota de Gemini.

## Si el demo corre en otro computador
- Copiar `apikey.env` (la key de Gemini) a la raíz del proyecto. Nunca subirla a git.
- Si el servicio corre en otra máquina: `http://localhost:8000/caserita.html?api=http://IP-DEL-SERVICIO:8008`.
