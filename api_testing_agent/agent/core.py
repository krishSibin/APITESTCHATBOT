import json
from groq import AsyncGroq
from config import GROQ_API_KEY
from agent.memory import load_session, save_session
from agent.prompts import SYSTEM_PROMPT
from agent.tools import TOOLS, dispatch_tool

client = AsyncGroq(api_key=GROQ_API_KEY)

async def run_agent_turn(user_id: str, session_id: str, message: str) -> str:
    history = load_session(session_id)
    if not history:
        history = [{"role": "system", "content": SYSTEM_PROMPT}]
        
    history.append({"role": "user", "content": message})
    
    for _ in range(5):
        try:
            response = await client.chat.completions.create(
                model="llama-3.3-70b-versatile",
                messages=history,
                tools=TOOLS,
                tool_choice="auto",
                temperature=0.2
            )
        except Exception as e:
            return f"Error connecting to Groq: {e}"
            
        msg = response.choices[0].message
        
        if getattr(msg, "tool_calls", None):
            history.append({
                "role": "assistant",
                "tool_calls": [t.model_dump() for t in msg.tool_calls],
                "content": msg.content
            })
            for tool_call in msg.tool_calls:
                func_name = tool_call.function.name
                func_args = json.loads(tool_call.function.arguments)
                result = await dispatch_tool(func_name, func_args)
                
                history.append({
                    "tool_call_id": tool_call.id,
                    "role": "tool",
                    "name": func_name,
                    "content": json.dumps(result)
                })
        else:
            history.append({"role": "assistant", "content": msg.content})
            save_session(session_id, history)
            return msg.content or "Done"
            
    save_session(session_id, history)
    return "Reached maximum tool execution loops."
