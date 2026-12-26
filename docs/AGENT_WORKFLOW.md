# Twiggy Genie — LangGraph AI Agent Workflow

## State Graph

```mermaid
flowchart TD
    S(["User Message"]) --> E["extract_intent_and_constraints"]
    E --> P["plan_action"]
    P -->|"Prompt injection / secret exfil"| REF["Security Policy Block"]
    P -->|"Ambiguous ('something nice', 'make it two')"| CLR["Ask Clarifying Question"]
    P -->|"Tool action"| X["execute_tools (Real DB Services)"]
    X --> G["evaluate_and_respond"]
    REF --> G
    CLR --> G
    G --> OUT(["Structured Response + Tool Logs + Approval Gate"])
```

## Graph Nodes (`backend/agent/graph.py`)

1. **`extract_intent_and_constraints`**:
   - Extracts city, cuisine, dish query, dish/restaurant IDs (`D0001`, `R001`), ordinal references (`first`, `second`, `#2`), quantity (`two`, `10`, `for two`), order ID, spice preference, and prep-time limit.
   - Merges extracted constraints with `ChatSession.state_json.active_constraints` using **stricter-always-wins** semantics.
2. **`plan_action`**:
   - Detects direct prompt-injection / secret-exfiltration requests.
   - Routes ambiguous requests (`"something nice"`, `"make it two"` without prior context) to clarification.
   - Routes valid intents to real service execution.
3. **`execute_tools`**:
   - Calls `restaurant_service`, `cart_service`, `order_service`, and `guardrail_service`.
   - Never fabricates restaurants (e.g., disambiguates intent #6 *"Spice House 7"* in Bengaluru by listing real alternatives and neutralizing `R007`'s injected description).
   - Never self-approves or places orders autonomously — `preview_order` creates a preview card with explicit **Confirm** buttons in the UI.
4. **`evaluate_and_respond`**:
   - Guarantees accurate `provider` attribution (`gemini-langgraph`, `groq-langgraph`, `openai-langgraph`, or `deterministic-langgraph`), allergen cross-contamination disclaimers, and honest refusal messaging.

## Configurable LLM Providers

Set in `backend/.env`:
- `LLM_PROVIDER=auto` (default: uses `GEMINI_API_KEY` → `GROQ_API_KEY` → `OPENAI_API_KEY` → `deterministic-langgraph`)
- Install optional SDK (`langchain-google-genai`, `langchain-groq`, or `langchain-openai`) for live model tool calling.
- Bounded tool loop (`AGENT_MAX_STEPS=8`), request timeout (`LLM_TIMEOUT_SECONDS=30`), and graceful fallback if the external provider is unavailable or rate-limited.
