from fs.parser import APIEndpoint
from executor.http import execute_request

async def run_tests(endpoint: APIEndpoint, payloads: list):
    from dataclasses import dataclass
    import json
    
    @dataclass
    class TestResult:
        endpoint: APIEndpoint
        payload: dict
        response: dict
        verdict: str
        analysis: str
        status_code: int
        latency_ms: float
        
    results = []
    for item in payloads:
        payload = item.get("payload", {})
        resp = await execute_request(endpoint.method, endpoint.full_url, endpoint.headers, payload)
        
        status_code = resp['status_code']
        verdict = "PASSED ✅" if 200 <= status_code < 300 else "FAILED ❌"
        analysis = f"Response code {status_code}. Latency: {resp['latency_ms']:.2f}ms."
        if verdict == "FAILED ❌":
            analysis += " Root Cause + Suggested Fix: Server returned error. Check payload and server logs."
            
        results.append(TestResult(
            endpoint=endpoint,
            payload=payload,
            response=resp,
            verdict=verdict,
            analysis=analysis,
            status_code=status_code,
            latency_ms=resp['latency_ms']
        ))
    return results
