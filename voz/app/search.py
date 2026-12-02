"""Búsqueda híbrida de productos (semántica + fuzzy + exacto) para Caserita."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import numpy as np

MODEL_NAME = "intfloat/multilingual-e5-base"
W_SEM = 0.5      # peso coseno semántico
W_FUZZ = 0.3     # peso fuzzy
BONUS_EXACTO = 0.3  # bonus si un sinónimo aparece como palabra(s) completa(s) en la consulta
BONUS_POR_PALABRA = 0.05  # bonus extra por palabra del sinónimo (frases largas ganan)

ROOT = Path(__file__).resolve().parent.parent

NUMEROS = {
    "un", "una", "uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho",
    "nueve", "diez", "medio", "media", "mitad", "cuarto", "mil", "pesos",
}
UNIDADES = {
    "kilo", "kilos", "kg", "kgs", "gramos", "gramo", "gr", "litro", "litros", "lt", "lts",
    "paquete", "paquetes", "bolsa", "bolsas", "atado", "atados", "malla", "mallas",
    "bandeja", "bandejas", "caja", "cajas",
}
MULETILLAS = {
    "quiero", "quisiera", "deme", "dame", "me", "te", "le", "pido", "necesito",
    "agrega", "agregame", "ponga", "pongame", "echa", "echame", "por", "favor",
    "unas", "unos", "el", "la", "los", "las", "de", "del", "para", "hoy", "manana",
    "mijito", "mijita", "caserita", "porfa", "tambien", "y", "mas", "poquito",
    "maduritas", "maduras", "frescos", "frescas", "fresquitos", "fresquitas",
    "con", "en", "pa", "e",
}
STOP = NUMEROS | UNIDADES | MULETILLAS

VARIEDADES_QUESO = {"gauda", "mantecoso", "chanco", "cabra", "fresco"}
FORMATOS = {"laminado", "laminados", "lamina", "laminas", "rebanado", "rebanados",
            "tajado", "tajados", "trozo", "trozos", "pedazo", "pedazos"}


def _sin_tildes(t: str) -> str:
    t = unicodedata.normalize("NFKD", t)
    return "".join(c for c in t if not unicodedata.combining(c))


def _base(texto: str) -> str:
    """minúsculas, sin tildes, sin puntuación salvo apóstrofo."""
    t = _sin_tildes(texto.lower())
    t = re.sub(r"[^a-z0-9' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


_GLOSARIO_CACHE: dict = {}


def _glosario(glosario: dict | None):
    if glosario is None:
        glosario = _cargar_glosario_default()
    key = id(glosario)
    if key not in _GLOSARIO_CACHE:
        pares = [(_base(k), _base(v)) for k, v in glosario.items()]
        pares.sort(key=lambda p: len(p[0]), reverse=True)
        _GLOSARIO_CACHE[key] = (glosario, pares)
    return _GLOSARIO_CACHE[key][1]


_DEFAULT_GLOSARIO = None


def _cargar_glosario_default():
    global _DEFAULT_GLOSARIO
    if _DEFAULT_GLOSARIO is None:
        with open(ROOT / "data" / "negocio.json", encoding="utf-8") as f:
            _DEFAULT_GLOSARIO = json.load(f).get("glosario", {})
    return _DEFAULT_GLOSARIO


def normalizar(texto: str, glosario: dict | None = None) -> str:
    # Regla dura: "té" con tilde en el original -> "tecito" (antes de quitar tildes)
    texto = re.sub(r"(?<!\w)té(?!\w)", "tecito", unicodedata.normalize("NFC", texto.lower()))
    t = _base(texto)
    for k, v in _glosario(glosario):
        t = re.sub(r"(?<![a-z0-9'])" + re.escape(k) + r"(?![a-z0-9'])", v, t)
    t = t.replace("'", "")
    return re.sub(r"\s+", " ", t).strip()


def limpiar_consulta(texto_normalizado: str) -> str:
    palabras = [p for p in texto_normalizado.split()
                if p not in STOP and not p.isdigit() and not re.fullmatch(r"\d+([.,]\d+)?", p)]
    return " ".join(palabras)


def _contiene_secuencia(palabras: list, sec: list) -> bool:
    n = len(sec)
    return n > 0 and any(palabras[i:i + n] == sec for i in range(len(palabras) - n + 1))


class Buscador:
    def __init__(self, catalogo_path="data/catalogo.json", negocio_path="data/negocio.json",
                 model_name=MODEL_NAME):
        from rapidfuzz import fuzz
        from sentence_transformers import SentenceTransformer

        self._fuzz = fuzz
        self.model_name = model_name
        cat_p, neg_p = Path(catalogo_path), Path(negocio_path)
        if not cat_p.is_absolute() and not cat_p.exists():
            cat_p = ROOT / catalogo_path
        if not neg_p.is_absolute() and not neg_p.exists():
            neg_p = ROOT / negocio_path
        raw = cat_p.read_bytes()
        self.catalogo = json.loads(raw.decode("utf-8"))
        self.negocio = json.loads(neg_p.read_text(encoding="utf-8"))
        self.glosario = self.negocio.get("glosario", {})
        self.model = SentenceTransformer(model_name)

        self._sinonimos = []
        for p in self.catalogo:
            ss = {normalizar(s, self.glosario) for s in p["sinonimos"] + [p["nombre"]]}
            self._sinonimos.append([s for s in ss if s])
        self._sin_exactos = [
            [normalizar(s, self.glosario) for s in p["sinonimos"]] for p in self.catalogo
        ]

        h = hashlib.sha1(raw).hexdigest()[:12]
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", model_name)
        cache = cat_p.parent / "cache" / f"emb_{safe}_{h}.npy"
        if cache.exists():
            self.emb = np.load(cache)
        else:
            textos = ["passage: " + p["nombre"] + ". " + p["categoria"] + ". " + ", ".join(p["sinonimos"])
                      for p in self.catalogo]
            self.emb = self.model.encode(textos, normalize_embeddings=True)
            cache.parent.mkdir(parents=True, exist_ok=True)
            np.save(cache, self.emb)

    # ---- aclaraciones ----
    def _aclaracion(self, norm: str):
        ac = self.negocio.get("aclaraciones", {})
        pal = norm.split()
        pset = set(pal)
        hay_queso = any(w.startswith("queso") or w.startswith("quesit") for w in pal)
        variedades = [w for w in pal if w.rstrip("s") in VARIEDADES_QUESO]
        if hay_queso and not variedades:
            return {"tipo": "queso", "pregunta": ac.get("queso", {}).get("preguntar", "¿Qué queso quiere?"),
                    "opciones": [p["id"] for p in self.catalogo if p.get("grupo") == "queso"]}
        for v in variedades:
            v = v.rstrip("s")
            if v in ("gauda", "mantecoso", "chanco") and not (pset & FORMATOS):
                ops = [p["id"] for p in self.catalogo
                       if p["id"].startswith(f"queso_{v}_")]
                return {"tipo": "queso_formato",
                        "pregunta": ac.get("queso_formato", {}).get("preguntar", "¿Lo quiere laminado o en trozo?"),
                        "opciones": ops}
        if pset & {"pan", "pancito", "panes"} and not (pset & {"marraqueta", "marraquetas", "hallulla", "hallullas"}):
            return {"tipo": "pan", "pregunta": ac.get("pan", {}).get("preguntar", "¿Qué pan quiere?"),
                    "opciones": ["marraqueta", "hallulla"]}
        return None

    def buscar(self, frase: str, k: int = 3) -> dict:
        norm = normalizar(frase, self.glosario)
        limpia = limpiar_consulta(norm) or norm
        aclaracion = self._aclaracion(norm)

        q = self.model.encode(["query: " + limpia], normalize_embeddings=True)[0]
        sem = self.emb @ q
        toks_fuzz = [t for t in limpia.split() if len(t) > 2]
        q_fuzz = " ".join(toks_fuzz)
        pal_norm = norm.split()

        res = []
        for i, p in enumerate(self.catalogo):
            f = 0.0
            if q_fuzz:
                f = max((self._fuzz.WRatio(q_fuzz, s) / 100 for s in self._sinonimos[i] if len(s) > 2),
                        default=0.0)
            ex = 0.0
            for s in self._sin_exactos[i]:
                sec = s.split()
                if _contiene_secuencia(pal_norm, sec):
                    ex = max(ex, BONUS_EXACTO + BONUS_POR_PALABRA * len(sec))
            sc = W_SEM * float(sem[i]) + W_FUZZ * f + ex
            res.append((sc, i, float(sem[i]), f, ex))
        res.sort(key=lambda r: r[0], reverse=True)
        resultados = []
        for sc, i, s_, f_, e_ in res[:k]:
            p = self.catalogo[i]
            resultados.append({
                "id": p["id"], "nombre": p["nombre"], "precio": p["precio"],
                "unidad_venta": p["unidad_venta"], "stock": p["stock"], "score": round(sc, 4),
                "detalle": {"sem": round(s_, 4), "fuzz": round(f_, 4), "exacto": round(e_, 4)},
            })
        return {"consulta": limpia, "aclaracion": aclaracion, "resultados": resultados}


_SINGLETON = None


def get_buscador() -> Buscador:
    global _SINGLETON
    if _SINGLETON is None:
        _SINGLETON = Buscador()
    return _SINGLETON
