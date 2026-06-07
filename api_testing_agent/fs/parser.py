import json
import yaml
from dataclasses import dataclass
import uuid

@dataclass
class APIEndpoint:
    endpoint_id: str
    method: str
    path: str
    full_url: str
    headers: dict
    body_schema: dict
    body_example: dict
    auth_type: str
    description: str

@dataclass
class APICollection:
    collection_id: str
    name: str
    source_file: str
    format: str
    base_url: str
    endpoints: list[APIEndpoint]

def parse_postman(data: dict, source_file: str) -> APICollection:
    endpoints = []
    base_url = ""
    
    def extract_items(items, folder_path=""):
        for item in items:
            if "item" in item:
                extract_items(item["item"], folder_path + "/" + item.get("name", ""))
            elif "request" in item:
                req = item["request"]
                method = req.get("method", "GET")
                url_dict = req.get("url", {})
                if isinstance(url_dict, dict):
                    raw_url = url_dict.get("raw", "")
                else:
                    raw_url = str(url_dict)
                
                headers = {h.get("key"): h.get("value") for h in req.get("header", []) if h.get("key")}
                body = req.get("body", {})
                body_example = {}
                if body.get("mode") == "raw":
                    try:
                        body_example = json.loads(body.get("raw", "{}"))
                    except:
                        pass
                
                endpoints.append(APIEndpoint(
                    endpoint_id=str(uuid.uuid4()),
                    method=method,
                    path=raw_url,
                    full_url=raw_url,
                    headers=headers,
                    body_schema={},
                    body_example=body_example,
                    auth_type=req.get("auth", {}).get("type", "none"),
                    description=item.get("name", "")
                ))

    extract_items(data.get("item", []))
    
    return APICollection(
        collection_id=str(uuid.uuid4()),
        name=data.get("info", {}).get("name", "Unknown Postman Collection"),
        source_file=source_file,
        format="postman",
        base_url=base_url,
        endpoints=endpoints
    )

def parse_openapi(data: dict, source_file: str) -> APICollection:
    from prance import ResolvingParser
    try:
        parser = ResolvingParser(spec_string=json.dumps(data) if isinstance(data, dict) else data, backend='openapi-spec-validator')
        data = parser.specification
    except:
        pass

    endpoints = []
    servers = data.get("servers", [])
    base_url = servers[0].get("url", "") if servers else ""
    
    paths = data.get("paths", {})
    for path, methods in paths.items():
        for method, details in methods.items():
            if method.lower() not in ['get', 'post', 'put', 'delete', 'patch']:
                continue
                
            body_schema = {}
            if "requestBody" in details:
                content = details["requestBody"].get("content", {})
                if "application/json" in content:
                    body_schema = content["application/json"].get("schema", {})
                    
            endpoints.append(APIEndpoint(
                endpoint_id=str(uuid.uuid4()),
                method=method.upper(),
                path=path,
                full_url=base_url + path,
                headers={},
                body_schema=body_schema,
                body_example={},
                auth_type="none",
                description=details.get("summary", "")
            ))
            
    return APICollection(
        collection_id=str(uuid.uuid4()),
        name=data.get("info", {}).get("title", "Unknown OpenAPI"),
        source_file=source_file,
        format="openapi",
        base_url=base_url,
        endpoints=endpoints
    )

def parse_auto(path: str) -> APICollection:
    if path.endswith(".json"):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
            if "info" in data and "item" in data:
                return parse_postman(data, path)
            else:
                return parse_openapi(data, path)
    elif path.endswith(".yaml") or path.endswith(".yml"):
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f)
            return parse_openapi(data, path)
    return None
