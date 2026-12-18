"""Conectores de IA para Zipeadito: Anthropic (API), Ollama (local) o un programa tuyo.

Proveedores:
  anthropic  usa el SDK oficial (pip install anthropic); la clave se guarda en el llavero del sistema
             (zipeadito ia --clave, o la pestaña IA de la interfaz) o se lee de ANTHROPIC_API_KEY
  ollama     modelo local, nada sale de tu compu (http://localhost:11434)
  comando    cualquier programa tuyo: recibe JSON por stdin y devuelve JSON por stdout
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.request

from zipeadito.ia import MODELOS_DEFECTO
from zipeadito_ia import claves  # noqa: E402  (re-exportado: zipeadito.ia.claves())

__version__ = "0.7.0"
PROVEEDORES = ("anthropic", "ollama", "comando")

INSTRUCCIONES = """Sos un asistente que ayuda a ordenar el disco de un estudiante/programador.
Recibís una lista de proyectos y carpetas con metadatos (ruta relativa, tipo, tamaño, días sin cambios,
tamaño de dependencias regenerables, extensiones más comunes y a veces el comienzo del README).
Para cada elemento devolvé una recomendación. Respondé SOLO con JSON válido, sin texto extra, con esta forma:
{"items": [{"ruta": "...", "categoria": "facultad|trabajo|personal|aprendizaje|otro",
  "descripcion": "qué parece ser, en pocas palabras",
  "accion": "mantener|limpiar_dependencias|comprimir|subir_a_drive|revisar",
  "motivo": "una frase", "carpeta_sugerida": "ruta relativa donde quedaría mejor ordenado, o vacío"}],
 "grupos": [{"nombre": "...", "rutas": ["..."], "motivo": "por qué van juntos (nombres o contenido parecido, posibles duplicados)"}]}
Escribí en español. No inventes datos que no estén en la entrada."""


def instrucciones() -> str:
    """Las instrucciones, pidiendo las descripciones y motivos en el idioma de la interfaz."""
    from zipeadito import idiomas
    if idiomas.ACTUAL == "en":
        return INSTRUCCIONES.replace(
            "Escribí en español.",
            "Escribí descripcion, motivo y nombre en inglés (Write them in English); las claves del JSON y los "
            "valores de categoria y accion quedan exactamente como están.")
    return INSTRUCCIONES



def _json_de(texto: str) -> dict:
    texto = texto.strip()
    if texto.startswith("```"):
        texto = texto.split("\n", 1)[1].rsplit("```", 1)[0]
    inicio, fin = texto.find("{"), texto.rfind("}")
    return json.loads(texto[inicio:fin + 1])


def _cliente_anthropic():
    try:
        import anthropic
    except ImportError as e:
        raise RuntimeError("falta el SDK: instalalo desde la pestaña Dependencias o con `zipeadito dependencias --instalar`") from e
    clave = claves.leer("anthropic")
    return anthropic.Anthropic(api_key=clave) if clave else anthropic.Anthropic()


def _anthropic(datos: list[dict], modelo: str) -> dict:
    client = _cliente_anthropic()
    resp = client.beta.messages.create(
        model=modelo,
        max_tokens=16000,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        system=instrucciones(),
        messages=[{"role": "user", "content": json.dumps(datos, ensure_ascii=False)}],
    )
    if resp.stop_reason == "refusal":
        raise RuntimeError("el modelo no quiso responder esta consulta")
    texto = "".join(b.text for b in resp.content if b.type == "text")
    return _json_de(texto)


def _ollama(datos: list[dict], modelo: str, url: str) -> dict:
    cuerpo = json.dumps({"model": modelo, "stream": False, "format": "json", "messages": [
        {"role": "system", "content": instrucciones()},
        {"role": "user", "content": json.dumps(datos, ensure_ascii=False)}]}).encode()
    req = urllib.request.Request(url.rstrip("/") + "/api/chat", data=cuerpo,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return _json_de(json.load(r)["message"]["content"])


def _comando(datos: list[dict], comando: str) -> dict:
    r = subprocess.run(comando, shell=True, input=json.dumps(
        {"instrucciones": instrucciones(), "items": datos}, ensure_ascii=False),
        capture_output=True, text=True, timeout=900)
    if r.returncode != 0:
        raise RuntimeError(f"el comando falló: {r.stderr.strip()[-300:]}")
    return _json_de(r.stdout)


def clasificar(datos: list[dict], cfg: dict) -> dict:
    proveedor = cfg.get("proveedor", "ninguno")
    modelo = cfg.get("modelo") or MODELOS_DEFECTO.get(proveedor, "")
    resultado = {"items": [], "grupos": []}
    for i in range(0, len(datos), 100):
        lote = datos[i:i + 100]
        if proveedor == "anthropic":
            r = _anthropic(lote, modelo)
        elif proveedor == "ollama":
            r = _ollama(lote, modelo, cfg.get("url_ollama", "http://localhost:11434"))
        elif proveedor == "comando":
            r = _comando(lote, cfg["comando"])
        else:
            raise RuntimeError("la IA está apagada: elegí un proveedor en [ia] de la configuración "
                               "o con --proveedor anthropic|ollama|comando")
        resultado["items"] += r.get("items", [])
        resultado["grupos"] += r.get("grupos", [])
    return resultado


def probar(cfg: dict) -> tuple[bool, str]:
    """Prueba la conexión sin mandar datos tuyos. Devuelve (ok, mensaje para mostrar)."""
    proveedor = cfg.get("proveedor", "ninguno")
    modelo = cfg.get("modelo") or MODELOS_DEFECTO.get(proveedor, "")
    try:
        if proveedor == "anthropic":
            import anthropic
            client = _cliente_anthropic()
            try:
                m = client.models.retrieve(modelo)
            except anthropic.AuthenticationError:
                return False, "La clave no es válida (o fue revocada)."
            except anthropic.NotFoundError:
                return False, f"La clave funciona, pero no existe el modelo «{modelo}»."
            return True, f"Conectado. Modelo disponible: {getattr(m, 'display_name', None) or m.id}."
        if proveedor == "ollama":
            url = cfg.get("url_ollama") or "http://localhost:11434"
            with urllib.request.urlopen(url.rstrip("/") + "/api/tags", timeout=10) as r:
                nombres = [x.get("name", "") for x in json.load(r).get("models", [])]
            if not any(n == modelo or n.split(":")[0] == modelo for n in nombres):
                return False, (f"Ollama responde, pero no tiene «{modelo}». Bajalo con: ollama pull {modelo}"
                               + (f" (tenés: {', '.join(nombres[:8])})" if nombres else ""))
            return True, f"Ollama responde y tiene «{modelo}». Nada sale de tu compu."
        if proveedor == "comando":
            cmd = (cfg.get("comando") or "").strip()
            if not cmd:
                return False, "Falta el comando."
            import shlex
            prog = shlex.split(cmd, posix=os.name != "nt")[0]
            if not (os.path.isfile(prog) or shutil.which(prog)):
                return False, f"No encuentro el programa «{prog}»."
            return True, "El programa existe. Se va a llamar con los datos en JSON por la entrada estándar."
        return False, "La IA está apagada."
    except RuntimeError as e:
        return False, str(e)
    except (OSError, ValueError) as e:
        return False, f"No pude conectar: {e}"
    except Exception as e:  # errores de red del SDK, etc.
        return False, f"No pude conectar: {type(e).__name__}: {e}"
