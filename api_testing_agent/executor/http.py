import httpx
import time
from typing import Dict, Any, Optional

async def execute_request(method: str, url: str, headers: Optional[Dict[str, str]] = None, body: Optional[Any] = None, timeout_seconds: int = 10) -> Dict[str, Any]:
    default_headers = {
        "Content-Type": "application/json",
        "Accept": "application/json"
    }
    if headers:
        for k, v in headers.items():
            default_headers[k.lower()] = v

    start_time = time.monotonic()
    
    try:
        async with httpx.AsyncClient() as client:
            request_kwargs = {
                "method": method,
                "url": url,
                "headers": default_headers,
                "timeout": timeout_seconds
            }
            if body is not None:
                if isinstance(body, dict):
                    request_kwargs["json"] = body
                else:
                    request_kwargs["content"] = body
                    
            response = await client.request(**request_kwargs)
            latency_ms = (time.monotonic() - start_time) * 1000
            
            try:
                response_body = response.json()
            except Exception:
                response_body = response.text
                
            return {
                "status_code": response.status_code,
                "status_text": response.reason_phrase,
                "response_body": response_body,
                "response_headers": dict(response.headers),
                "latency_ms": latency_ms,
                "error": None
            }
            
    except (httpx.ConnectError, httpx.TimeoutException, httpx.HTTPStatusError, Exception) as e:
        latency_ms = (time.monotonic() - start_time) * 1000
        return {
            "status_code": getattr(e, 'response', None) and e.response.status_code or 0,
            "status_text": "Error",
            "response_body": None,
            "response_headers": {},
            "latency_ms": latency_ms,
            "error": str(e)
        }
