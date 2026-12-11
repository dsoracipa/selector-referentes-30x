"""Pasos con IA para Andrés Bilbao: cliente con freno, juez de nicho, analizador, extractor de molde,
guionista que TRANSPONE y juez de guion.

Reusa de proyecto20x\\app: GeminiClient (reintentos), models (Candidate, Script, VideoAnalysis),
vocab (formato fijo) y llm_steps (_load_json, cambia_formato_sin_explicar, GeminiVideoAnalyzer).
Aquí cambia el perfil (Andrés en vez de "gimnasio en Bogotá"), el vocabulario de rasgos (el del vault) y la
forma de escribir: el guion se TRANSPONE al mundo de Andrés, no se traduce.
"""
from __future__ import annotations

import contextlib
import json
import re
import threading
import time
import unicodedata
from collections import Counter, deque
from typing import Any, Optional

from app.gemini_client import GeminiClient, GeminiQuotaExhausted
from app.llm_steps import GeminiVideoAnalyzer, _load_json, cambia_formato_sin_explicar
from app.models import Candidate, Script, VideoAnalysis
from app.vocab import ELEMENTOS_VISUALES, FORMATO, enum, normalizar_formato, normalizar_formato_guion, opciones_prompt

RPM_MAX = 12  # tope propio, bajo el límite gratis de 15 por minuto
_CTA_COMENTA_RE = re.compile(r"\bcoment[aáeé]\w*|\bescrib[ií]\w*\s+[\"“'«]|\bdejá\s+en\s+los\s+comentarios", re.IGNORECASE)

TOPE_TRADUCCION = 4     # F: si el juez dice es_traduccion=true, la nota no pasa de 4
TOPE_PROBLEMA = 3       # problema de código (términos prohibidos, CTA de comentar, copia, formato, duración)
MIN_NOTA = 7            # por debajo se reescribe


def cta_pide_comentar(cta: str) -> bool:
    """True si el CTA es del tipo 'comenta X palabra' (prohibido para Andrés)."""
    return bool(_CTA_COMENTA_RE.search(cta or ""))


def sin_tildes(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", str(t or "")) if not unicodedata.combining(c))


def norm(t: str) -> str:
    return sin_tildes(t).lower().strip()


# ---------- cliente con freno y contador ----------
class ThrottledGemini(GeminiClient):
    """GeminiClient que cuenta cada llamada real (reintentos incluidos), por uso y por modelo, y no pasa de
    RPM_MAX por minuto. Una 429 por cuota DIARIA se convierte en GeminiQuotaExhausted y marca ESE modelo como
    agotado (los demás modelos siguen disponibles: así el juez puede volver al lite)."""

    def __init__(self, api_key: str, rpm: int = RPM_MAX) -> None:
        super().__init__(api_key)
        self._lock = threading.Lock()
        self._recent: deque[float] = deque()
        self._rpm = rpm
        self._tl = threading.local()
        self.calls = 0
        self.por_uso: Counter = Counter()
        self.por_modelo: Counter = Counter()
        self.agotados: set[str] = set()

    @contextlib.contextmanager
    def uso(self, etiqueta: str):
        """Etiqueta las llamadas hechas dentro del bloque (en este hilo): nicho, analisis, molde, guion, juez..."""
        anterior = getattr(self._tl, "uso", None)
        self._tl.uso = etiqueta
        try:
            yield
        finally:
            self._tl.uso = anterior

    @property
    def quota_exhausted(self) -> bool:
        return bool(self.agotados)

    def _wait_slot(self) -> None:
        while True:
            with self._lock:
                now = time.monotonic()
                while self._recent and now - self._recent[0] > 60:
                    self._recent.popleft()
                if len(self._recent) < self._rpm:
                    self._recent.append(now)
                    self.calls += 1
                    self.por_uso[getattr(self._tl, "uso", None) or "otro"] += 1
                    self.por_modelo[getattr(self._tl, "modelo", None) or "?"] += 1
                    return
                espera = 60 - (now - self._recent[0]) + 0.2
            time.sleep(max(espera, 0.2))

    def _call(self, fn):
        modelo = getattr(self._tl, "modelo", None)

        def contado():
            self._wait_slot()
            try:
                return fn()
            except Exception as e:  # noqa: BLE001
                m = str(e).lower()
                if "perday" in m or "per day" in m or "daily" in m:
                    self.agotados.add(modelo or "?")
                    # mensaje sin las palabras que el cliente base toma por "reintentable"
                    raise GeminiQuotaExhausted(f"cuota diaria agotada en {modelo}") from e
                raise

        return super()._call(contado)

    def _con_modelo(self, modelo: str):
        if modelo in self.agotados:
            raise GeminiQuotaExhausted(f"cuota diaria agotada en {modelo}")
        self._tl.modelo = modelo

    def generate_text(self, model: str, prompt: str, *, json_mode: bool = False) -> str:
        self._con_modelo(model)
        try:
            return super().generate_text(model, prompt, json_mode=json_mode)
        finally:
            self._tl.modelo = None

    def generate_from_youtube(self, model: str, url: str, prompt: str, *, json_mode: bool = False) -> str:
        self._con_modelo(model)
        try:
            return super().generate_from_youtube(model, url, prompt, json_mode=json_mode)
        finally:
            self._tl.modelo = None

    def embed_lote(self, textos: list[str]) -> list[list[float]]:
        """Embeddings de varios textos en UNA llamada (tipo de tarea: similitud semántica)."""
        self._con_modelo(self.embed_model)
        types = self._types

        def fn():
            resp = self.client.models.embed_content(
                model=self.embed_model, contents=list(textos),
                config=types.EmbedContentConfig(task_type="SEMANTIC_SIMILARITY"))
            return [list(e.values) for e in resp.embeddings]

        try:
            return self._call(fn)
        finally:
            self._tl.modelo = None


# ---------- juez de nicho ----------
class NicheJudgeAndres:
    """¿Andrés podría adaptar este Short a su cuenta? Devuelve (adaptable, vende_producto, razón)."""

    def __init__(self, client, model: str, perfil: dict) -> None:
        self.client = client
        self.model = model
        self.perfil = perfil

    def _intro(self) -> str:
        return (
            f"Eres editor de contenido de {self.perfil['nombre']} ({self.perfil['quien_es']}). "
            f"Su tema es {self.perfil['tema_objetivo']}. Su audiencia: {self.perfil['audiencia']}. "
            "Decide si un Short viral se puede ADAPTAR como referente para su cuenta (comunicación/persuasión, "
            "audiencia general y profesional en Latam).\n\n"
            "Responde adaptable=false si el video: (a) vende un producto, curso o servicio, (b) es humor o "
            "entretenimiento sin enseñanza, (c) está fuera de comunicación, persuasión, negociación, liderazgo "
            "o mentalidad profesional, o (d) depende de algo que Andrés no puede hacer a cámara él solo.\n\n")

    def juzgar(self, c: Candidate, analysis: Optional[VideoAnalysis] = None) -> dict[str, Any]:
        ctx = f"Título: {c.title}\nCanal: {c.channel_title}\nDuración: {c.duration_seconds} s\n"
        if analysis is not None:
            ctx += (f"Resumen: {analysis.summary}\nGancho: {analysis.hook}\nCTA: {analysis.cta}\n"
                    f"Transcripción (inicio): {analysis.transcript[:700]}\n")
        else:
            ctx += "(Solo se conoce el título; sé estricto solo si el título delata un producto, humor o tema ajeno.)\n"
        prompt = (self._intro() + f"{ctx}\n"
                  'Responde SOLO JSON: {"adaptable": true|false, "vende_producto": true|false, "razon": "una frase"}')
        data = _load_json(self.client.generate_text(self.model, prompt, json_mode=True))
        if "adaptable" not in data:
            raise ValueError("juez de nicho sin respuesta válida")
        return {
            "adaptable": bool(data["adaptable"]),
            "vende_producto": bool(data.get("vende_producto", False)),
            "razon": str(data.get("razon", "")),
        }

    def juzgar_titulos(self, cands: list[Candidate], por_llamada: int = 25) -> dict[str, dict[str, Any]]:
        """Juzga muchos Shorts solo con el título, en lotes (una llamada por lote). Devuelve {video_id: juicio}.
        Un video que el modelo no devuelve queda fuera: se reintenta en la próxima corrida."""
        out: dict[str, dict[str, Any]] = {}
        for i in range(0, len(cands), por_llamada):
            lote = cands[i:i + por_llamada]
            lista = "\n".join(f"{n}. {c.title} (canal: {c.channel_title}, {c.duration_seconds} s)"
                              for n, c in enumerate(lote, 1))
            prompt = (self._intro() + "(Solo se conoce el título; sé estricto solo si el título delata un producto, "
                      "humor o tema ajeno.)\n\nVIDEOS:\n" + lista + "\n\n"
                      'Responde SOLO un arreglo JSON, uno por video: [{"n": 1, "adaptable": true|false, '
                      '"vende_producto": true|false, "razon": "una frase"}]')
            raw = self.client.generate_text(self.model, prompt, json_mode=True)
            try:
                data = json.loads(raw[raw.find("["): raw.rfind("]") + 1])
            except ValueError:
                data = []
            for d in data:
                try:
                    c = lote[int(d["n"]) - 1]
                    out[c.video_id] = {"adaptable": bool(d["adaptable"]), "vende_producto": bool(d.get("vende_producto", False)),
                                       "razon": str(d.get("razon", ""))}
                except (KeyError, ValueError, IndexError, TypeError):
                    continue
        return out


# ---------- analizador con el vocabulario de Andrés (J) ----------
def _rasgos_schema(vocab: dict[str, list[str]]) -> str:
    return "\n".join(f'    "{k}": "uno de {"|".join(v)}",' for k, v in vocab.items() if k != "fuente")


def normalizar_rasgos_andres(d: dict | None, vocab: dict[str, list[str]]) -> dict[str, Any]:
    """Rasgos con el vocabulario del vault; un valor fuera de la lista queda 'otro' + detalle."""
    if not isinstance(d, dict) or not d:
        return {}
    out: dict[str, Any] = {}
    for campo, opciones in vocab.items():
        if campo == "fuente":
            continue
        v = str(d.get(campo, "") or "").strip().lower()
        if v in opciones:
            out[campo] = v
        else:
            out.update(enum(campo, "otro", ("otro",), d.get(f"{campo}_detalle") or v))
    return out


class AnalizadorAndres(GeminiVideoAnalyzer):
    """Como GeminiVideoAnalyzer, pero los rasgos de contenido usan el vocabulario del vault de Andrés
    (hook_tipo, estructura, tono, enfoque, audiencia, cta_tipo, emotividad), no el de gimnasio."""

    def __init__(self, client, model: str, perfil: dict) -> None:
        super().__init__(client, model)
        self.vocab = perfil["vocabulario_rasgos"]

    def analyze(self, c: Candidate) -> VideoAnalysis:
        prompt = (
            "Analiza este video corto (YouTube Short): mira los cuadros Y escucha el audio. "
            "Separa siempre lo que se VE de lo que se OYE. Devuelve SOLO JSON con esta forma:\n"
            "{\n"
            '  "summary": "de qué trata (2-3 frases, español)",\n'
            '  "transcript": "transcripción de lo que se dice, si no hay voz cadena vacía",\n'
            '  "hook": "el gancho de los primeros 3 segundos",\n'
            '  "formato": {\n' + opciones_prompt(FORMATO) + "\n"
            '    "hay_persona_hablando": true|false,  // ¿alguien habla EN pantalla? Una voz en off NO cuenta\n'
            '    "musica_tipo": "género en pocas palabras o ninguna",\n'
            '    "cortes_por_10s": 0,\n'
            f'    "elementos_visuales_clave": ["cero o más de {"|".join(ELEMENTOS_VISUALES)}"],\n'
            '    "descripcion": "una frase: cómo se VE y cómo se OYE el video"\n'
            "  },\n"
            '  "rasgos": {  // el vocabulario de las notas del vault de Andrés Bilbao; usa EXACTAMENTE uno de los valores\n'
            + _rasgos_schema(self.vocab) + "\n"
            "  },\n"
            '  "beats": [{"timestamp": "0:00", "duracion_seg": 3, "lo_que_se_ve": "imagen exacta en pantalla", '
            '"lo_que_se_oye": "voz/música/efecto", "texto_en_pantalla": "overlay o vacío"}],\n'
            '  "on_screen_text": ["textos que aparecen en pantalla"],\n'
            '  "cta": "llamado a la acción final",\n'
            '  "why_it_worked": ["razón 1", "razón 2", "razón 3"]  // incluye lo VISUAL, no solo lo que se dice\n'
            "}"
        )
        raw = self.client.generate_from_youtube(self.model, c.url, prompt, json_mode=True)
        data = _load_json(raw)
        if not str(data.get("summary", "")).strip():
            raise ValueError(f"análisis vacío para {c.video_id}")
        return VideoAnalysis(
            summary=str(data.get("summary", "")), transcript=str(data.get("transcript", "")),
            hook=str(data.get("hook", "")), beats=list(data.get("beats", []) or []),
            on_screen_text=list(data.get("on_screen_text", []) or []), cta=str(data.get("cta", "")),
            why_it_worked=list(data.get("why_it_worked", []) or []),
            formato=normalizar_formato(data.get("formato")),
            rasgos=normalizar_rasgos_andres(data.get("rasgos"), self.vocab),
        )


# ---------- términos del mundo original (E) ----------
GENERICOS = {"pregunta", "preguntas", "respuesta", "respuestas", "regla", "reglas", "consejo", "consejos", "truco",
             "trucos", "error", "errores", "punto", "puntos", "dinero", "gente", "persona", "personas", "tiempo",
             "cosa", "cosas", "video", "tip", "tips", "frase", "frases", "pregunta clave", "numero", "uno", "dos",
             "tres", "cuatro", "cinco", "hombre", "mujer", "comunicacion", "comunicar", "hablar", "escuchar", "conversacion",
             "opinion", "comentarios", "argumento", "psicologia", "manipulacion", "persuasion", "influencia", "charla",
             "mensaje", "palabras", "voz", "discurso", "liderazgo", "habilidades de comunicacion", "tecnica", "tecnicas",
             "psicologia oscura", "estrategia", "estrategias", "ejemplo", "situacion", "empatia", "confianza"}


def _patron_termino(termino: str):
    """Regex que encuentra el término como palabra completa (sin tildes, minúsculas), con plural, género (o/a) y,
    para verbos largos en infinitivo, sus derivados ('financiar' -> financiado, financiamiento)."""
    palabras = norm(termino).split()
    if not palabras:
        return None
    *ini, ult = palabras
    if len(ult) >= 8 and ult.endswith(("ar", "er", "ir")):
        ult_re = re.escape(ult[:-2]) + r"\w*"
    elif len(ult) > 3 and ult[-1] in "oa":
        ult_re = re.escape(ult[:-1]) + r"[oa]s?"
    elif ult.endswith("s") and len(ult) > 3:
        ult_re = re.escape(ult[:-1]) + r"(?:e?s)?"
    else:
        ult_re = re.escape(ult) + r"(?:e?s)?"
    return re.compile(r"\b" + r"\s+".join([*(re.escape(p) for p in ini), ult_re]) + r"\b")


def terminos_presentes(texto: str, terminos: list[str]) -> list[str]:
    """Los términos prohibidos que aparecen en el texto (palabra completa, sin tildes ni mayúsculas)."""
    t = norm(texto)
    out = []
    for term in terminos:
        p = _patron_termino(term)
        if p and p.search(t):
            out.append(term)
    return out


def limpiar_terminos(terminos, permitidas: list[str], maximo: int = 10) -> list[str]:
    """Deja los términos concretos del mundo original: sin repetidos, sin palabras genéricas y sin las que son
    del mundo de Andrés (jefe, cliente, salario...), porque esas el guion SÍ puede usarlas."""
    ok_norm = {norm(p) for p in permitidas}
    out, vistos = [], set()
    for t in terminos or []:
        t = str(t).strip().lower()
        n = norm(t)
        if len(n) < 3 or len(n) > 40 or n in vistos or n in GENERICOS or n in ok_norm:
            continue
        vistos.add(n)
        out.append(t)
    return out[:maximo]


class ExtractorMolde:
    """E: una llamada por video. Saca (1) 5-10 términos concretos del mundo del original, YA en español, que el guion
    no puede usar, y (2) el MOLDE abstracto (gancho, estructura, por qué funcionó) sin las palabras de ese mundo."""

    def __init__(self, client, model: str, perfil: dict) -> None:
        self.client = client
        self.model = model
        self.perfil = perfil

    def extraer(self, c: Candidate, a: VideoAnalysis) -> dict[str, Any]:
        mundo = self.perfil["mundo_de_andres"]
        prompt = (
            "Vas a ayudar a TRANSPONER un Short viral (no traducirlo) al mundo de otra persona. Primero hay que separar "
            "el MOLDE (lo que se conserva) de las COSAS CONCRETAS del original (lo que NO se puede reutilizar).\n\n"
            f"TÍTULO: {c.title}\nRESUMEN: {a.summary}\nGANCHO: {a.hook}\n"
            f"TRANSCRIPCIÓN: {a.transcript[:2500]}\nTEXTO EN PANTALLA: {json.dumps(a.on_screen_text, ensure_ascii=False)}\n"
            f"POR QUÉ FUNCIONÓ: {json.dumps(a.why_it_worked, ensure_ascii=False)}\n\n"
            "Devuelve SOLO JSON:\n"
            "{\n"
            '  "terminos_originales": ["5 a 10 términos CONCRETOS del mundo del original (objetos, lugares, oficios, jerga, '
            'situaciones), ya traducidos al ESPAÑOL, en minúsculas, y los sinónimos latinos de lo más importante. '
            "Ejemplo para un video de comprar un carro: carro, coche, auto, concesionario, parte de pago, financiado, "
            'cuota inicial, vendedor de carros"],\n'
            '  "molde": {\n'
            '    "tipo_de_gancho": "p. ej. lista numerada negativa, pregunta, mito, promesa",\n'
            '    "forma_del_gancho": "plantilla del gancho con huecos [..] y SIN palabras del mundo original",\n'
            '    "estructura": "cómo está armado, en una frase",\n'
            '    "n_puntos": 5,\n'
            '    "patron_de_cada_punto": "qué hace cada punto, sin palabras del mundo original (p. ej. pregunta trampa + '
            'por qué te perjudica + qué responder en su lugar)",\n'
            '    "por_que_funciono": ["razón abstracta 1", "razón 2", "razón 3"]\n'
            "  }\n"
            "}\n\n"
            "REGLAS: los términos NO deben ser palabras genéricas de comunicación o negocios que sirven en cualquier mundo "
            f"({', '.join(mundo['palabras_permitidas'][:14])}, pregunta, respuesta, error, regla) ni palabras del tema "
            "en general (comunicación, hablar, escuchar, persuasión, psicología, argumento, mensaje). "
            "Solo lo que delata el escenario original. El molde NO puede mencionar ninguno de los términos.")
        data = _load_json(self.client.generate_text(self.model, prompt, json_mode=True))
        terminos = limpiar_terminos(data.get("terminos_originales"), mundo["palabras_permitidas"])
        molde = data.get("molde") if isinstance(data.get("molde"), dict) else {}
        if len(terminos) < 3 or not molde.get("forma_del_gancho"):
            raise ValueError(f"extracción incompleta para {c.video_id}: {len(terminos)} términos")
        molde["n_puntos"] = _a_int(molde.get("n_puntos"))
        return {"terminos_prohibidos": terminos, "molde": molde}


def _a_int(x) -> Optional[int]:
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return None


# ---------- chequeos en código ----------
def _palabras(t: str) -> list[str]:
    return re.findall(r"\w+", (t or "").lower())


def solape_con_original(script: Script, transcript: str, n: int = 5) -> float:
    """Fracción de los n-gramas (5 palabras) del guion que aparecen en la transcripción del original."""
    orig = _palabras(transcript)
    if len(orig) < n:
        return 0.0
    orig_g = {tuple(orig[i:i + n]) for i in range(len(orig) - n + 1)}
    textos = [script.hook, script.cta] + [b.get("lo_que_se_oye", "") for b in script.desarrollo if isinstance(b, dict)]
    mine = _palabras(" ".join(str(t) for t in textos))
    if len(mine) < n:
        return 0.0
    g = [tuple(mine[i:i + n]) for i in range(len(mine) - n + 1)]
    return sum(1 for x in g if x in orig_g) / len(g)


def duracion_beats(script: Script) -> int:
    total = 0
    for b in script.desarrollo:
        if isinstance(b, dict):
            try:
                total += int(float(b.get("duracion_seg") or 0))
            except (TypeError, ValueError):
                pass
    return total


def texto_del_guion(script: Script, extra: str = "") -> str:
    """Todo lo que el guion dice, muestra o indica (gancho, CTA, notas y cada campo de cada beat) más `extra`."""
    partes = [script.hook, script.cta, script.notas, extra]
    for b in script.desarrollo:
        if isinstance(b, dict):
            partes.extend(str(v) for v in b.values())
    return "\n".join(str(p) for p in partes if p)


class ContextoGuion:
    """Lo que el código revisa además de lo básico: términos prohibidos del original, ángulos de Andrés y
    marcadores rioplatenses. `extra` es texto del guion fuera de Script (p. ej. 'qué se conserva')."""

    def __init__(self, prohibidos=(), angulos=(), marcadores=(), extra: str = "") -> None:
        self.prohibidos = list(prohibidos)
        self.angulos = list(angulos)
        self.marcadores = list(marcadores)
        self.extra = extra


def _angulo_valido(valor: str, angulos: list[str]) -> bool:
    n = norm(valor)
    if n.startswith("otro"):
        return True
    raices = {w[:5] for a in angulos for w in norm(a).split() if len(w) >= 4}
    return any(r in n for r in raices)


MAX_SOLAPE = 0.12
DUR_MIN, DUR_MAX = 28, 65

# A3: el guion busca seguidores. Cierre = seguir o nada; nunca comentar una palabra ni vender un programa.
_CTA_SEGUIR_RE = re.compile(r"\bseg[uú]\w*|\bseguime|\bseguí", re.IGNORECASE)
_VENTA_RE = re.compile(
    r"\b(inscrib\w*|inscripci[oó]n\w*|cupos?|cohorte|preventa|aplic[aá]\s+(a|al|ya|ahora)\b|link en (la )?bio|"
    r"programa (de )?30x|inmersivo|fellowship|sales machine|ai for executives|compr[aá]\w*\s+(el|mi|nuestro)\s+(curso|programa))",
    re.IGNORECASE)


def cta_valido(cta: str) -> bool:
    """CTA permitido: vacío, o de seguir (sin pedir comentar ni vender)."""
    c = (cta or "").strip()
    return not c or (bool(_CTA_SEGUIR_RE.search(c)) and not cta_pide_comentar(c) and not _VENTA_RE.search(c))


def vende_en_el_guion(script: Script) -> list[str]:
    """Frases de venta de un programa/curso en el cierre, lo que se dice o el texto en pantalla."""
    textos = [script.cta] + [str(b.get(k, "")) for b in script.desarrollo if isinstance(b, dict)
                             for k in ("lo_que_se_oye", "texto_en_pantalla")]
    return sorted({m.group(0).lower() for t in textos for m in _VENTA_RE.finditer(t or "")})


def problemas_de_codigo(analysis: VideoAnalysis, script: Script, ctx: Optional[ContextoGuion] = None) -> list[str]:
    ctx = ctx or ContextoGuion()
    p = []
    presentes = terminos_presentes(texto_del_guion(script, ctx.extra), ctx.prohibidos)
    if presentes:
        p.append(f"El guion usa palabras del mundo del original: {', '.join(presentes)}. Eso es traducir, no transponer. "
                 "Cambia la situación entera al mundo de Andrés (negocios, jefe, reuniones, clientes, inversionistas, "
                 "salario) sin esas palabras.")
    if cta_pide_comentar(script.cta) or any(
            cta_pide_comentar(str(b.get("lo_que_se_oye", "")) + " " + str(b.get("texto_en_pantalla", "")))
            for b in script.desarrollo if isinstance(b, dict)):
        p.append("El CTA pide comentar una palabra. Andrés usa 'guardá este video y seguinos' o ningún CTA.")
    elif not cta_valido(script.cta):
        p.append("El cierre no es de seguir. Para ganar seguidores el CTA es 'guardá este video y seguinos' o va vacío.")
    venta = vende_en_el_guion(script)
    if venta:
        p.append(f"El guion vende un programa ({', '.join(venta)}). Esos videos rinden la mitad: quítalo.")
    if solape_con_original(script, analysis.transcript) > MAX_SOLAPE:
        p.append("El guion copia frases de la transcripción original. Usa palabras nuevas.")
    d = duracion_beats(script)
    if not DUR_MIN <= d <= DUR_MAX:
        p.append(f"Los beats suman {d} s. Debe quedar entre 30 y 60 s.")
    if cambia_formato_sin_explicar(analysis, script):
        o, n = analysis.formato, script.formato
        p.append(f"El original es {o.get('tipo_visual')} con audio {o.get('audio')} y tu guion es {n.get('tipo_visual')} "
                 f"con audio {n.get('audio')}: eso es un cambio de formato. En adaptacion_formato, 'cambia' NO puede ser "
                 "'nada' y 'por_que' debe explicar el cambio (por ejemplo, de dos roles a Andrés solo a cámara).")
    if ctx.angulos:
        sin = [str(i + 1) for i, b in enumerate(script.desarrollo)
               if isinstance(b, dict) and (not str(b.get("angulo", "")).strip() or not str(b.get("situacion", "")).strip()
                                           or not _angulo_valido(str(b.get("angulo", "")), ctx.angulos))]
        if sin:
            p.append(f"Los beats {', '.join(sin)} no dicen de qué ángulo de Andrés salen (campo 'angulo', uno de la lista "
                     "o 'otro: ...') o no traen una 'situacion' concreta de su mundo.")
    if ctx.marcadores:
        hay = [m for m in ctx.marcadores if re.search(rf"\b{re.escape(norm(m))}\b", norm(texto_del_guion(script)))]
        if hay:
            p.append(f"Usa palabras rioplatenses ({', '.join(hay)}). Andrés es caleño: voseo con tuteo, sin eso.")
    return p


# ---------- guionista que transpone (D) ----------
class ScriptWriterAndres:
    def __init__(self, client, model: str, perfil: dict) -> None:
        self.client = client
        self.model = model
        self.perfil = perfil
        self.extras: dict[str, dict] = {}   # video_id -> campos extra del guion

    def contexto(self, extraccion: dict, angulos: list[str]) -> ContextoGuion:
        return ContextoGuion(extraccion["terminos_prohibidos"], angulos,
                             self.perfil["voz"]["marcadores_rioplatenses_prohibidos"])

    def _prompt(self, analysis: VideoAnalysis, extraccion: dict, angulos: list[str], feedback: str) -> str:
        pf = self.perfil
        molde = extraccion["molde"]
        # El guionista NO ve la transcripción ni los beats del original: solo el molde, el formato y los rasgos.
        formato = {k: analysis.formato.get(k) for k in ("tipo_visual", "audio", "hay_persona_hablando", "ritmo_cortes",
                                                       "estilo_texto_pantalla", "descripcion")}
        return (
            f"Eres guionista de {pf['nombre']} ({pf['cuenta']}). {pf['quien_es']}\n"
            "Tu trabajo es TRANSPONER, NO TRADUCIR. Del Short viral de referencia conservas solo el MOLDE: el tipo de "
            "gancho, la estructura, el número de puntos (si le sirve a Andrés) y por qué funcionó. TODA la situación, los "
            "ejemplos, los personajes y los objetos salen del mundo de Andrés, no del original.\n\n"
            f"MUNDO DE ANDRÉS: {pf['mundo_de_andres']['descripcion']}\n"
            f"ÁNGULOS DE SU MEJOR CONTENIDO (cada beat sale de uno): {', '.join(angulos)}.\n\n"
            "MOLDE A CONSERVAR:\n" + json.dumps(molde, ensure_ascii=False) + "\n"
            f"FORMATO DEL ORIGINAL: {json.dumps(formato, ensure_ascii=False)}\n"
            f"RASGOS DEL ORIGINAL: {json.dumps(analysis.rasgos, ensure_ascii=False)}\n\n"
            "REGLAS:\n"
            f"1. PALABRAS PROHIBIDAS (son del mundo del original; si aparece una en cualquier parte, el guion se rechaza): "
            f"{', '.join(extraccion['terminos_prohibidos'])}.\n"
            "2. Cada beat trae 'angulo' (uno de la lista de ángulos, o 'otro: ...') y 'situacion': la escena concreta de su "
            "mundo (con quién habla y qué pasa), por ejemplo un jefe que te interrumpe en una reunión, un inversionista que "
            "pregunta tu valoración, un cliente que pide descuento, negociar tu salario.\n"
            "3. Ejemplo de transposición (otro caso, NO lo copies): original '3 cosas que nunca le dices a tu médico' -> "
            "'3 cosas que nunca le dices a tu jefe en una evaluación'. Mismo molde, otro mundo.\n"
            "4. Número de puntos: el del molde si cabe en 30-60 s; si no, entre 3 y 5.\n"
            "5. No copies frases del original. Frases nuevas, en el mundo de Andrés.\n"
            f"6. Voz de Andrés: {pf['voz']['tratamiento']} Rasgos: {'; '.join(pf['voz']['rasgos'])}. "
            "Ejemplos reales de cómo habla (solo para el tono, no los copies):\n- "
            + "\n- ".join(pf["ejemplos_de_voz"]) + "\n"
            f"7. Formato propio de Andrés: {pf['formato_propio']} Puede: {'; '.join(pf['puede_hacer'])}.\n"
            "8. Si el original usa otro formato (animación, varias personas, b-roll, voz en off), propón lo más cercano "
            "que Andrés pueda grabar solo a cámara con texto en pantalla, y explica en adaptacion_formato qué se "
            "mantiene, qué cambia y por qué. Si el formato original ya es un monólogo a cámara, 'cambia' es 'nada'.\n"
            f"9. NO inventes: {'; '.join(pf['no_inventar'])}. Si mencionas su experiencia, hazlo en general "
            "('en Rappi y en 30X he visto...') y sin cifras ni anécdotas concretas. Todo lo que dependa de un dato "
            "personal que no esté confirmado va en a_confirmar_por_andres.\n"
            "10. CTA: solo 'seguinos' (por ejemplo 'guardá este video y seguinos') o cadena vacía. NUNCA 'comenta X "
            "palabra', nunca vender un programa.\n"
            "11. Cada beat separa lo_que_se_ve de lo_que_se_oye, con texto_en_pantalla y duracion_seg. "
            "Los beats suman entre 30 y 60 segundos.\n"
            "12. 'que_se_conserva' describe el molde en abstracto, sin las palabras prohibidas.\n\n"
            + (f"UN EDITOR REVISÓ TU VERSIÓN ANTERIOR. CORRIGE ESTO:\n{feedback}\n\n" if feedback else "")
            + "Devuelve SOLO JSON:\n"
            "{\n"
            f'  "formato": {{"tipo_visual": "uno de {"|".join(FORMATO["tipo_visual"])}", '
            f'"hay_persona_hablando": true|false, "audio": "uno de {"|".join(FORMATO["audio"])}"}},\n'
            '  "adaptacion_formato": {"se_mantiene": "...", "cambia": "nada | qué cambia", "por_que": "..."},\n'
            '  "hook": "primeros 3 segundos, palabras de Andrés",\n'
            '  "desarrollo": [{"beat": "nombre", "angulo": "ángulo de la lista", "situacion": "escena concreta de su mundo", '
            '"duracion_seg": 5, "lo_que_se_ve": "...", "lo_que_se_oye": "texto exacto que dice Andrés", '
            '"texto_en_pantalla": "overlay o vacío"}],\n'
            '  "cta": "seguinos... o vacío",\n'
            '  "duracion_estimada_seg": 45,\n'
            '  "que_se_conserva": "qué conserva del molde: gancho, estructura, por qué funcionó",\n'
            '  "notas": "indicaciones de producción simples",\n'
            '  "a_confirmar_por_andres": ["datos personales o ejemplos que Andrés debe confirmar o cambiar"]\n'
            "}"
        )

    def write(self, c: Candidate, analysis: VideoAnalysis, extraccion: dict, angulos: list[str],
              feedback: str = "") -> tuple[Script, list[str]]:
        """Un guion y sus problemas de código pendientes ([] si está limpio). Reintenta hasta 2 veces dentro del
        mismo pedido si el código encuentra problemas; si persisten los devuelve para que el llamador decida."""
        ctx_base = self.contexto(extraccion, angulos)
        ultimo: Optional[Script] = None
        problemas: list[str] = []
        for _ in range(2):
            data = _load_json(self.client.generate_text(
                self.model, self._prompt(analysis, extraccion, angulos, feedback), json_mode=True))
            script = Script(
                hook=str(data.get("hook", "")),
                desarrollo=[b for b in (data.get("desarrollo") or []) if isinstance(b, dict)],
                cta=str(data.get("cta", "") or ""),
                duracion_estimada_seg=data.get("duracion_estimada_seg"),
                notas=str(data.get("notas", "")),
                formato=normalizar_formato_guion(data.get("formato")),
                adaptacion_formato=(data.get("adaptacion_formato")
                                    if isinstance(data.get("adaptacion_formato"), dict) else {}),
            )
            if not script.hook.strip() or not script.desarrollo:
                raise ValueError(f"guion incompleto para {c.video_id}")
            self.extras[c.video_id] = {
                "que_se_conserva": str(data.get("que_se_conserva", "")),
                "a_confirmar_por_andres": [str(x) for x in (data.get("a_confirmar_por_andres") or [])],
            }
            ultimo = script
            ctx = ContextoGuion(ctx_base.prohibidos, ctx_base.angulos, ctx_base.marcadores,
                                extra=self.extras[c.video_id]["que_se_conserva"])
            problemas = problemas_de_codigo(analysis, script, ctx)
            if not problemas:
                return script, []
            feedback = "\n".join(([feedback] if feedback else []) + problemas)
        assert ultimo is not None
        return ultimo, problemas


# ---------- juez de guion (F, G, K) ----------
def aplicar_topes(nota: Optional[int], es_traduccion: Optional[bool], problemas: list[str]) -> tuple[Optional[int], list[str]]:
    """Topes puestos por código sobre la nota del modelo. Devuelve (nota, motivos del tope)."""
    motivos = []
    if nota is None:
        return None, motivos
    if es_traduccion:
        if nota > TOPE_TRADUCCION:
            motivos.append(f"es_traduccion: tope {TOPE_TRADUCCION}")
        nota = min(nota, TOPE_TRADUCCION)
    if problemas:
        if nota > TOPE_PROBLEMA:
            motivos.append(f"problema de código: tope {TOPE_PROBLEMA}")
        nota = min(nota, TOPE_PROBLEMA)
    return nota, motivos


_RIOPLATENSE_RE = re.compile(r"[^.!?\n]*(rioplatense|argentin|porteñ|rioplat)[^.!?\n]*[.!?]?\s*", re.IGNORECASE)


def sin_rioplatense(comentario: str) -> str:
    """Quita del comentario del juez las frases que llaman rioplatense a Andrés (es caleño)."""
    return _RIOPLATENSE_RE.sub("", comentario or "").strip()


class ScriptJudgeAndres:
    def __init__(self, client, model_principal: str, model_respaldo: str, perfil: dict) -> None:
        self.client = client
        self.principal = model_principal
        self.respaldo = model_respaldo
        self.perfil = perfil
        self.fallbacks: list[str] = []      # motivos por los que se usó el respaldo

    def _generar(self, prompt: str) -> tuple[str, str, str]:
        """(texto, modelo usado, motivo del respaldo). G: prueba el modelo principal; si falla por cuota o por
        cualquier otro error, vuelve al lite y lo anota."""
        motivo = ""
        if self.principal and self.principal != self.respaldo:
            try:
                return self.client.generate_text(self.principal, prompt, json_mode=True), self.principal, ""
            except GeminiQuotaExhausted:
                motivo = f"cuota diaria agotada en {self.principal}"
            except Exception as e:  # noqa: BLE001
                motivo = f"{self.principal} falló: {str(e)[:80]}"
            self.fallbacks.append(motivo)
        return self.client.generate_text(self.respaldo, prompt, json_mode=True), self.respaldo, motivo

    def score(self, c: Candidate, analysis: VideoAnalysis, script: Script, extraccion: dict, angulos: list[str],
              extras: Optional[dict] = None) -> dict[str, Any]:
        """{nota 0-10 | None, es_traduccion, comentario, modelo, fallback, topes, problemas}."""
        pf = self.perfil
        referente = {"hook": analysis.hook, "summary": analysis.summary, "formato": analysis.formato,
                     "rasgos": analysis.rasgos, "why_it_worked": analysis.why_it_worked}
        prompt = (
            f"Evalúa este guion de Short para {pf['nombre']}. {pf['origen']} Puntúa 0-10 según: claridad; fidelidad al "
            "MOLDE del referente (tipo de gancho, estructura, por qué funcionó); que la situación sea del MUNDO DE ANDRÉS "
            f"({pf['mundo_de_andres']['descripcion']}) y salga de sus ángulos ({', '.join(angulos)}); fidelidad de "
            "formato (o cambio bien explicado en adaptacion_formato); voz de Andrés (voseo caleño con tuteo, coloquial, "
            "directo, sin sonar a texto traducido); que NO invente cifras, personas, anécdotas ni tomas que no pueda hacer "
            "solo a cámara; CTA para ganar seguidores ('guardá este video y seguinos') o ninguno, nunca 'comenta X' ni vender un "
            "programa o curso (esos videos rinden la mitad); y duración 30-60 s. Andrés es caleño: NO lo llames rioplatense ni "
            "argentino.\n\n"
            "DECIDE TAMBIÉN es_traduccion: true si el guion cuenta la MISMA escena del original (mismos personajes, mismo "
            "oficio u objetos, mismas preguntas o ejemplos) solo pasada a otro idioma o con palabras cambiadas; false si "
            "lleva la idea a otra escena del mundo de Andrés.\n\n"
            f"TRANSCRIPCIÓN DEL ORIGINAL (para que compares): {analysis.transcript[:1500]}\n"
            f"PALABRAS DEL MUNDO ORIGINAL (no deberían aparecer): {', '.join(extraccion['terminos_prohibidos'])}\n"
            f"RECETA QUE GANA: {'; '.join(pf['recetas_que_ganan']['lista'])}\n"
            f"REFERENTE: {json.dumps(referente, ensure_ascii=False)}\n"
            f"GUION: {json.dumps(script.to_dict(), ensure_ascii=False)}\n\n"
            'Devuelve SOLO JSON: {"score": 0-10, "es_traduccion": true|false, "comentario": "qué mejorar, concreto"}'
        )
        try:
            raw, modelo, fallback = self._generar(prompt)
            data = _load_json(raw)
            nota, comentario = int(data.get("score")), str(data.get("comentario", ""))
            es_trad = data.get("es_traduccion")
            es_trad = es_trad if isinstance(es_trad, bool) else str(es_trad).strip().lower() == "true"
        except GeminiQuotaExhausted:
            raise
        except Exception as e:  # noqa: BLE001
            return {"nota": None, "es_traduccion": None, "comentario": f"juez no disponible ({str(e)[:100]})",
                    "modelo": None, "fallback": "", "topes": [], "problemas": []}
        nota = max(0, min(10, nota))
        ctx = ContextoGuion(extraccion["terminos_prohibidos"], angulos, pf["voz"]["marcadores_rioplatenses_prohibidos"],
                            extra=(extras or {}).get("que_se_conserva", ""))
        problemas = problemas_de_codigo(analysis, script, ctx)
        if terminos_presentes(texto_del_guion(script, ctx.extra), extraccion["terminos_prohibidos"]):
            es_trad = True      # usa las palabras del original: por definición es traducción
        nota, topes = aplicar_topes(nota, es_trad, problemas)
        comentario = sin_rioplatense(comentario)
        if problemas:
            comentario = f"{' '.join(problemas)} {comentario}".strip()
        return {"nota": nota, "es_traduccion": es_trad, "comentario": comentario, "modelo": modelo,
                "fallback": fallback, "topes": topes, "problemas": problemas}
