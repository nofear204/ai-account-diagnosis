"""Per-user model configuration with Windows DPAPI protection for API keys."""

from __future__ import annotations

import base64
import ctypes
import json
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any


CONFIG_ENV_DIR = "AI_ACCOUNT_DIAGNOSIS_CONFIG_DIR"
CONFIG_FILENAME = "config.json"


class ConfigError(RuntimeError):
    pass


@dataclass
class LLMConfig:
    provider: str = ""
    base_url: str = ""
    model: str = ""
    api_key: str = ""
    source: str = "none"
    key_storage: str = ""

    @property
    def ready(self) -> bool:
        return bool(self.base_url and self.model)

    def public_summary(self, path: Path | None = None) -> dict[str, Any]:
        summary: dict[str, Any] = {
            "provider": self.provider or "custom",
            "base_url": self.base_url,
            "model": self.model,
            "api_key_configured": bool(self.api_key),
            "key_storage": self.key_storage or "environment",
            "source": self.source,
        }
        if path:
            summary["config_path"] = str(path)
        return summary


class _DataBlob(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.c_ulong),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


def config_dir() -> Path:
    override = os.environ.get(CONFIG_ENV_DIR)
    if override:
        return Path(override).expanduser().resolve()
    return (Path.home() / ".ai-account-diagnosis").resolve()


def config_path() -> Path:
    return config_dir() / CONFIG_FILENAME


def _blob_for(data: bytes) -> tuple[_DataBlob, ctypes.Array[ctypes.c_char]]:
    buffer = ctypes.create_string_buffer(data, len(data))
    blob = _DataBlob(
        len(data),
        ctypes.cast(buffer, ctypes.POINTER(ctypes.c_char)),
    )
    return blob, buffer


def _dpapi_protect(data: bytes) -> bytes:
    if os.name != "nt":
        raise ConfigError("Windows DPAPI is only available on Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptProtectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.c_wchar_p,
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptProtectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    input_blob, input_buffer = _blob_for(data)
    output_blob = _DataBlob()
    ok = crypt32.CryptProtectData(
        ctypes.byref(input_blob),
        "AI Account Diagnosis",
        None,
        None,
        None,
        0x01,  # CRYPTPROTECT_UI_FORBIDDEN
        ctypes.byref(output_blob),
    )
    _ = input_buffer
    if not ok:
        raise ConfigError(f"Windows DPAPI encryption failed: {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(output_blob.pbData, ctypes.c_void_p))


def _dpapi_unprotect(data: bytes) -> bytes:
    if os.name != "nt":
        raise ConfigError("Windows DPAPI is only available on Windows")
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    crypt32.CryptUnprotectData.argtypes = [
        ctypes.POINTER(_DataBlob),
        ctypes.POINTER(ctypes.c_wchar_p),
        ctypes.POINTER(_DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_ulong,
        ctypes.POINTER(_DataBlob),
    ]
    crypt32.CryptUnprotectData.restype = ctypes.c_int
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    input_blob, input_buffer = _blob_for(data)
    output_blob = _DataBlob()
    ok = crypt32.CryptUnprotectData(
        ctypes.byref(input_blob),
        None,
        None,
        None,
        None,
        0x01,
        ctypes.byref(output_blob),
    )
    _ = input_buffer
    if not ok:
        raise ConfigError(f"Windows DPAPI decryption failed: {ctypes.get_last_error()}")
    try:
        return ctypes.string_at(output_blob.pbData, output_blob.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(output_blob.pbData, ctypes.c_void_p))


def _protect_secret(secret: str) -> tuple[dict[str, str], str]:
    if not secret:
        return {}, ""
    raw = secret.encode("utf-8")
    if os.name == "nt":
        return {"api_key_protected": base64.b64encode(_dpapi_protect(raw)).decode("ascii")}, "windows-dpapi"
    return {"api_key_file_encoded": base64.b64encode(raw).decode("ascii")}, "file-0600"


def _unprotect_secret(record: dict[str, Any]) -> str:
    storage = str(record.get("api_key_storage") or "")
    if storage == "windows-dpapi":
        protected = record.get("api_key_protected")
        if not isinstance(protected, str) or not protected:
            return ""
        return _dpapi_unprotect(base64.b64decode(protected)).decode("utf-8")
    if storage == "file-0600":
        encoded = record.get("api_key_file_encoded")
        if not isinstance(encoded, str) or not encoded:
            return ""
        return base64.b64decode(encoded).decode("utf-8")
    return ""


def write_config(
    base_url: str,
    model: str,
    api_key: str = "",
    provider: str = "custom",
) -> Path:
    base_url = base_url.strip().rstrip("/")
    model = model.strip()
    api_key = api_key.strip()
    if not base_url.startswith(("http://", "https://")):
        raise ConfigError("模型接口地址必须以 http:// 或 https:// 开头")
    if not model:
        raise ConfigError("模型名称不能为空")
    directory = config_dir()
    directory.mkdir(parents=True, exist_ok=True)
    try:
        directory.chmod(0o700)
    except OSError:
        pass
    secret_fields, storage = _protect_secret(api_key)
    record: dict[str, Any] = {
        "schema_version": 1,
        "provider": provider.strip() or "custom",
        "base_url": base_url,
        "model": model,
        "api_key_storage": storage,
        "updated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        **secret_fields,
    }
    path = config_path()
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        temporary.chmod(0o600)
    except OSError:
        pass
    os.replace(temporary, path)
    return path


def load_config() -> dict[str, Any]:
    path = config_path()
    if not path.is_file():
        return {}
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ConfigError(f"无法读取模型配置 {path}: {exc}") from exc
    if not isinstance(record, dict):
        raise ConfigError(f"模型配置格式不正确: {path}")
    record["api_key"] = _unprotect_secret(record)
    return record


def resolve_llm_config(
    base_url: str | None = None,
    model: str | None = None,
    api_key_env: str = "AI_ACCOUNT_LLM_API_KEY",
) -> LLMConfig:
    saved: dict[str, Any] = {}
    saved_error: Exception | None = None
    try:
        saved = load_config()
    except ConfigError as exc:
        saved_error = exc

    env_base = os.environ.get("AI_ACCOUNT_LLM_BASE_URL")
    env_model = os.environ.get("AI_ACCOUNT_LLM_MODEL")
    env_key = os.environ.get(api_key_env)
    explicit_base = (base_url or env_base or "").strip().rstrip("/")
    explicit_model = (model or env_model or "").strip()
    route_overridden = bool(explicit_base or explicit_model)

    resolved_base = explicit_base or str(saved.get("base_url") or "").strip().rstrip("/")
    resolved_model = explicit_model or str(saved.get("model") or "").strip()
    if env_key:
        resolved_key = env_key
        key_storage = "environment"
    elif not route_overridden:
        resolved_key = str(saved.get("api_key") or "")
        key_storage = str(saved.get("api_key_storage") or "")
    else:
        resolved_key = ""
        key_storage = ""

    if base_url or model:
        source = "cli"
    elif env_base or env_model or env_key:
        source = "environment"
    elif saved:
        source = "saved"
    else:
        source = "none"
    if not resolved_base and not resolved_model and saved_error:
        raise saved_error
    return LLMConfig(
        provider=str(saved.get("provider") or ("custom" if route_overridden else "")),
        base_url=resolved_base,
        model=resolved_model,
        api_key=resolved_key,
        source=source,
        key_storage=key_storage,
    )


def clear_config() -> bool:
    path = config_path()
    if not path.exists():
        return False
    path.unlink()
    return True
