<div align="center">

**English** · [Español](README.es.md)

# Zipeadito

**Win back gigabytes of disk space without losing a single project.**

Finds forgotten `node_modules`, `.venv` and `target` folders, compresses what you don't use
and uploads it to Google Drive. All from a retro window that asks before touching anything.

![No Python needed, or Python 3.12+](https://img.shields.io/badge/Python-optional-3776AB?logo=python&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-ready-1E7B34)
![Windows](https://img.shields.io/badge/Windows-10%20%2F%2011-2B4C9B)
![macOS](https://img.shields.io/badge/macOS-supported-555555)
![Version](https://img.shields.io/badge/version-0.7.0-A35F00)
![MIT license](https://img.shields.io/badge/license-MIT-1E7B34)

![Zipeadito in action](docs/demo.gif)

</div>

## The problem

Your disk is at 80% and you don't know why. You open your old coursework folder and every
assignment carries 300 MB of `node_modules` you haven't touched in a year. Compressing the
whole disk doesn't help, and deleting by hand is scary: what if you need it later?

**Zipeadito cleans up for you, project by project, and never deletes anything without
asking.**

## What it does

| | |
|---|---|
| 🔍 **Analyze** | Tells you in one number how much you can free and where it comes from, without changing anything. |
| 🧹 **Free up** | Deletes dependencies and builds that one command recreates (`npm install`, `pip install`…). Over 40 kinds: Node, Python, Rust, Java, .NET, Flutter, PHP and more. |
| 📦 **Compress** | Each project into its own archive, in the best format for its content. It checks the archive is complete before offering to delete the original. |
| ☁️ **Upload to Drive** | Through rclone, without duplicating what is already there. Restores it to its original place in one click. |
| 🗂️ **Organize** | Groups similar folders (`TP1`, `TP2`, `tp-final` → `TP/`) or by project type. Shows you the plan first and can be undone. |
| 🧰 **Clean the system** | On Arch: orphaned packages and the heaviest ones, caches (pacman, shaders, browsers, JetBrains, wine, Hugging Face models) and coredumps. Always shows what will go before removing it. |
| 🧭 **Explore the disk** | Walk folder by folder, see what weighs most and delete what you pick, in the terminal or the window. |
| 🖼️ **Shrink media** | Photos, videos and audio, only when you ask. |
| 🔔 **Warns you** | A notification when the disk passes your limit (80% by default), and an offer to compress what you don't use, asking first. |
| 🤖 **Optional AI** | Local Ollama, the Anthropic API or your own program, to classify and reorganize by topic. Everything works the same without AI. |

## Built not to lose anything

- **Dry-run mode is on by default**: you see what would happen before it happens.
- **Asks before deleting**, always, and the default button is the one that changes nothing.
- **Verifies every archive** before offering to delete the original folder.
- **Warns about unpushed git work** (uncommitted changes, unpushed commits).
- **Saves your package versions** when a project has no lockfile.
- **Stays out of system folders** and settings that hold credentials (such as `~/.gradle`), and
  of anything inside them (`~/.ssh`, `~/.gnupg`), and asks for an extra confirmation on delicate
  folders.
- **Keeps a history** of what it deleted or moved (date, path, size and destination):
  `zipeadito history`.
- **Honest about space**: what goes to the trash is reported as "moved to the trash", not "freed".
- **Trash first**: whatever goes to the trash can be restored from your file manager
  (on a Mac, with "Put Back").
- **Pause is not cancel**: stop a long job whenever you want and resume where it left off.

## Installation

### The app, no Python required

Download the file for your system from the
[releases](https://github.com/Facundo-Gauna/Zipeadito/releases) page, unzip it and open it:

| System | File |
|---|---|
| Windows 10 / 11 | `Zipeadito-windows.zip` → `Zipeadito.exe` (plus `zipeadito-cli.exe` for the terminal) |
| Mac with Apple Silicon (M1, M2…) | `Zipeadito-mac-apple-silicon.zip` → `Zipeadito.app` |
| Mac with Intel | `Zipeadito-mac-intel.zip` → `Zipeadito.app` |
| Linux | `Zipeadito-linux.tar.gz` → `zipeadito` |

The app isn't signed yet, so the first time your system warns you:

- **Windows**: on "Windows protected your PC", click **More info → Run anyway**.
- **macOS**: if it says it can't verify the developer, go to **System Settings → Privacy &
  Security** and click **Open Anyway**.

The app bundles everything Python-related (the window, AI, Pillow and the keyring). External
programs such as 7-Zip, rclone or ffmpeg can be installed from the **Programs** page, just like
in the Python version.

The app works from the terminal too: on Windows with `zipeadito-cli.exe`, and on Mac and Linux
with the same program plus a command (details in the [guide](docs/GUIA.md)).

### With Python

You need **Python 3.12 or newer** (with 3.14 it can create `.tar.zst` archives with nothing extra installed).

```bash
git clone https://github.com/Facundo-Gauna/Zipeadito.git
cd Zipeadito
python instalar.py
```

- **Windows**: double-click **"Instalar en Windows.bat"**.
- **macOS**: double-click **"Instalar en Mac.command"**.
- **Arch Linux**: first run `sudo pacman -S --needed python tk`.

The installer asks which parts you want, shows each command before running it and, at the end,
offers to install whatever is missing (7-Zip, rclone, zstd…) with your system's package manager:
pacman, apt, winget or Homebrew.

If the window (GUI) install failed, run `python instalar.py` again and it fixes it. Or by hand:

```bash
pipx inject --force --include-apps --pip-args=--no-deps zipeadito <repo>/paquetes/zipeadito-gui
```

## Use it

```bash
zipeadito-gui                          # opens the window
```

Or from the terminal:

```bash
zipeadito wizard ~/Projects --dry-run  # the full assistant, preview only
zipeadito clean ~/Projects             # delete dependencies of projects you don't use
zipeadito compress ~/Projects --delete-original --upload
zipeadito restore TP1                  # bring it back where it was
```

The window and the terminal do the same things and ask the same questions. English is the
default language, for the commands and options too (`scan`, `clean`, `compress`, `upload`,
`restore`, `organize`, `undo`, `watch`, `explore`, `packages`, `history`, `--dry-run`…); Spanish
can be chosen in **Settings** or with `zipeadito --language es`. The old Spanish command names
(`escanear`, `limpiar`, `--simular`…) still work as aliases. `zipeadito --help` lists everything.

## Screenshots

| | |
|---|---|
| ![Analyze: how much you can free](docs/capturas/1-analizar.png) | ![Free up: dependencies of unused projects](docs/capturas/2-liberar.png) |
| ![Compress: one archive per project](docs/capturas/3-comprimir.png) | ![It always asks before deleting](docs/capturas/6-pregunta-antes-de-borrar.png) |

The look is a custom theme inspired by the classic Mac OS "Platinum", built on Tkinter so it
looks the same on Linux, Windows and macOS.

## More information

The [full guide](docs/GUIA.md) (in Spanish, with English command names) explains every command, how it decides a project is
inactive, how it picks the format, what it guarantees before deleting, Drive, AI and the
settings file.

> It used to be called "compresor". If you already used it, the first time you open Zipeadito it
> copies your settings and the list of what you compressed, and keeps reading the AI key you saved.

## Status

Version 0.7.0. The automated tests pass on Linux with Python 3.12, 3.13 and 3.14, including the
graphical interface, and the Linux app without Python was built and tested. The repository ships
ready-to-use GitHub Actions workflows that run the tests on Windows and macOS and build their
apps ([how to turn them on](ci/LEEME.md)). Until they run there, the system-specific parts on
those platforms (trash, notifications, keyring, pause) were tested by simulating the system,
not on a real machine. If something fails, Zipeadito shows the error without deleting anything,
and reports are welcome in [Issues](https://github.com/Facundo-Gauna/Zipeadito/issues).

```bash
python -m unittest discover -s tests -v   # run the tests
```

## License

[MIT](LICENSE). You're free to use, change and share it.
