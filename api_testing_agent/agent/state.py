from typing import TypedDict, Annotated, List, Dict, Any, Optional
import operator

def append_to_list(current: list, new: list):
    return current + new if current else new

class AgentState(TypedDict):
    session_id: str
    user_id: str
    messages: Annotated[List[Dict[str, Any]], append_to_list] # conversation history
    
    intent: Optional[str]               # 'test_all', 'test_one', 'why_failed', 'export'
    endpoint_path: Optional[str]        # specific endpoint
    collection_name: Optional[str]
    
    missing_info: Optional[List[str]]   # e.g., ['base_url', 'auth_token']
    
    payloads_to_run: List[Dict[str, Any]] # e.g. [{"payload": {}, "type": "positive"}]
    test_results: Annotated[List[Dict[str, Any]], append_to_list]
    
    analysis: Optional[str]
    
    # Flags for loops and branching
    needs_human_review: bool
    destructive_method: bool
    retry_count: int
