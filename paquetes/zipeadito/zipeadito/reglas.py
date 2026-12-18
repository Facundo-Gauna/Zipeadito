"""Qué se considera proyecto, dependencia regenerable o archivo ya comprimido."""
from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass

# Archivos o carpetas que marcan la raíz de un proyecto.
MARCADORES_PROYECTO = {
    ".git": "git", "package.json": "node", "pyproject.toml": "python",
    "requirements.txt": "python", "setup.py": "python", "Pipfile": "python",
    "environment.yml": "python", "Cargo.toml": "rust", "go.mod": "go",
    "pom.xml": "java", "build.gradle": "java", "build.gradle.kts": "java",
    "composer.json": "php", "Gemfile": "ruby", "pubspec.yaml": "dart",
    "CMakeLists.txt": "c/c++", "Makefile": "make", "mix.exs": "elixir",
    "deno.json": "deno", "angular.json": "node", "*.sln": ".net",
    "*.csproj": ".net", "*.ipynb": "notebook", "*.Rproj": "r",
}


@dataclass(frozen=True)
class Regla:
    nombre: str              # nombre (o patrón) de la carpeta
    tipo: str                # dependencias | cache | build
    requiere: tuple = ()     # archivos hermanos que la confirman (vacío = siempre)
    contiene: tuple = ()     # archivos que debe tener dentro (vacío = no se mira)
    regenerar: str = ""      # cómo volver a crearla
    aviso: str = ""          # algo a tener en cuenta antes de borrarla


REGLAS = [
    # JavaScript / TypeScript
    Regla("node_modules", "dependencias", ("package.json",), regenerar="npm install / pnpm install / yarn"),
    Regla("bower_components", "dependencias", ("bower.json",), regenerar="bower install"),
    Regla(".next", "build", ("package.json",), regenerar="next build"),
    Regla(".nuxt", "build", ("package.json",), regenerar="nuxt build"),
    Regla(".svelte-kit", "build", ("package.json",), regenerar="vite build"),
    Regla(".parcel-cache", "cache", ("package.json",), regenerar="se recrea sola"),
    Regla(".turbo", "cache", ("package.json", "turbo.json"), regenerar="se recrea sola"),
    Regla(".angular", "cache", ("angular.json",), regenerar="se recrea sola"),
    Regla(".expo", "cache", ("package.json",), regenerar="se recrea sola"),
    Regla(".vite", "cache", ("package.json",), regenerar="se recrea sola"),
    Regla("dist", "build", ("package.json",), regenerar="npm run build",
          aviso="si el proyecto ya no compila, esto puede ser lo único que quedó armado"),
    Regla("coverage", "build", ("package.json",), regenerar="npm test -- --coverage"),
    # Python
    Regla(".venv", "dependencias", contiene=("pyvenv.cfg",), regenerar="python -m venv .venv && pip install -r requirements.txt"),
    Regla("venv", "dependencias", contiene=("pyvenv.cfg",), regenerar="python -m venv venv && pip install -r requirements.txt"),
    Regla("env", "dependencias", contiene=("pyvenv.cfg",), regenerar="python -m venv env && pip install ..."),
    Regla("__pycache__", "cache", regenerar="se recrea sola"),
    Regla(".pytest_cache", "cache", regenerar="se recrea sola"),
    Regla(".mypy_cache", "cache", regenerar="se recrea sola"),
    Regla(".ruff_cache", "cache", regenerar="se recrea sola"),
    Regla(".tox", "dependencias", ("tox.ini", "pyproject.toml", "setup.cfg"), regenerar="tox"),
    Regla(".nox", "dependencias", ("noxfile.py",), regenerar="nox"),
    Regla(".ipynb_checkpoints", "cache", regenerar="se recrea sola"),
    Regla("*.egg-info", "build", regenerar="pip install -e ."),
    # Rust / Java / Kotlin / Gradle
    Regla("target", "build", ("Cargo.toml",), regenerar="cargo build"),
    Regla("target", "build", ("pom.xml",), regenerar="mvn package"),
    Regla(".gradle", "cache", ("build.gradle", "build.gradle.kts", "settings.gradle", "settings.gradle.kts"),
          regenerar="gradle build"),
    Regla("build", "build", ("build.gradle",), regenerar="gradle build"),
    Regla("build", "build", ("build.gradle.kts",), regenerar="gradle build"),
    # C / C++
    Regla("cmake-build-*", "build", ("CMakeLists.txt",), regenerar="cmake --build"),
    Regla("build", "build", ("CMakeLists.txt",), regenerar="cmake -B build && cmake --build build"),
    # .NET
    Regla("bin", "build", ("*.csproj",), regenerar="dotnet build",
          aviso="revisá que no haya programas armados que quieras conservar"),
    Regla("obj", "build", ("*.csproj",), regenerar="dotnet restore"),
    # Otros lenguajes
    Regla("vendor", "dependencias", ("composer.json",), regenerar="composer install"),
    Regla(".dart_tool", "cache", ("pubspec.yaml",), regenerar="flutter pub get"),
    Regla("build", "build", ("pubspec.yaml",), regenerar="flutter build"),
    Regla("_build", "build", ("mix.exs",), regenerar="mix compile"),
    Regla("deps", "dependencias", ("mix.exs",), regenerar="mix deps.get"),
    Regla(".stack-work", "build", ("stack.yaml",), regenerar="stack build"),
    Regla("zig-cache", "cache", ("build.zig",), regenerar="se recrea sola"),
    Regla(".zig-cache", "cache", ("build.zig",), regenerar="se recrea sola"),
    Regla("elm-stuff", "dependencias", ("elm.json",), regenerar="elm make"),
    Regla(".terraform", "dependencias", ("*.tf",), regenerar="terraform init"),
    Regla("Pods", "dependencias", ("Podfile",), regenerar="pod install"),
]

# Nunca se entra a estas carpetas al escanear.
IGNORAR_SIEMPRE = {".git", ".hg", ".svn", ".Trash", ".Trash-*", "$RECYCLE.BIN", "System Volume Information",
                   "lost+found", "proc", "sys", "dev", "run"}

# Extensiones cuyo contenido ya está comprimido: comprimirlas otra vez casi no ahorra nada.
YA_COMPRIMIDO = {
    ".jpg", ".jpeg", ".png", ".gif", ".webp", ".avif", ".heic", ".heif", ".jxl",
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".m4v", ".wmv", ".flv",
    ".mp3", ".m4a", ".aac", ".ogg", ".opus", ".flac", ".wma",
    ".zip", ".7z", ".rar", ".gz", ".tgz", ".xz", ".bz2", ".zst", ".lz4", ".jar",
    ".apk", ".aab", ".whl", ".deb", ".rpm", ".pkg.tar.zst", ".iso", ".dmg",
    ".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp", ".epub", ".pdf",
}

IMAGENES = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
VIDEOS = {".mp4", ".mkv", ".mov", ".avi", ".m4v", ".wmv", ".flv", ".webm", ".mpg", ".mpeg"}
AUDIO_SIN_COMPRIMIR = {".wav", ".aiff", ".aif"}


def ignorar(nombre: str) -> bool:
    return any(coincide(nombre, p) for p in IGNORAR_SIEMPRE)


# Nombres que siempre son dependencias o cachés de herramientas, aunque no se puedan borrar sin más
# (por ejemplo el node_modules global de npm). No se buscan duplicados ni se achican fotos adentro.
SIEMPRE_DEPENDENCIA = {"node_modules", "bower_components", "site-packages", "__pycache__", ".venv", ".gradle",
                       ".m2", ".cargo", ".rustup", ".npm", ".pnpm-store", ".yarn", ".nuget"}


def no_entrar(nombre: str, padre: str, hermanos: set[str]) -> bool:
    """Para duplicados y fotos: carpetas de dependencias, confirmadas o no."""
    return nombre in SIEMPRE_DEPENDENCIA or regla_para(nombre, padre, hermanos) is not None


def coincide(nombre: str, patron: str) -> bool:
    return fnmatch.fnmatchcase(nombre, patron) if any(c in patron for c in "*?[") else nombre == patron


def _hay_hermano(hermanos: set[str], patron: str) -> bool:
    return any(coincide(h, patron) for h in hermanos)


def regla_para(nombre: str, padre: str, hermanos: set[str]) -> Regla | None:
    """Devuelve la regla que aplica a la carpeta `nombre` dentro de `padre`, o None."""
    for r in REGLAS:
        if not coincide(nombre, r.nombre):
            continue
        if r.requiere and not any(_hay_hermano(hermanos, req) for req in r.requiere):
            continue
        if r.contiene and not all(os.path.exists(os.path.join(padre, nombre, c)) for c in r.contiene):
            continue
        return r
    return None


def tipos_de_proyecto(entradas: set[str]) -> list[str]:
    tipos = []
    for patron, tipo in MARCADORES_PROYECTO.items():
        if _hay_hermano(entradas, patron) and tipo not in tipos:
            tipos.append(tipo)
    return tipos


def extension(nombre: str) -> str:
    n = nombre.lower()
    if n.endswith(".pkg.tar.zst"):
        return ".pkg.tar.zst"
    if n.endswith((".tar.gz", ".tar.xz", ".tar.zst", ".tar.bz2")):
        return n[n.rfind(".tar."):]
    return os.path.splitext(n)[1]


def ya_comprimido(nombre: str) -> bool:
    ext = extension(nombre)
    return ext in YA_COMPRIMIDO or ext.startswith(".tar.")
