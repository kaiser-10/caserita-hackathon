# scripts/grabar.py → python scripts/grabar.py
import json, queue, sys
from pathlib import Path
import sounddevice as sd, soundfile as sf

FRASES = [
 ("Hola, quiero lo de siempre no más", "lo_de_siempre"),
 ("Quiero unas paltitas maduritas pa' hoy", "palta"),
 ("Deme medio kilo de pan batido", "marraqueta"),
 ("Dame dos de pan", "ACLARAR:pan"),
 ("Y un quesito", "ACLARAR:queso"),
 ("Un cuarto de queso mantecoso en trozo", "queso_mantecoso_trozo"),
 ("Queso gauda laminado, un paquete", "queso_gauda_lam"),
 ("Quiero hacer una cazuela", "receta:cazuela"),
 ("¿Tiene culantro?", "cilantro"),
 ("Un litro de leche y una docena de huevos", ["leche", "huevos"]),
 ("Una cajita de tecito", "te"),
 ("Unos fideos, dos paquetes", "tallarines"),
 ("Tres choclitos", "choclo"),
 ("Un kilo de tomates no tan maduros pa' mañana", "tomate"),
 ("Sáqueme las papas", "papa"),
 ("¿Cuánto llevo?", None),
 ("Sí, agréguelo", None),
 ("No, eso no", None),
 ("Leche sin lactosa, dos litros", "leche_sl"),
 ("Ya, eso sería todo", None),
]
voz = sys.argv[1] if len(sys.argv) > 1 else "martin"     # para grabar varias voces
out = Path("data/audios"); out.mkdir(parents=True, exist_ok=True)
esperado_path = out / "esperado.json"
esperado = json.loads(esperado_path.read_text()) if esperado_path.exists() else []

def grabar(path):
    q = queue.Queue()
    with sf.SoundFile(path, "w", samplerate=16000, channels=1, subtype="PCM_16") as f, \
         sd.InputStream(samplerate=16000, channels=1, callback=lambda d, *_: q.put(d.copy())):
        input("   🔴 Grabando… [Enter] para parar")
        while not q.empty(): f.write(q.get())

for i, (texto, prod) in enumerate(FRASES, 1):
    nombre = f"{voz}_{i:02d}.wav"
    print(f"\n[{i}/{len(FRASES)}] «{texto}»")
    if input("   [Enter] grabar · [s] saltar: ").lower() == "s": continue
    while True:
        grabar(out / nombre)
        if input("   ¿Repetir? [r] / [Enter] seguir: ").lower() != "r": break
    esperado = [e for e in esperado if e["archivo"] != nombre]
    esperado.append({"archivo": nombre, "texto": texto, "producto_esperado": prod, "voz": voz})
    esperado_path.write_text(json.dumps(esperado, ensure_ascii=False, indent=2))
print(f"\n✅ Listo: {len(esperado)} audios en {out}")
