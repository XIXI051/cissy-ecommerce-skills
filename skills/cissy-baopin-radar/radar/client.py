import json
import os
import shlex
import subprocess
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional

QUOTA_CODES = {4, 402, 500, 502, 694}
TRANSIENT_CODES = {20, 21, 98, 99}
PREFERRED_LIST_KEYS = (
    "Products",
    "Items",
    "List",
    "Results",
    "Result",
    "Data",
)

@dataclass
class CallResult:
    endpoint: str
    status: str
    code: Optional[int]
    message: Optional[str]
    data: Any
    items: List[Dict[str, Any]]
    attempts: int = 1
    request_left: Optional[int] = None
    source: str = "cli"
    tool_name: Optional[str] = None

def _normalized_key(value: str) -> str:
    return value.replace("_", "").replace("-", "").lower()

def _get_ci(mapping: Dict[str, Any], *names: str, default: Any = None) -> Any:
    wanted = {_normalized_key(name) for name in names}
    for key, value in mapping.items():
        if _normalized_key(str(key)) in wanted:
            return value
    return default

def _looks_like_product(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    keys = {_normalized_key(str(key)) for key in item}
    markers = {"title", "productid", "asin", "url", "photo", "price"}
    return bool(keys & markers)

def extract_items(payload: Any) -> List[Dict[str, Any]]:
    """Find the product list without assuming it is the first list in the response."""
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []

    def find_preferred(value: Any, wanted_key: str, depth: int = 0) -> Optional[List[Dict[str, Any]]]:
        if depth > 6:
            return None
        if isinstance(value, dict):
            for key, nested in value.items():
                if _normalized_key(str(key)) == _normalized_key(wanted_key) and isinstance(nested, list):
                    records = [item for item in nested if isinstance(item, dict)]
                    if records:
                        return records
            for nested in value.values():
                if isinstance(nested, (dict, list)):
                    found = find_preferred(nested, wanted_key, depth + 1)
                    if found:
                        return found
        elif isinstance(value, list):
            for nested in value:
                if isinstance(nested, (dict, list)):
                    found = find_preferred(nested, wanted_key, depth + 1)
                    if found:
                        return found
        return None

    for preferred in PREFERRED_LIST_KEYS:
        records = find_preferred(payload, preferred)
        if records:
            return records

    if _looks_like_product(payload):
        return [payload]
    data = _get_ci(payload, "Data", "data")
    if isinstance(data, dict) and _looks_like_product(data):
        return [data]

    candidates: List[List[Dict[str, Any]]] = []

    def walk(value: Any, depth: int = 0) -> None:
        if depth > 6:
            return
        if isinstance(value, dict):
            for nested in value.values():
                if isinstance(nested, list):
                    records = [item for item in nested if isinstance(item, dict)]
                    if records and any(_looks_like_product(item) for item in records):
                        candidates.append(records)
                elif isinstance(nested, dict):
                    walk(nested, depth + 1)
        elif isinstance(value, list):
            records = [item for item in value if isinstance(item, dict)]
            if records and any(_looks_like_product(item) for item in records):
                candidates.append(records)

    walk(payload)
    if not candidates:
        return []
    return max(candidates, key=len)

def _extract_json_block(text: str) -> Any:
    text = text.strip()
    if not text:
        raise ValueError("empty CLI output")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    starts = [index for index in (text.find("{"), text.find("[")) if index >= 0]
    if not starts:
        raise ValueError("no JSON object in CLI output")
    start = min(starts)
    decoder = json.JSONDecoder()
    try:
        value, _ = decoder.raw_decode(text[start:])
        return value
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON in CLI output: %s" % exc) from exc

def _default_runner(command: List[str], timeout: int) -> subprocess.CompletedProcess:
    return subprocess.run(command, capture_output=True, text=True, timeout=timeout)

class SorftimeClient:
    def __init__(
        self,
        cli_command: Optional[str] = None,
        profile: Optional[str] = None,
        timeout: int = 120,
        retries: int = 2,
        runner: Optional[Callable[[List[str], int], subprocess.CompletedProcess]] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cli_command = cli_command or os.environ.get("SORFTIME_CLI_BIN", "sorftime")
        self.profile = profile or os.environ.get("SORFTIME_PROFILE") or None
        self.timeout = timeout
        self.retries = max(1, retries)
        self.runner = runner or _default_runner
        self.sleep = sleep

    def _command(self, endpoint: str, params: Dict[str, Any], domain: int) -> List[str]:
        command = shlex.split(self.cli_command)
        if not command:
            raise ValueError("SORFTIME_CLI_BIN is empty")
        command.extend(["api", endpoint, json.dumps(params, ensure_ascii=False), "--domain", str(domain)])
        if self.profile:
            command.extend(["--profile", self.profile])
        return command

    def request(self, endpoint: str, params: Dict[str, Any], domain: int) -> CallResult:
        command = self._command(endpoint, params, domain)
        last_message = "unknown CLI error"
        last_code: Optional[int] = None
        last_data: Any = None

        for attempt in range(1, self.retries + 1):
            try:
                completed = self.runner(command, self.timeout)
            except (OSError, subprocess.SubprocessError) as exc:
                last_message = str(exc)
                if attempt < self.retries:
                    self.sleep(attempt)
                    continue
                return CallResult(endpoint, "error", None, last_message, None, [], attempt)

            if completed.returncode != 0:
                last_message = (completed.stderr or completed.stdout or "CLI execution failed").strip()
                if attempt < self.retries:
                    self.sleep(attempt)
                    continue
                return CallResult(endpoint, "error", None, last_message, None, [], attempt)

            try:
                payload = _extract_json_block(completed.stdout or "")
            except ValueError as exc:
                last_message = str(exc)
                if attempt < self.retries:
                    self.sleep(attempt)
                    continue
                return CallResult(endpoint, "error", None, last_message, None, [], attempt)

            if isinstance(payload, list):
                return CallResult(endpoint, "ok", 0, None, payload, extract_items(payload), attempt)
            if not isinstance(payload, dict):
                last_message = "unexpected response type: %s" % type(payload).__name__
                if attempt < self.retries:
                    self.sleep(attempt)
                    continue
                return CallResult(endpoint, "error", None, last_message, payload, [], attempt)

            code_value = _get_ci(payload, "Code", "code")
            try:
                code = int(code_value)
            except (TypeError, ValueError):
                code = None
            message = _get_ci(payload, "Message", "message")
            data = _get_ci(payload, "Data", "data")
            request_left = _get_ci(payload, "RequestLeft", "requestleft")
            last_code = code
            last_data = data

            if code == 0:
                return CallResult(endpoint, "ok", code, message, data, extract_items(data), attempt, request_left)
            if code == 11:
                return CallResult(endpoint, "empty", code, message, data, [], attempt, request_left)
            if code in QUOTA_CODES:
                return CallResult(endpoint, "quota", code, message, data, [], attempt, request_left)
            if code in TRANSIENT_CODES and attempt < self.retries:
                self.sleep(attempt)
                continue

            last_message = message or ("API business error code=%s" % code)
            return CallResult(endpoint, "error", code, last_message, data, [], attempt, request_left)

        return CallResult(endpoint, "error", last_code, last_message, last_data, [], self.retries)
