import os
import json
import time
from datetime import datetime
from jinja2 import Environment, FileSystemLoader
from config import REPORT_OUTPUT_DIR

def build_report(session_id: str, results: list):
    timestamp = int(time.time())
    dir_path = os.path.join(REPORT_OUTPUT_DIR, f"{session_id}_{timestamp}")
    os.makedirs(dir_path, exist_ok=True)
    
    json_path = os.path.join(dir_path, "report.json")
    html_path = os.path.join(dir_path, "report.html")
    
    data = []
    passed = 0
    failed = 0
    for r in results:
        r_dict = {
            "endpoint": r.endpoint.method + " " + r.endpoint.path,
            "source_file": r.endpoint.source_file,
            "payload": r.payload,
            "response": r.response,
            "status_code": r.status_code,
            "latency_ms": r.latency_ms,
            "verdict": r.verdict,
            "analysis": r.analysis
        }
        data.append(r_dict)
        if "PASS" in r.verdict:
            passed += 1
        else:
            failed += 1
            
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
        
    env = Environment(loader=FileSystemLoader("reports/templates"))
    template = env.get_template("report.html")
    
    html_content = template.render(
        session_id=session_id,
        total_tests=len(results),
        passed=passed,
        failed=failed,
        pass_rate=int((passed/len(results))*100) if results else 0,
        results=data,
        export_date=datetime.now().isoformat()
    )
    
    with open(html_path, "w", encoding="utf-8") as f:
        f.write(html_content)
        
    return {"json_path": json_path, "html_path": html_path, "total_tests": len(results), "passed": passed, "failed": failed}
