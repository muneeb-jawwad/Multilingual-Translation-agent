"""Phone-number to language preference mapping backed by a JSON file."""

import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DATA_PATH = DATA_DIR / "user_languages.json"


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _load() -> dict[str, dict]:
    _ensure_data_dir()
    if DATA_PATH.exists():
        try:
            return json.loads(DATA_PATH.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save(data: dict[str, dict]) -> None:
    _ensure_data_dir()
    DATA_PATH.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get_language(phone: str) -> str | None:
    data = _load()
    entry = data.get(phone)
    if entry and entry.get("language"):
        return entry["language"]
    return None


def set_language(phone: str, language: str) -> None:
    data = _load()
    entry = data.setdefault(phone, {})
    entry["language"] = language
    entry["greeted"] = True
    _save(data)


def is_greeted(phone: str) -> bool:
    data = _load()
    entry = data.get(phone)
    return entry is not None and entry.get("greeted", False)


def mark_greeted(phone: str) -> None:
    data = _load()
    entry = data.setdefault(phone, {})
    entry["greeted"] = True
    _save(data)


def is_setup_done(phone: str) -> bool:
    return get_language(phone) is not None
