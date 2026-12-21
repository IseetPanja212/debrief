"""RAID Log Builder batch app for Windows: drag a folder of meeting notes onto it, or
double-click and pick one. Uses LM Studio (or Ollama) on this computer and writes
"RAID log.xlsx" into the folder."""
import os
import subprocess
import sys
import urllib.error
from pathlib import Path

import raid_batch as rb

SERVERS = [("LM Studio", "http://localhost:1234/v1"), ("Ollama", "http://localhost:11434/v1")]


def pick_folder() -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        folder = filedialog.askdirectory(title="Choose the folder with your meeting notes (.txt, .md or .docx)")
        root.destroy()
        return folder
    except Exception:
        return ""


def open_path(p: Path) -> None:
    if os.environ.get("NO_OPEN"):
        return
    try:
        if sys.platform == "win32":
            os.startfile(p)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(p)])
    except OSError:
        pass


def pause() -> None:
    if not os.environ.get("NO_PAUSE"):
        input("\nPress Enter to close.")


def find_server(servers=SERVERS):
    """First server that answers and has a chat model loaded: (name, url, model) or a reason it failed."""
    reason = "not running"
    for name, url in servers:
        try:
            models = rb.list_models(url)
        except (urllib.error.URLError, OSError, ValueError):
            continue
        if models:
            return (name, url, models[0]), None
        reason = f"{name} is running but no chat model is loaded"
    return None, reason


def main(argv: list[str], servers=SERVERS) -> int:
    print("RAID Log Builder: turn a folder of meeting notes into one RAID log\n")
    inputs = argv or [pick_folder()]
    inputs = [i for i in inputs if i]
    if not inputs:
        print("No folder chosen. Drag a folder of notes onto this app, or double-click it and pick one.")
        pause()
        return 1
    found, reason = find_server(servers)
    if not found:
        if reason == "not running":
            print("Couldn't find LM Studio or Ollama on this computer.")
            print("In LM Studio: load a chat model, open the Developer tab and switch the server on. Then run this again.")
        else:
            print(f"{reason}. Load one and run this again.")
        pause()
        return 1
    name, url, model = found
    first = Path(inputs[0])
    out_dir = first if first.is_dir() else first.parent
    out = out_dir / "RAID log.xlsx"
    if out.exists():
        try:
            out.open("a").close()
        except PermissionError:
            out = out_dir / "RAID log (new).xlsx"  # the old one is open in Excel
    print(f"Using {model} in {name}.\n")
    code = rb.main([*inputs, "--url", url, "--model", model, "--out", str(out)])
    if code == 0:
        open_path(out)
    pause()
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
