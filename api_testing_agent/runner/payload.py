import json
from fs.parser import APIEndpoint
from langchain_groq import ChatGroq
from config import GROQ_API_KEY

llm = ChatGroq(api_key=GROQ_API_KEY, model="llama-3.3-70b-versatile", temperature=0.3)

async def generate_payload_llm(endpoint: APIEndpoint, payload_type: str, count: int = 1):
    prompt = f"""
    You are an API Testing Payload Generator.
    Endpoint: {endpoint.method} {endpoint.path}
    Description: {endpoint.description}
    Schema: {json.dumps(endpoint.body_schema)}
    Current Example: {json.dumps(endpoint.body_example)}
    
    Task: Generate {count} payload(s) of type '{payload_type}'.
    - positive: valid data matching schema
    - negative: invalid data, wrong types, missing fields, or 100% malicious probes
    - edge: boundary values, empty strings, max/min integers, nulls
    
    Return ONLY a JSON list of objects: [{{"payload": {{...}}, "explanation": "..."}}]
    """
    try:
        res = await llm.ainvoke(prompt)
        clean = res.content.replace("```json", "").replace("```", "").strip()
        return json.loads(clean)
    except:
        # Fallback to current simple logic
        return generate_payload(endpoint, payload_type, count)

def generate_payload(endpoint: APIEndpoint, payload_type: str, count: int):
    results = []
    for i in range(count):
        if payload_type == "positive":
            payload = endpoint.body_example.copy() if endpoint.body_example else {"test": "data"}
            results.append({"payload": payload, "explanation": "Static fallback positive payload"})
        elif payload_type == "negative":
            results.append({"payload": {"invalid": "data_type_!@#"}, "explanation": "Static fallback negative payload"})
        else:
            results.append({"payload": {}, "explanation": "Static fallback empty payload"})
    return results
