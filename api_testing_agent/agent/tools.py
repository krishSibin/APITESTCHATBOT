import json
from fs.registry import registry
from executor.http import execute_request
from runner.payload import generate_payload as generate_payload_impl
from reports.builder import build_report

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "list_available_apis",
            "description": "Returns a list of all discovered API collections.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_endpoint_detail",
            "description": "Get full schema of a specific endpoint.",
            "parameters": {
                "type": "object",
                "properties": {
                    "collection_name": {"type": "string"},
                    "endpoint_path": {"type": "string"}
                },
                "required": ["collection_name", "endpoint_path"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "generate_payload",
            "description": "Generate test payloads (positive, negative, edge).",
            "parameters": {
                "type": "object",
                "properties": {
                    "collection_name": {"type": "string"},
                    "endpoint_path": {"type": "string"},
                    "payload_type": {"type": "string", "enum": ["positive", "negative", "edge"]},
                    "count": {"type": "integer"}
                },
                "required": ["collection_name", "endpoint_path", "payload_type"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "execute_http_request",
            "description": "Execute a real HTTP request.",
            "parameters": {
                "type": "object",
                "properties": {
                    "method": {"type": "string"},
                    "url": {"type": "string"},
                    "headers": {"type": "object"},
                    "body": {"type": "object"},
                    "timeout_seconds": {"type": "integer"}
                },
                "required": ["method", "url"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "save_report",
            "description": "Generate an HTML and JSON report of the session testing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "session_id": {"type": "string"},
                    "title": {"type": "string"}
                },
                "required": ["session_id"]
            }
        }
    }
]

async def dispatch_tool(name: str, args: dict) -> dict:
    if name == "list_available_apis":
        data = []
        for coll in registry.get_all():
            data.append({
                "collection_name": coll.name,
                "source_file": coll.source_file,
                "endpoint_count": len(coll.endpoints),
                "endpoints": [{"method": e.method, "path": e.path, "description": e.description} for e in coll.endpoints]
            })
        return {"apis": data}
        
    elif name == "get_endpoint_detail":
        coll = registry.get_collection(args["collection_name"])
        if not coll: return {"error": "collection not found"}
        for ep in coll.endpoints:
            if ep.path == args["endpoint_path"]:
                return {
                    "method": ep.method,
                    "path": ep.path,
                    "headers": ep.headers,
                    "body_schema": ep.body_schema,
                    "body_example": ep.body_example,
                    "auth_type": ep.auth_type
                }
        return {"error": "endpoint not found"}
        
    elif name == "generate_payload":
        coll = registry.get_collection(args["collection_name"])
        if not coll: return {"error": "collection not found"}
        for ep in coll.endpoints:
            if ep.path == args["endpoint_path"]:
                return {"payloads": generate_payload_impl(ep, args["payload_type"], args.get("count", 1))}
        return {"error": "endpoint not found"}
        
    elif name == "execute_http_request":
        res = await execute_request(args["method"], args["url"], args.get("headers"), args.get("body"), args.get("timeout_seconds", 10))
        return res
        
    elif name == "save_report":
        return {"message": "Report generation logic execution"}
    return {"error": "Unknown tool"}
