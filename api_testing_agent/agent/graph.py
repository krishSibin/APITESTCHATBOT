from langgraph.graph import StateGraph, START, END
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.constants import Send
import sqlite3
from agent.state import AgentState
from agent.nodes import (
    intent_parser, info_checker, human_gate, payload_crafter,
    parallel_executor, response_analyzer, agent_converser, deep_analyzer
)

workflow = StateGraph(AgentState)

workflow.add_node("intent", intent_parser)
workflow.add_node("checker", info_checker)
workflow.add_node("gate", human_gate)
workflow.add_node("crafter", payload_crafter)
workflow.add_node("executor", parallel_executor)
workflow.add_node("analyzer", response_analyzer)
workflow.add_node("converser", agent_converser)
workflow.add_node("deep_analyzer", deep_analyzer)

workflow.add_edge(START, "intent")
workflow.add_edge("intent", "checker")
workflow.add_edge("checker", "gate")

def route_after_gate(state: AgentState):
    if state.get("intent") == "aborted":
        return END
    if state.get("intent") in ["info", "export"]:
        return "converser"
    if state.get("intent") == "deep_dive":
        return "deep_analyzer"
    # If still needs human review, loop back to gate
    if state.get("needs_human_review"):
        return "gate"
    # if missing info, go back to checking
    if state.get("missing_info"):
        return "checker"
    if state.get("payloads_to_run"):
        return "executor"
    # If intent is test and user confirmed (no flags set), craft payloads
    if state.get("intent") in ["test_all", "test_one", "test_all_collections", "retest"]:
        return "crafter"
    return "converser"

workflow.add_conditional_edges("gate", route_after_gate, ["checker", "executor", "crafter", "converser", "deep_analyzer", "gate", END])

# After crafter, we want human review, so back to gate
workflow.add_edge("crafter", "gate")

# After execution, route based on errors/status codes
def route_after_exec(state: AgentState):
    has_500 = any(r.get("status_code", 200) >= 500 for r in state.get("test_results", []))
    if has_500 and state.get("retry_count", 0) < 3:
        # payload refiner loop
        return "crafter" 
    
    return "analyzer"

workflow.add_conditional_edges("executor", route_after_exec, ["crafter", "analyzer"])
workflow.add_edge("analyzer", END)
workflow.add_edge("converser", END)
workflow.add_edge("deep_analyzer", END)

