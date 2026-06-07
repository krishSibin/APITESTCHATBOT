from langgraph.types import interrupt
from langchain_groq import ChatGroq
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from fs.registry import registry
from agent.state import AgentState
from config import GROQ_API_KEY
import json
from db.database import SessionLocal
from db.crud import save_run

llm = ChatGroq(api_key=GROQ_API_KEY, model="llama-3.3-70b-versatile", temperature=0.1)

async def intent_parser(state: AgentState) -> dict:
    # Build conversation history summary for context (last 6 messages)
    history_summary = ""
    for msg in state.get("messages", [])[-6:]:
        role = msg.get("role", "user") if isinstance(msg, dict) else "user"
        content = msg.get("content", "") if isinstance(msg, dict) else str(msg)
        history_summary += f"{role.upper()}: {content}\n"

    known_collection = state.get("collection_name") or "null"
    known_endpoint = state.get("endpoint_path") or "null"
    available_apis = ", ".join([c.name for c in registry.get_all()])

    try:
        res = await llm.ainvoke([
            SystemMessage(content=f'''Return ONLY valid JSON. You analyze conversation to extract intent.
Available API collections: {available_apis}
Already known collection_name from state: {known_collection}
Already known endpoint_path from state: {known_endpoint}

Classify intent into ONLY one of: test_all_collections, test_all, test_one, export, deep_dive, retest, info.
- info: questions, greetings, listing APIs, asking about capabilities, conversational messages
- test_all_collections: user wants to test ALL APIs / all collections (no specific collection named, e.g. "test all the apis", "run all tests", "test everything")
- test_all: user wants to run/execute all endpoints in ONE specific named collection (a specific collection is mentioned)
- test_one: user explicitly wants to test a specific single endpoint
- export: user asks to export, download, save, or generate a report or PDF
- deep_dive: user wants to discuss or analyze previous test results
- retest: user asks to re-run or retry

IMPORTANT: If user says "test all" without naming a collection → use test_all_collections (set collection_name to null).
IMPORTANT: Only carry forward collection_name if the user is continuing the SAME test task.
IMPORTANT: When in doubt between info and any action intent, prefer info.

Strict JSON Format: {{"intent": "...", "endpoint_path": null, "collection_name": null}}'''),
            HumanMessage(content=f"Conversation:\n{history_summary}\nClassify the LATEST user intent:")
        ])

        clean_json = res.content.replace("```json", "").replace("```", "").strip()
        data = json.loads(clean_json)
    except Exception as e:
        print("parse err:", e)
        data = {"intent": "info"}

    intent = data.get("intent", "info")
    
    # If test_all_collections, clear any stale collection/endpoint context
    if intent == "test_all_collections":
        return {
            "intent": intent,
            "endpoint_path": None,
            "collection_name": None
        }
    
    # For other intents, only carry forward context if LLM explicitly extracted it
    resolved_collection = data.get("collection_name") or state.get("collection_name")
    resolved_endpoint = data.get("endpoint_path") or state.get("endpoint_path")

    return {
        "intent": intent,
        "endpoint_path": resolved_endpoint,
        "collection_name": resolved_collection
    }

async def info_checker(state: AgentState) -> dict:
    missing = []
    destructive = False
    
    intent = state.get("intent")
    
    # test_all_collections needs no specific collection — skip collection check
    if intent == "test_all_collections":
        return {"missing_info": [], "destructive_method": False}
    
    if intent in ["test_one", "test_all"]:
        # Check if we know WHICH collection to test
        if not state.get("collection_name"):
            available = ", ".join([c.name for c in registry.get_all()])
            missing.append(f"Which API collection should I test? Available: {available}")
        else:
            coll = registry.get_collection(state["collection_name"])
            if coll:
                # For test_one, we need a specific endpoint too
                if intent == "test_one" and not state.get("endpoint_path"):
                    endpoints = ", ".join([f"{ep.method} {ep.path}" for ep in coll.endpoints])
                    missing.append(f"Which specific endpoint should I test? Available in {state['collection_name']}: {endpoints}")
                else:
                    for ep in coll.endpoints:
                        if ep.path == state.get("endpoint_path"):
                            if ep.method in ["DELETE", "PUT", "PATCH"]:
                                destructive = True
                            if ep.auth_type != "none" and "auth_token" not in state:
                                missing.append("Target endpoint requires Auth Bearer Token. Please provide one.")
                
    return {"missing_info": missing, "destructive_method": destructive}

async def human_gate(state: AgentState) -> dict:
    if state.get("missing_info"):
        question = state['missing_info'][0]  # ask one question at a time
        user_input = interrupt(question)
        
        # Try to parse which collection/endpoint was mentioned
        user_lower = user_input.lower()
        new_collection = state.get("collection_name")
        new_endpoint = state.get("endpoint_path")
        
        for coll in registry.get_all():
            if coll.name.lower() in user_lower:
                new_collection = coll.name
                for ep in coll.endpoints:
                    if ep.path.lower() in user_lower:
                        new_endpoint = ep.path
                        
        return {
            "messages": [{"role": "user", "content": user_input}],
            "missing_info": [],
            "collection_name": new_collection,
            "endpoint_path": new_endpoint
        }
    
    if state.get("destructive_method"):
        res = interrupt("Warning: You are targeting a destructive method (DELETE/PUT/PATCH/etc). Do you confirm execution? (yes/no)")
        if "yes" not in res.lower():
            return {"intent": "aborted"}
            
    # Pre-execution confirmation: ask before crafting any payloads
    intent = state.get("intent", "")
    if intent == "retest" and state.get("payloads_to_run"):
         # We are coming from analyzer/checker loop, maybe already have things
         pass

    if intent in ["test_all", "test_one"] and not state.get("payloads_to_run") and not state.get("needs_human_review"):
        coll_name = state.get("collection_name", "the selected collection")
        endpoint = state.get("endpoint_path")
        
        if coll_name:
            coll = registry.get_collection(coll_name)
            endpoint_count = len(coll.endpoints) if coll else "?"
        else:
            endpoint_count = "?"

        if intent == "test_one" and endpoint:
            target = f"**{endpoint}** in **{coll_name}**"
        elif intent == "test_all":
            target = f"all **{endpoint_count}** endpoints in **{coll_name}**"
        else:
            target = f"**{coll_name}**"

        confirm = interrupt(f"Got it! I'm ready to run tests against {target}.\n\nShall I proceed and craft the test payloads? (yes / no)")
        
        if any(w in confirm.lower() for w in ["yes", "ok", "sure", "proceed", "go", "yep", "yeah", "y"]):
            return {}  # proceed to crafter
        else:
            return {
                "intent": "aborted",
                "collection_name": None,
                "endpoint_path": None,
                "messages": [{"role": "assistant", "content": "No problem! Let me know when you'd like to run tests. You can say things like:\n- **\"test all the apis\"** — test every collection\n- **\"test JSONPlaceholder API\"** — test a specific collection\n- **\"test POST /posts in JSONPlaceholder API\"** — test a single endpoint"}]
            }
    
    if intent == "test_all_collections" and not state.get("payloads_to_run") and not state.get("needs_human_review"):
        all_collections = registry.get_all()
        total_endpoints = sum(len(c.endpoints) for c in all_collections)
        coll_list = ", ".join(f"**{c.name}** ({len(c.endpoints)})" for c in all_collections)
        
        confirm = interrupt(f"Got it! I'll test **ALL {len(all_collections)} collections** ({total_endpoints} total endpoints):\n{coll_list}\n\nShall I proceed? (yes / no)")
        
        if any(w in confirm.lower() for w in ["yes", "ok", "sure", "proceed", "go", "yep", "yeah", "y"]):
            return {}  # proceed to crafter
        else:
            return {
                "intent": "aborted",
                "messages": [{"role": "assistant", "content": "No problem! Let me know what you'd like to test."}]
            }

    if state.get("needs_human_review"):
        payload_data = json.dumps(state.get("payloads_to_run", []), indent=2)
        res = interrupt(f"I've computed these payloads:\n```json\n{payload_data}\n```\nDoes this look correct?\n- Type **`ok`** to execute\n- Type **`cancel`** to abort\n- Paste **custom JSON** to replace the payload\n- Or ask me anything about the payload!")
        
        if res.lower() == 'cancel':
            return {
                "intent": "aborted", 
                "needs_human_review": False,
                "messages": [{"role": "assistant", "content": "Execution aborted. Let me know what you'd like to do next!"}]
            }

        if res.lower() == 'ok':
            return {"needs_human_review": False}
        
        # Try to parse as JSON (custom payload)
        try:
            new_payloads = json.loads(res)
            return {"payloads_to_run": new_payloads, "needs_human_review": False}
        except:
            pass
        
        # It's a conversational question — answer it via LLM, add to messages,
        # and keep needs_human_review=True so the graph loops back to gate for another interrupt
        try:
            help_res = await llm.ainvoke([
                SystemMessage(content=f"You are an API testing agent. The user is reviewing these payloads:\n{payload_data}\n\nAnswer their question helpfully and concisely. Remind them at the end: reply 'ok' to execute, 'cancel' to abort, or paste custom JSON."),
                HumanMessage(content=res)
            ])
            answer = help_res.content
        except:
            answer = f"Yes, you can paste custom JSON! Format:\n```json\n{payload_data}\n```\nReply 'ok' to execute, 'cancel' to abort, or paste modified JSON."
        
        # Add Q&A to messages and return with needs_human_review=True so gate runs again
        return {
            "needs_human_review": True,
            "messages": [
                {"role": "user", "content": res},
                {"role": "assistant", "content": answer}
            ]
        }

    return {}

async def payload_crafter(state: AgentState) -> dict:
    coll_name = state.get("collection_name")
    endpoint_path = state.get("endpoint_path")
    intent = state.get("intent")
    
    # Analyze conversation for specific payload type requests
    history = ""
    for msg in state.get("messages", [])[-5:]:
        content = msg.get("content", "") if isinstance(msg, dict) else str(msg)
        history += content + " "
    
    is_neg = any(x in history.lower() for x in ["fail", "error", "malicious", "bad", "negative", "invalid"])
    is_edge = any(x in history.lower() for x in ["edge", "boundary", "empty", "null", "large"])
    
    payload_type = "positive"
    if is_neg: payload_type = "negative"
    elif is_edge: payload_type = "edge"

    coll = registry.get_collection(coll_name) if coll_name else None
    
    # For test_all_collections, no single collection needed — we'll iterate all below
    if not coll and intent not in ["test_all_collections"]:
        return {"messages": [{"role": "assistant", "content": f"Error: Collection '{coll_name}' not found. Available: {', '.join(c.name for c in registry.get_all())}"}]}

    from runner.payload import generate_payload_llm
    
    payloads_to_run = []
    
    if intent == "test_one" and endpoint_path:
        for ep in coll.endpoints:
            if ep.path == endpoint_path:
                generated = await generate_payload_llm(ep, payload_type, 1)
                for g in generated:
                    payloads_to_run.append({
                        "endpoint_path": ep.path,
                        "method": ep.method,
                        "full_url": ep.full_url,
                        "headers": ep.headers,
                        "payload": g["payload"],
                        "type": payload_type,
                        "explanation": g["explanation"]
                    })
    elif intent == "test_all":
        import asyncio
        tasks = []
        for ep in coll.endpoints:
            tasks.append(generate_payload_llm(ep, payload_type, 1))
        
        batch_results = await asyncio.gather(*tasks)
        for i, generated in enumerate(batch_results):
            ep = coll.endpoints[i]
            for g in generated:
                payloads_to_run.append({
                    "endpoint_path": ep.path,
                    "method": ep.method,
                    "full_url": ep.full_url,
                    "headers": ep.headers,
                    "payload": g["payload"],
                    "type": payload_type,
                    "explanation": g["explanation"]
                })
    elif intent == "test_all_collections":
        import asyncio
        # Gather all endpoints across ALL collections
        all_endpoints = []
        for collection in registry.get_all():
            for ep in collection.endpoints:
                all_endpoints.append((collection.name, ep))
        
        tasks = [generate_payload_llm(ep, payload_type, 1) for _, ep in all_endpoints]
        batch_results = await asyncio.gather(*tasks)
        
        for i, generated in enumerate(batch_results):
            coll_nm, ep = all_endpoints[i]
            for g in generated:
                payloads_to_run.append({
                    "collection_name": coll_nm,
                    "endpoint_path": ep.path,
                    "method": ep.method,
                    "full_url": ep.full_url,
                    "headers": ep.headers,
                    "payload": g["payload"],
                    "type": payload_type,
                    "explanation": g["explanation"]
                })
    
    return {"payloads_to_run": payloads_to_run, "needs_human_review": True}

async def parallel_executor(state: AgentState) -> dict:
    from executor.http import execute_request
    import asyncio

    payloads = state.get("payloads_to_run", [])
    if not payloads:
        return {"test_results": []}

    tasks = []
    for p in payloads:
        tasks.append(execute_request(
            method=p.get("method", "GET"),
            url=p.get("full_url"),
            headers=p.get("headers"),
            body=p.get("payload")
        ))
    
    raw_responses = await asyncio.gather(*tasks)
    
    results = []
    for i, resp in enumerate(raw_responses):
        payload_entry = payloads[i]
        status = resp.get("status_code", 0)
        
        # Simple verdict logic
        # Positive tests expect 2xx
        # Negative tests might expect 4xx - for now we just flag success/fail based on 2xx
        is_pass = 200 <= status < 300
        
        results.append({
            "collection_name": payload_entry.get("collection_name"),
            "endpoint_path": payload_entry.get("endpoint_path"),
            "method": payload_entry.get("method"),
            "status_code": status,
            "latency_ms": resp.get("latency_ms", 0),
            "verdict": "PASSED ✅" if is_pass else "FAILED ❌",
            "payload": payload_entry.get("payload"),
            "response": resp.get("response_body"),
            "analysis": f"API returned {status}. {'Successful request.' if is_pass else 'Error response received.'}"
        })
        
    return {"test_results": results}

async def response_analyzer(state: AgentState) -> dict:
    session_id = state.get("session_id") or "default"
    db = SessionLocal()
    
    test_results = state.get("test_results", [])
    passed_results = [r for r in test_results if "PASSED" in r.get("verdict", "")]
    failed_results = [r for r in test_results if "FAILED" in r.get("verdict", "")]
    
    passed_count = len(passed_results)
    failed_count = len(failed_results)
    
    header = "### 🚀 Execution Summary\n"
    if failed_count > 0:
        header = "### ⚠️ Execution Complete (with failures)\n"
    elif passed_count == len(test_results):
        header = "### ✅ All Tests Passed\n"

    formatted = f"{header}"
    formatted += f"**Session:** `{session_id}`\n"
    formatted += f"**Total:** {len(test_results)} | **Passed:** {passed_count} | **Failed:** {failed_count}\n\n"

    if failed_count > 0:
        formatted += "#### ❌ Failures\n"
        for idx, r in enumerate(failed_results):
            status = r.get("status_code", "???")
            method = r.get("method", "")
            endpoint = r.get("endpoint_path", "unknown")
            formatted += f"- `[{status}]` **{method}** `{endpoint}`\n"
        formatted += "\n"

    if passed_count > 0:
        formatted += f"#### ✅ Successes ({passed_count})\n"
        # Only list the first 5 successes to avoid clutter
        for r in passed_results[:5]:
            method = r.get("method", "")
            endpoint = r.get("endpoint_path", "unknown")
            formatted += f"- `[2xx]` {method} `{endpoint}`\n"
        if passed_count > 5:
            formatted += f"- ... and {passed_count - 5} more successful results.\n"

    # Persistence to DB remains unchanged (always save everything)
    for idx, r in enumerate(test_results):
        status = r.get("status_code", 0)
        verdict = r.get("verdict", "")
        clean_verdict = verdict.replace("✅", "").replace("❌", "").strip()
        try:
            save_run(db, {
                "session_id": session_id,
                "collection_name": r.get("collection_name") or state.get("collection_name"),
                "endpoint_path": r.get("endpoint_path") or "unknown",
                "method": r.get("method") or "GET",
                "payload_json": json.dumps(r.get("payload", {})),
                "response_json": json.dumps(r.get("response", {})),
                "status_code": status if isinstance(status, int) else 0,
                "latency_ms": r.get("latency_ms", 0),
                "verdict": clean_verdict,
                "analysis": r.get("analysis", "Execution completed.")
            })
        except Exception as e:
            print(f"Failed to save run [{idx+1}]: {e}")
            
    db.close()
    
    footer = "\n---\n"
    if failed_count > 0:
        footer += f"💡 **Insight:** I found some errors. You can ask me to **'analyze the failures'** or **'export report'** for the full log."
    else:
        footer += "🎯 Seamless execution! View the full log in the **Recent Runs** tab or **Export PDF**."
    
    formatted += footer

    return {
        "analysis": "Analyzed successfully.",
        "messages": [{"role": "assistant", "content": formatted}]
    }

async def deep_analyzer(state: AgentState) -> dict:
    results_summary = json.dumps(state.get("test_results", []), indent=2)
    user_query = state.get("messages", [])[-1].get("content", "")
    
    messages = [
        SystemMessage(content=f"You are an API Debugging Expert. You have access to the raw results of the latest test run:\n{results_summary}\n\nAnalyze the results and answer the user's question precisely. If they ask about a failure, explain the status code and potential reason. If they ask about success, explain what was returned."),
        HumanMessage(content=user_query)
    ]
    
    try:
        res = await llm.ainvoke(messages)
        reply = res.content
    except:
        reply = "I'm having trouble analyzing the raw results right now. Please check the PDF report for full details!"
        
    return {"messages": [{"role": "assistant", "content": reply}]}

async def agent_converser(state: AgentState) -> dict:
    # Ground the agent with current API knowledge from the runtime registry!
    api_info = ""
    for coll in registry.get_all():
        api_info += f"- {coll.name}: {len(coll.endpoints)} endpoints\n"
        
    messages_payload = [
        SystemMessage(content=f"You are a strict and professional API Testing Expert. You ONLY discuss API testing, debugging, and report generation for the following collections:\n{api_info}\nIf the user asks for anything else (jokes, general stories, or off-topic questions), you must politely but firmly decline and tell them that you are specialized ONLY for API testing. Always redirect the user back to their API testing tasks.")
    ]
    
    for msg in state.get("messages", []):
        # We handle normal dict-based messages
        role = msg.get("role") if isinstance(msg, dict) else getattr(msg, "type", "user")
        content = msg.get("content", "") if isinstance(msg, dict) else getattr(msg, "content", "")
        
        if role == "user" or role == "human":
            messages_payload.append(HumanMessage(content=content))
        elif role == "assistant" or role == "ai":
            messages_payload.append(AIMessage(content=content))

    try:
        res = await llm.ainvoke(messages_payload)
        reply = res.content
    except Exception as e:
        reply = "Hello! I am ready to test your APIs. Which endpoint would you like to run?"
        
    return {"messages": [{"role": "assistant", "content": reply}]}
