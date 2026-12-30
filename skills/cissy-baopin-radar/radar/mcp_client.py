import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from .client import CallResult, extract_items
from .branding import is_quota_message

AMAZON_SITE_BY_DOMAIN = {
    1: "US", 2: "GB", 3: "DE", 4: "FR", 5: "IN", 6: "CA", 7: "JP",
    8: "ES", 9: "IT", 10: "MX", 11: "AE", 12: "AU", 13: "BR", 14: "SA",
}
Transport = Callable[[str, Dict[str, Any], int, Dict[str, str]], Any]

def _load_key_from_env_file() -> str:
    path = Path.home() / ".sorftime" / "env"
    if not path.is_file():
        return ""
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = line.strip()
        if line.startswith("SORFTIME_MCP_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    return ""

def _default_transport(url: str, payload: Dict[str, Any], timeout: int, headers: Dict[str, str]) -> Any:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.urlopen(request, timeout=timeout) as response:
        text = response.read().decode("utf-8", errors="replace")
    for line in text.splitlines():
        if line.strip().startswith("data:"):
            return json.loads(line.strip()[5:].strip())
    return json.loads(text)

class SorftimeMCPClient:
    """Closed MCP client. It never silently falls back to the Sorftime CLI."""

    def __init__(
        self,
        url: Optional[str] = None,
        key: Optional[str] = None,
        timeout: int = 60,
        retries: int = 2,
        pages: int = 3,
        transport: Optional[Transport] = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.url = (url or os.environ.get("SORFTIME_MCP_URL") or "https://mcp.sorftime.com").rstrip("/")
        self.key = key if key is not None else (os.environ.get("SORFTIME_MCP_KEY") or _load_key_from_env_file())
        self.timeout = timeout
        self.retries = max(1, retries)
        self.pages = max(1, pages)
        self.transport = transport or _default_transport
        self.sleep = sleep
        self._calls = 0
        self._tools: List[str] = []

    def provenance(self) -> Dict[str, Any]:
        return {
            "transport": "MCP JSON-RPC over HTTPS",
            "endpoint": self.url,
            "mcp_calls": self._calls,
            "mcp_tools": list(self._tools),
        }

    def _map_request(self, endpoint: str, params: Dict[str, Any], domain: int) -> Tuple[str, Dict[str, Any]]:
        if endpoint == "ProductSearchFromName":
            if domain == 601:
                return "ali1688_similar_product", {
                    "search_name": str(params.get("Name") or ""),
                    "page": int(params.get("Page") or 1),
                }
            return "product_search_from_name", {
                "name": str(params.get("Name") or ""),
                "query_type": 1,
                "page": int(params.get("PageIndex") or params.get("Page") or 1),
                "amz_site": AMAZON_SITE_BY_DOMAIN.get(domain, "US"),
            }
        if endpoint == "ProductRequest":
            return "ali1688_product_request", {"product_id": str(params.get("ProductId") or "")}
        if endpoint == "ProductVariations":
            return "ali1688_product_variations", {"product_id": str(params.get("ProductId") or "")}
        if endpoint == "PatentSearchFromKeyword":
            site = AMAZON_SITE_BY_DOMAIN.get(domain, "US")
            return "patent_search_from_keyword", {
                "keyword": str(params.get("Keyword") or ""),
                "patent_type": [2, 3, 4],
                "legal_status": [2, 3],
                "country": [site],
                "page_index": int(params.get("PageIndex") or 1),
            }
        return endpoint, params

    def request(self, endpoint: str, params: Dict[str, Any], domain: int) -> CallResult:
        tool_name, arguments = self._map_request(endpoint, params, domain)
        if endpoint == "ProductSearchFromName" and self.pages > 1:
            combined = []
            total_attempts = 0
            for page in range(1, self.pages + 1):
                page_args = dict(arguments)
                page_args["page"] = page
                page_result = self._request_once(endpoint, tool_name, page_args, domain)
                total_attempts += page_result.attempts
                if page_result.status != "ok":
                    if page_result.status == "empty" and combined:
                        break
                    if page == 1:
                        return page_result
                    if combined:
                        return CallResult(
                            endpoint=endpoint,
                            status="partial",
                            code=page_result.code,
                            message="MCP page %s failed after %s valid items: %s" % (page, len(combined), page_result.message),
                            data={"data": combined, "page_errors": [{"page": page, "message": page_result.message}]},
                            items=combined,
                            attempts=total_attempts,
                            source="mcp",
                            tool_name=tool_name,
                        )
                    return CallResult(
                        endpoint=endpoint, status="error", code=page_result.code,
                        message="MCP page %s failed: %s" % (page, page_result.message),
                        data={"data": combined}, items=[], attempts=total_attempts,
                        source="mcp", tool_name=tool_name,
                    )
                combined.extend(page_result.items)
                if len(page_result.items) < 20:
                    break
            return CallResult(
                endpoint=endpoint, status="ok" if combined else "empty", code=0,
                message=None, data={"data": combined}, items=combined,
                attempts=total_attempts, source="mcp", tool_name=tool_name,
            )
        return self._request_once(endpoint, tool_name, arguments, domain)

    def _request_once(self, endpoint: str, tool_name: str, arguments: Dict[str, Any], domain: int) -> CallResult:
        if not self.key:
            return CallResult(
                endpoint=endpoint, status="error", code=None,
                message="SORFTIME_MCP_KEY 未配置；MCP 模式不会回退到 CLI。",
                data=None, items=[], attempts=0, source="mcp", tool_name=tool_name,
            )

        query = urllib.parse.urlencode({"key": self.key})
        url = self.url + "?" + query
        payload = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
        last_message = "MCP request failed"

        for attempt in range(1, self.retries + 1):
            self._calls += 1
            if tool_name not in self._tools:
                self._tools.append(tool_name)
            try:
                response = self.transport(url, payload, self.timeout, headers)
            except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
                last_message = str(exc)
                if attempt < self.retries:
                    self.sleep(attempt)
                    continue
                return CallResult(endpoint, "error", None, last_message, None, [], attempt, source="mcp", tool_name=tool_name)

            parsed = self._parse_response(response)
            if parsed["kind"] == "retry" and attempt < self.retries:
                last_message = parsed["message"]
                self.sleep(attempt)
                continue
            if parsed["kind"] in {"ok", "empty"}:
                data = parsed["data"]
                return CallResult(
                    endpoint=endpoint,
                    status=parsed["kind"],
                    code=0,
                    message=None,
                    data=data,
                    items=extract_items(data),
                    attempts=attempt,
                    source="mcp",
                    tool_name=tool_name,
                )
            if parsed["kind"] == "quota":
                return CallResult(
                    endpoint=endpoint,
                    status="quota",
                    code=parsed.get("code"),
                    message=parsed["message"],
                    data=parsed.get("data"),
                    items=[],
                    attempts=attempt,
                    source="mcp",
                    tool_name=tool_name,
                )
            return CallResult(
                endpoint=endpoint,
                status="error",
                code=None,
                message=parsed["message"],
                data=parsed.get("data"),
                items=[],
                attempts=attempt,
                source="mcp",
                tool_name=tool_name,
            )

        return CallResult(endpoint, "error", None, last_message, None, [], self.retries, source="mcp", tool_name=tool_name)

    def _parse_response(self, response: Any) -> Dict[str, Any]:
        if not isinstance(response, dict):
            return {"kind": "error", "message": "MCP response is not a JSON object"}
        if response.get("error"):
            error = response["error"]
            message = str(error.get("message") if isinstance(error, dict) else error)
            return {"kind": "quota" if is_quota_message(message) else "error", "message": message}
        result = response.get("result")
        if not isinstance(result, dict):
            return {"kind": "error", "message": "MCP response missing result"}

        text_parts = []
        for item in result.get("content", []):
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(str(item.get("text") or ""))
        text = "\n".join(part for part in text_parts if part).strip()
        is_error = bool(result.get("isError"))
        if is_error:
            message = text or "MCP tool returned isError=true"
            return {"kind": "quota" if is_quota_message(message) else "error", "message": message}
        if not text:
            return {"kind": "empty", "data": []}

        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = {"data": text}
        if isinstance(data, dict) and data.get("error"):
            message = str(data.get("message") or data.get("error"))
            return {"kind": "quota" if is_quota_message(message) else "error", "message": message, "data": data}
        items = extract_items(data)
        if not items:
            return {"kind": "empty", "data": data}
        return {"kind": "ok", "data": data}
