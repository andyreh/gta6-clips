"""Verschlüsselte Ablage von OAuth-Tokens in data/tokens/ (Schlüssel liegt daneben, beides gitignored)."""

from __future__ import annotations

import json
import os
from pathlib import Path

from cryptography.fernet import Fernet

from clips.core.config import Config


def _dir(cfg: Config) -> Path:
    d = cfg.data_path / "tokens"
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)
    return d


def _fernet(cfg: Config) -> Fernet:
    key_file = _dir(cfg) / "secret.key"
    if not key_file.exists():
        key_file.write_bytes(Fernet.generate_key())
        os.chmod(key_file, 0o600)
    return Fernet(key_file.read_bytes())


def save(cfg: Config, ref: str, data: dict) -> str:
    path = _dir(cfg) / f"{ref}.bin"
    path.write_bytes(_fernet(cfg).encrypt(json.dumps(data).encode()))
    os.chmod(path, 0o600)
    return ref


def load(cfg: Config, ref: str) -> dict | None:
    path = _dir(cfg) / f"{ref}.bin"
    if not path.exists():
        return None
    return json.loads(_fernet(cfg).decrypt(path.read_bytes()))
