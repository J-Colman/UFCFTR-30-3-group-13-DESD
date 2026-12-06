"""Readable, colour-coded terminal output for the VS Code terminal."""
import datetime
import os
import sys
import threading

_lock = threading.Lock()
COLOUR = sys.stdout.isatty() or os.environ.get("TERM_PROGRAM") == "vscode" or os.environ.get("FORCE_COLOR")
C = {"grey": "90", "red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36", "bold": "1"}


def paint(text: str, colour: str) -> str:
    return f"\033[{C[colour]}m{text}\033[0m" if COLOUR else text


def now() -> str:
    return datetime.datetime.now().strftime("%H:%M:%S")


def line(flow: str, instance: str, icon: str, step: str, detail: str = "", colour: str = "cyan") -> None:
    """One event = one line:  time  flow  #instance  icon step  detail"""
    tag = paint(f"{flow:<4}", "magenta")
    inst = paint(f"#{str(instance)[-6:]}", "grey")
    with _lock:
        print(f"{paint(now(), 'grey')}  {tag} {inst}  {icon} {paint(f'{step:<28}', colour)} {detail}", flush=True)


def banner(text: str) -> None:
    with _lock:
        print(paint(text, "bold"), flush=True)


def info(text: str, colour: str = "grey") -> None:
    with _lock:
        print(paint(text, colour), flush=True)
