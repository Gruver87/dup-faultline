# Honesty Console — how to use

**Never PASS. Not soak. localhost only.** Live copy: tab **Инструкция** in `faultline ui` → http://127.0.0.1:8797/

| Русский | English |
|---------|---------|
| ![пульт RU](console/console-ru.png) | ![console EN](console/console-en.png) |

```powershell
faultline ui
# or: faultline-ui --no-browser
```

## Order

1. Pick a project: **Open…**, a chip, or GitHub URL → **Clone to temp** (path must be visible).
2. **Scan** — inventory. No scenario → **Init .faultline** (writes files).
3. **Demo** (fixtures) or **Run suite** (scenario / checkboxes). **Stop** terminates the child suite process (partial files may remain).
4. Tiles: SILENT_GREEN / FAIL_CLOSED / UNVERIFIABLE. Then Monitor, Portrait, Diagnose.
5. **Scratch** — leftover map. Two wipe buttons. Does not delete `D:\DUP_Projects`.

Green in this UI is **FAIL_CLOSED**, not PASS. Matrix / explain / monitor language is **RU or EN** even if chrome is ES/PT/DE.

Scratch details: [SCRATCH.md](SCRATCH.md).
