import os
import json
import uuid
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from db.database import engine, SessionLocal
from db.models import Base, User, Session, TestRun, APICollection
from fs.watcher import start_watcher
from fs.registry import registry
from agent.graph import workflow
from langgraph.types import Command
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from config import DATABASE_URL, REPORT_OUTPUT_DIR

app = FastAPI(title="API Testing Agent - LangGraph Edition")

Base.metadata.create_all(bind=engine)

os.makedirs(REPORT_OUTPUT_DIR, exist_ok=True)
os.makedirs("templates", exist_ok=True)

templates = Jinja2Templates(directory="templates")

@app.on_event("startup")
async def startup_event():
    start_watcher()
    db = SessionLocal()
    registry.update_db(db)
    db.close()
    print(f"Agent ready (LangGraph Mode). Discovered {len(registry.collections)} collections.")

@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.get("/apis")
async def list_apis():
    data = []
    for coll in registry.get_all():
        data.append({
            "name": coll.name,
            "source_file": coll.source_file,
            "endpoint_count": len(coll.endpoints)
        })
    return JSONResponse(status_code=200, content=data)

@app.post("/chat")
async def chat(request: Request):
    body = await request.json()
    user_id = body.get("user_id", "default_user")
    session_id = body.get("session_id", str(uuid.uuid4()))
    message = body.get("message", "")
    
    config = {"configurable": {"thread_id": session_id}}
    
    try:
        async with AsyncSqliteSaver.from_conn_string("langgraph_checkpoints.db") as memory:
            app_graph = workflow.compile(checkpointer=memory)
            state = await app_graph.aget_state(config)
            
            # Track how many messages existed BEFORE this turn
            msg_count_before = len(state.values.get("messages", [])) if state.values else 0
            
            if state.next:
                # We are currently interrupted (waiting for human input)
                async for event in app_graph.astream(Command(resume=message), config, stream_mode="values"):
                    pass
            else:
                # Pre-seed state with any persisted context from previous turns
                # NOTE: Do NOT carry forward intent — each message gets fresh classification
                existing = state.values if state.values else {}
                new_input = {
                    "messages": [{"role": "user", "content": message}],
                    "session_id": session_id,  # ✅ critical: needed for DB persistence
                    "collection_name": existing.get("collection_name"),
                    "endpoint_path": existing.get("endpoint_path"),
                    # Reset execution flags so stale runs can't be re-triggered
                    "intent": None,
                    "needs_human_review": False,
                    "payloads_to_run": [],
                    "test_results": [],
                }
                async for event in app_graph.astream(new_input, config, stream_mode="values"):
                    pass
            
            final_state = await app_graph.aget_state(config)
    except Exception as e:
        return JSONResponse(content={"response": f"❌ LangGraph Runtime Error: {str(e)}", "session_id": session_id})
        
    # 1. Did it interrupt mid-flight?
    if final_state.next:
        tasks = final_state.tasks
        interrupt_msg = "Please review your payloads or provide missing configurations."
        if tasks and tasks[0].interrupts:
            interrupt_msg = tasks[0].interrupts[0].value

        # Only use NEW messages added during THIS turn (after msg_count_before)
        all_messages = final_state.values.get("messages", [])
        new_messages = all_messages[msg_count_before:]
        
        # Find last assistant message in the NEW messages only
        qa_answer = None
        for msg in reversed(new_messages):
            role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "type", "")
            content = msg.get("content", "") if isinstance(msg, dict) else getattr(msg, "content", "")
            if role == "assistant":
                qa_answer = content
                break

        # Build the response: prepend Q&A answer if we have a fresh one
        if qa_answer and qa_answer not in interrupt_msg:
            response_text = f"{qa_answer}\n\n---\n\n⚠️ **INTERVENTION REQUIRED:**\n{interrupt_msg}"
        else:
            response_text = f"⚠️ **INTERVENTION REQUIRED:**\n{interrupt_msg}"

        return JSONResponse(content={
            "response": response_text,
            "session_id": session_id,
        })
        
    # 2. It completed the whole graph
    responses = final_state.values.get("messages", [])
    if responses and responses[-1]["role"] == "assistant":
        text = responses[-1]["content"]
    else:
        text = "✅ Graph execution completed perfectly, but no explicit text was formulated by the logic nodes."

    return JSONResponse(content={"response": text, "session_id": session_id})


@app.get("/runs", response_class=HTMLResponse)
async def runs_view(request: Request):
    return templates.TemplateResponse(request, "runs.html")

@app.get("/runs/api")
async def get_all_runs_api():
    from db.crud import get_all_runs
    db = SessionLocal()
    runs = get_all_runs(db)
    data = []
    for r in runs:
        data.append({
            "id": r.id,
            "session": r.session_id,
            "endpoint": r.method + " " + r.endpoint_path,
            "status": r.status_code,
            "verdict": r.verdict,
            "latency": r.latency_ms,
            "timestamp": str(r.created_at)
        })
    db.close()
    return JSONResponse(content=data)

@app.get("/report/export", response_class=HTMLResponse)
async def export_report(request: Request, session_id: str = None):
    from db.crud import get_all_runs
    from jinja2 import Environment, FileSystemLoader
    from datetime import datetime
    
    db = SessionLocal()
    runs = get_all_runs(db)
    db.close()

    # Filter by session_id if provided
    if session_id:
        runs = [r for r in runs if r.session_id == session_id]

    results = []
    for r in runs:
        results.append({
            "collection_name": r.collection_name or "N/A",
            "endpoint_path": r.endpoint_path or "N/A",
            "method": r.method or "GET",
            "status_code": r.status_code or "N/A",
            "verdict": r.verdict or "UNKNOWN",
            "latency_ms": r.latency_ms or 0,
            "payload_json": r.payload_json or "",
            "response_json": r.response_json or "",
            "analysis": r.analysis or "",
            "session_id": r.session_id or "",
            "created_at": str(r.created_at)[:19] if r.created_at else "N/A",
        })
    
    total = len(results)
    passed = sum(1 for r in results if "PASS" in (r["verdict"] or "").upper())
    failed = total - passed
    pass_rate = round((passed / total) * 100, 1) if total > 0 else 0

    env = Environment(loader=FileSystemLoader("reports/templates"))
    tmpl = env.get_template("pdf_report.html")
    html = tmpl.render(
        session_id=session_id or "All Sessions",
        collection_name=results[0]["collection_name"] if results else "N/A",
        export_date=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        total_tests=total,
        passed=passed,
        failed=failed,
        pass_rate=pass_rate,
        results=results
    )
    return HTMLResponse(content=html)

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
