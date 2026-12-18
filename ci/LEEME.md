# Pruebas y apps automáticas (GitHub Actions)

Acá hay dos flujos de GitHub Actions listos para usar. Están en `ci/` y no en
`.github/workflows/` porque GitHub solo deja agregar flujos a quien tiene permiso de
«workflow» sobre el repo: hay que moverlos una vez a mano.

| Archivo | Qué hace | Cuándo corre |
|---|---|---|
| `pruebas.yml` | Revisa el código con ruff, controla que la versión coincida en todos lados y corre todas las pruebas en Linux, Windows y macOS con Python 3.12, 3.13 y 3.14 (en Linux también mide la cobertura: falla si baja del 70%) | En cada push a `main` y en cada pull request |
| `compilar.yml` | Arma la app sin Python: `Zipeadito.exe` (Windows), `Zipeadito.app` (Mac Apple Silicon e Intel) y `zipeadito` (Linux), y prueba que arranque | A mano, o al subir una etiqueta `v0.6.0`, `v0.7.0`... |

## Activarlos (una sola vez)

**Desde la web de GitHub**

1. En el repo, **Add file → Create new file**.
2. Como nombre escribí `.github/workflows/pruebas.yml` (las barras crean las carpetas).
3. Pegá el contenido de `ci/pruebas.yml` y tocá **Commit changes**.
4. Repetí con `.github/workflows/compilar.yml` y el contenido de `ci/compilar.yml`.

**Desde la terminal**

```
mkdir -p .github/workflows
git mv ci/pruebas.yml ci/compilar.yml .github/workflows/
git commit -m "Activar GitHub Actions"
git push
```

Después, en la pestaña **Actions** del repo se ven los resultados. Las pruebas arrancan solas
con ese mismo push.

## Armar las apps para un release

- **Con una etiqueta:** creá el release `v0.7.0` en GitHub (o subí la etiqueta con
  `git tag v0.7.0 && git push origin v0.7.0`). El flujo arma las apps y las sube a ese release.
  Si el release todavía no existe, lo crea como borrador para que lo revises y publiques.
- **A mano:** Actions → **Apps sin Python** → **Run workflow**. Las apps quedan para bajar
  en la página de esa corrida, en «Artifacts».

## Armarla en tu compu

```
pip install pyinstaller Pillow keyring anthropic Send2Trash
pyinstaller --noconfirm empaquetar/zipeadito.spec
```

Queda en `dist/`. Solo arma la app del sistema donde lo corrés (para Windows, en Windows).
