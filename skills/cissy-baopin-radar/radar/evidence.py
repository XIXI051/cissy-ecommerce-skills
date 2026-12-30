import hashlib
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = "4.0"
EVIDENCE_TYPES = {"observed", "derived", "estimate", "inference", "missing"}
SECRET_HINTS = ("key", "token", "secret", "cookie", "authorization", "password", "credential")

def _canonical_bytes(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")

def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()

def _scrub(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, nested in value.items():
            if any(hint in str(key).lower() for hint in SECRET_HINTS):
                result[key] = "<redacted>"
            else:
                result[key] = _scrub(nested)
        return result
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value

def _parse_time(value: Any) -> datetime:
    text = str(value or "").strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)

def _iso(value: Optional[datetime] = None) -> str:
    current = value or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    return current.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")

def _payload_empty(payload: Any) -> bool:
    if payload in (None, "", [], {}):
        return True
    if isinstance(payload, dict):
        if "data" in payload:
            return payload["data"] in (None, "", [], {})
        if "Data" in payload:
            return payload["Data"] in (None, "", [], {})
        return False
    return False

class EvidenceLedger:
    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(
        self,
        tool: str,
        stage: str,
        params: Dict[str, Any],
        payload: Any,
        evidence_type: str = "observed",
        source_label: str = "Sorftime MCP",
        channel: str = "mcp",
        derived_from: Optional[List[str]] = None,
        formula: Optional[str] = None,
        observed_at: Optional[datetime] = None,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        if evidence_type not in EVIDENCE_TYPES:
            raise ValueError("invalid evidence_type: %s" % evidence_type)
        if evidence_type == "derived" and (not derived_from or not formula):
            raise ValueError("derived evidence requires derived_from and formula")
        safe_params = _scrub(params)
        safe_payload = _scrub(payload)
        record = {
            "schema_version": SCHEMA_VERSION,
            "record_id": str(uuid.uuid4()),
            "evidence_type": evidence_type,
            "tool": tool,
            "stage": stage,
            "channel": channel,
            "params": safe_params,
            "observed_at": _iso(observed_at),
            "recorded_at": _iso(),
            "source_label": source_label,
            "payload_sha256": _sha256(safe_payload),
            "payload": safe_payload,
        }
        if derived_from:
            record["derived_from"] = list(derived_from)
        if formula:
            record["formula"] = formula
        if notes:
            record["notes"] = notes
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
        return record

    def read(self) -> List[Dict[str, Any]]:
        if not self.path.is_file():
            return []
        records = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                records.append(json.loads(line))
        return records

    def verify(
        self,
        required_stages: Optional[Iterable[str]] = None,
        fresh_hours: Optional[float] = None,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        return self._verify_records(self.read(), required_stages, fresh_hours, now)

    def verify_subset(
        self,
        record_ids: Iterable[str],
        required_stages: Optional[Iterable[str]] = None,
        fresh_hours: Optional[float] = None,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        wanted = set(str(record_id) for record_id in record_ids if record_id)
        records = [record for record in self.read() if record.get("record_id") in wanted]
        return self._verify_records(records, required_stages, fresh_hours, now)

    def _verify_records(
        self,
        records: List[Dict[str, Any]],
        required_stages: Optional[Iterable[str]] = None,
        fresh_hours: Optional[float] = None,
        now: Optional[datetime] = None,
    ) -> Dict[str, Any]:
        errors: List[str] = []
        if not records:
            errors.append("证据台账为空")
        current = now or datetime.now(timezone.utc)
        if current.tzinfo is None:
            current = current.replace(tzinfo=timezone.utc)
        stages = set()
        observed_tools = set()

        for index, record in enumerate(records, 1):
            required_fields = [
                "schema_version", "record_id", "evidence_type", "tool", "stage",
                "channel", "params", "observed_at", "recorded_at", "source_label",
                "payload_sha256", "payload",
            ]
            for field in required_fields:
                if field not in record:
                    errors.append("第 %s 条缺少字段 %s" % (index, field))
            if record.get("schema_version") != SCHEMA_VERSION:
                errors.append("第 %s 条 schema_version 非法" % index)
            evidence_type = record.get("evidence_type")
            if evidence_type not in EVIDENCE_TYPES:
                errors.append("第 %s 条 evidence_type 非法" % index)
            try:
                if _sha256(record.get("payload")) != record.get("payload_sha256"):
                    errors.append("第 %s 条 payload_sha256 不匹配" % index)
            except Exception as exc:
                errors.append("第 %s 条 payload 无法校验: %s" % (index, exc))
            if evidence_type == "observed" and _payload_empty(record.get("payload")):
                errors.append("第 %s 条 observed 数据为空，应标记 missing" % index)
            if evidence_type == "derived" and (not record.get("derived_from") or not record.get("formula")):
                errors.append("第 %s 条 derived 缺少公式或来源" % index)
            try:
                observed = _parse_time(record.get("observed_at"))
                if observed > current.replace(microsecond=0) + __import__("datetime").timedelta(minutes=5):
                    errors.append("第 %s 条 observed_at 在未来" % index)
                if fresh_hours is not None and current - observed > __import__("datetime").timedelta(hours=fresh_hours):
                    errors.append("第 %s 条证据超过 %.0f 小时" % (index, fresh_hours))
            except Exception as exc:
                errors.append("第 %s 条 observed_at 非法: %s" % (index, exc))
            if evidence_type in {"observed", "derived"}:
                stages.add(str(record.get("stage") or ""))
            if evidence_type == "observed":
                observed_tools.add(str(record.get("tool") or ""))

        for stage in required_stages or []:
            if stage not in stages:
                errors.append("缺少阶段 %s 的决策级证据" % stage)
        return {
            "passed": not errors,
            "errors": errors,
            "record_count": len(records),
            "stages": sorted(stage for stage in stages if stage),
            "observed_tools": sorted(tool for tool in observed_tools if tool),
        }
