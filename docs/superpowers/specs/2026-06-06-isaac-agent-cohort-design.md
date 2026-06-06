# Isaac Agent Cohort — Design Spec

**Date:** 2026-06-06
**Status:** Approved (design); supersedes the single-agent topology in `docs/DESIGN_SPEC.md` §3/§5
**Topic:** Re-frame Isaac from a **single LangGraph agent holding all ~43 tools** into a **cohort of specialist agents** — one per Principia tool-product — coordinated by an LLM **supervisor** that routes and merges.

---

## 1. Why

The single-agent design binds all ~43 v1 tools onto one LLM. The original docs work *around* the
~50–100-tool selection-accuracy boundary by going hybrid (direct REST for narrow surfaces, EOL for
wide ones). A cohort solves the same problem **structurally**: partition the 43 tools across five
specialists so no single LLM context ever sees more than 25 tools, and each specialist carries only
its own domain prompt. It also makes the system **extensible** — a new product surface (CAE,
Digital Twin, Ecore) becomes a drop-in specialist rather than more tools crammed onto one agent.

**Decisions locked during brainstorming (2026-06-06):**

| # | Decision | Choice |
|---|----------|--------|
| C1 | Granularity | **Per Principia tool-product** — one specialist per user-facing tool/editor surface |
| C2 | Routing | **LLM supervisor** reads each turn, delegates to one or more specialists, merges, replies |
| C3 | Mechanism | **Approach A — hierarchical supervisor + specialist subgraphs** (canonical LangGraph multi-agent) |
| C4 | v1 scope | **Unchanged (43 tools)**, reorganised under specialists; cohort documented as extensible for future specialists |
| C5 | Mode field | The inbound `mode` is a **routing hint** to the supervisor (fast-path for single-domain turns); `default` lets the supervisor choose freely |

Everything from the original `DESIGN_SPEC.md` that is **not** topology — LangGraph, DeepSeek,
JWT passthrough, Node proxy + `/ai/eol`, MongoDB checkpointer, contract/mock boundary,
copy-at-release integration — is **retained unchanged**.

---

## 2. Cohort Topology

```
                     user's JWT travels the whole way ►
 Frontend ──/ai/chat──► Node proxy ──/ai/chat──► Isaac (FastAPI + LangGraph)
                                                        │
                                            ┌───────────▼────────────┐
                                            │   Supervisor graph      │
                                            │  (LLM router + merge)   │
                                            └───────────┬────────────┘
                                delegate (Command/handoff) │  results
            ┌──────────────┬──────────────┬───────────────┼───────────────┐
            ▼              ▼              ▼               ▼               ▼
      Projects agent  Reliability     Traceability    Modelling       Assurance
       (3 tools)      /FMEA agent      agent          /SysML agent    /GSN agent
                      (25 tools)       (13 tools)     (run_eol_sysml) (run_eol_gsn)
            └──────────────┴──────────────┴───────────────┴───────────────┘
                       each specialist = its own agent⇄tools subgraph;
                       all reach Principia only via PrincipiaClient (forwarded JWT)
```

**Components**

- **Supervisor** — top-level LangGraph node. Reads the conversation, decides which specialist(s)
  to delegate to, hands off, and synthesizes the final user-facing reply. Holds **no domain
  tools** — only handoff tools (one per specialist). Sees ~5 tools, never 43.
- **Five v1 specialists**, each a self-contained `agent ⇄ tools` subgraph:

  | Specialist | Tools | Source | Prompt (existing mode) |
  |---|---|---|---|
  | **Projects** | 3 (`create_project`, `get_project`, `list_projects`) | REST (table-driven) | `default` (project ops) |
  | **Reliability / FMEA** | 25 (Model/Row/ComponentProfile/Review/Export) | REST (table-driven) | new FMEA prompt |
  | **Traceability** | 13 | REST (table-driven) | new Traceability prompt |
  | **Modelling / SysML** | `run_eol_sysml` | EOL → `/ai/eol` | `domain-model` / `requirement` / `state-machine` |
  | **Assurance / GSN** | `run_eol_gsn` | EOL → `/ai/eol` | `gsn` |

- **Extensibility:** a specialist is `(name, system_prompt, tool_subset)`. Future CAE / Digital-Twin
  / Ecore specialists are registry drop-ins — no supervisor surgery.

Total v1 capability surface is unchanged (43 tools); they are partitioned so no single LLM context
exceeds 25 tools.

---

## 3. LangGraph Mechanics (Approach A)

### 3.1 Specialist subgraph (built by a factory)

```python
def build_specialist(name, system_prompt, tools, model):
    bound = model.bind_tools(tools)
    # standard two-node loop: agent ⇄ ToolNode, conditional edge on tool_calls
    # compiled WITHOUT its own checkpointer — the parent supervisor owns the thread
    return compiled_subgraph   # .ainvoke({"messages": [...]})
```

Each specialist is exactly today's two-node loop, bound to **only** its domain tools and prefixed
with its domain system prompt. The loop is reused five times instead of once.

### 3.2 Supervisor graph

```
START → supervisor(LLM)
        │  emits handoff tool-call → Command(goto="fmea" | "traceability" | ...)
        ▼
   specialist node (runs subgraph, returns its messages)
        │  add_messages merges specialist output into shared state
        ▼
   back to supervisor → delegate again (cross-domain) OR compose final reply → END
```

- Supervisor tools are **handoff tools** (`delegate_to_fmea`, `delegate_to_traceability`, …)
  generated from the specialist registry — the supervisor sees ~5 tools.
- **Multi-domain turns** work: delegate to FMEA → get result → delegate to Traceability → merge.
- **Routing fast-path:** the inbound `mode` is passed to the supervisor as a strong hint
  ("user is in GSN mode — prefer the Assurance/GSN specialist"), so single-domain turns delegate
  in one hop. `default` mode lets the supervisor choose freely.
- **Recursion limit** bounds the whole cohort (supervisor hops + each specialist's inner loop);
  set a cohort-level limit ≈ **15** (up from 10, since there is now an outer loop).

### 3.3 Testability

- Each specialist subgraph tests in isolation with a stub LLM (as the current Task 8 does).
- The supervisor tests with a stub LLM emitting scripted handoffs.
- The full cohort tests against `mock-principia` end-to-end.

---

## 4. Shared State, JWT, Checkpointer

**One thread, one shared message history.** The supervisor owns the conversation `thread_id` and
the MongoDB checkpointer (unchanged). Specialist subgraphs compile **without** their own
checkpointer — they run as nodes inside the supervisor graph and read/write the shared `messages`
channel via `add_messages`. One `/ai/chat` turn = one checkpointed thread, regardless of how many
specialists it touches. `threadId` conversation memory is preserved exactly.

**State shape** grows by two fields:

```python
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    jwt: str            # opaque pass-through; never logged, never an LLM-visible arg
    mode: str           # routing hint for the supervisor
    # active_specialist (optional, telemetry/trace)
```

**JWT passthrough is unchanged and still airtight.** The JWT enters in request state, is injected
into `PrincipiaClient` headers inside *every* specialist's tools, and is never surfaced to any LLM
(supervisor or specialist) as a tool argument. The supervisor never calls Principia directly —
only specialists do, through the same client. The cohort can do exactly what the user can do,
nothing more.

**Per-request wiring** (`/ai/chat` handler): build one `PrincipiaClient(node_url, jwt)`; pass it
to the specialist factory so all subgraphs share it; build the supervisor graph over the specialist
registry; invoke with `{"configurable": {"thread_id": ...}, "recursion_limit": 15}`.

---

## 5. App Layout Changes

```
app/agent/
├── state.py            # AgentState (+ jwt, mode)
├── llm.py              # build_llm() — unchanged
├── supervisor.py       # NEW: build_supervisor(specialists, model) → compiled StateGraph
├── specialists.py      # NEW: build_specialist() factory + SPECIALIST_REGISTRY
│                        #      (name, prompt, tool-subset selector, handoff tool)
├── graph.py            # build_specialist subgraph loop (the old two-node loop, now reused)
└── prompts/            # default / domain_model / requirement / state_machine / gsn — map 1:1 to specialists
app/tools/
├── specs.py / factory.py / project_tools.py / eol_tools.py   # unchanged
└── registry.py         # now exposes tools GROUPED BY specialist, not one flat list
```

The contract, mock, REST/EOL tool definitions, and prompt bodies are **topology-agnostic and
unchanged**. Only the agent-assembly layer changes.

---

## 6. Acceptance (additions to original §9)

- Supervisor routes single-domain turns to the correct specialist using the `mode` hint
  (gsn→Assurance, domain-model/requirement/state-machine→Modelling, etc.).
- Cross-domain turn (`default` mode) delegates to ≥2 specialists and merges into one reply.
- Each specialist is bound to **only** its tool subset (assert tool counts per specialist:
  Projects 3, FMEA 25, Traceability 13, SysML 1, GSN 1).
- Cohort-level recursion limit bounds runaway supervisor↔specialist loops.
- JWT never logged / never exposed to supervisor or specialist LLMs.
- One checkpointed thread per `/ai/chat` turn across all specialists touched.
- All original acceptance criteria (43 tools callable against the mock, contract conformance,
  smoke E2E) still hold.

---

## 7. Doc-Revision Plan (this change)

Capability set + contract unchanged ⇒ `API_REFERENCE.md`, `api/*`, and `prompts/*` bodies stay valid.

- **`docs/DESIGN_SPEC.md`** — rewrite §1 (cohort framing), §2 (add C1–C5 decisions), §3 (cohort
  diagram), §5 (supervisor + specialist factory + registry; updated `app/agent/` tree), §5.2 (tools
  grouped per specialist), §9 (cohort acceptance), §11/§12 (future specialists as extensibility).
- **`docs/IMPLEMENTATION_PLAN.md`** — split Task 7 (flat registry) + Task 8 (single graph) into:
  per-specialist tool grouping → specialist subgraph factory (stub-LLM test) → registry + handoff
  tools → supervisor graph (scripted-handoff test) → wire `/ai/chat` over the supervisor. Update
  file-structure block, Task 9 (invoke supervisor; thread mode/jwt; recursion 15). Tasks 1–6,
  10–12 essentially unchanged.
- **`docs/README.md`** — update the "what this repo is" paragraph and "v1 scope" framing to
  "supervisor + 5 specialists over 43 tools"; read-order and tables unchanged.

---

## 8. Out of Scope / Retained from original

- No change to: LangGraph choice, DeepSeek provider, JWT passthrough, Node proxy + `/ai/eol`,
  copy-at-release integration, contract/mock boundary, non-streaming v1.
- EMF/Ecore tools, `create_metamodel`, `list_generated_services` remain excluded from v1
  (future Ecore specialist when the backend stabilises).
- Pure swarm/handoff (no supervisor) and flat deterministic routing were considered and rejected
  (C2/C3).
```
