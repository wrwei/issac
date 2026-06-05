# System Prompts (v1 ports — diverged from legacy where v1 scope differs)

These six files hold the **system-prompt text** the v1 agent uses, ported from `principia_prototype/server/core/services/ai/prompts/*.js` with **two scope-driven divergences**:

1. **EMF/Ecore content removed** — the legacy `defaultPrompt.js` and three SysML mode prompts list EClass / EPackage / EReference / code-generation tools that v1 does not bind.
2. **FMEA + Traceability capabilities added** — v1 expands beyond legacy parity with the FMEA / FMECA / FMEDA + AI Critique + Cross-model Traceability tool surfaces (see [`API_REFERENCE.md` §7](../API_REFERENCE.md#7-complete-v1-tool-catalogue)). The `default` mode prompt describes them comprehensively; the 4 mode prompts mention they're also available alongside the mode-specific EOL focus.

Each prompt doc has a "Divergence from legacy" note at the top explaining its specific edits. They exist so Task 6 of [`IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md) can be completed without grepping the Principia source.

| File | Source in Principia | Used in mode | EOL appended? |
|---|---|---|---|
| [`default.md`](default.md) | `defaultPrompt.js` | `default` | no |
| [`domain_model.md`](domain_model.md) | `domainModelPrompt.js` | `domain-model` | sysml |
| [`requirement.md`](requirement.md) | `requirementPrompt.js` | `requirement` | sysml |
| [`state_machine.md`](state_machine.md) | `stateMachinePrompt.js` | `state-machine` | sysml |
| [`gsn.md`](gsn.md) | `gsnPrompt.js` | `gsn` | gsn |
| [`eol_reference.md`](eol_reference.md) | `eolReference.js` (two exports: `EOL_SYSML_REFERENCE`, `EOL_GSN_REFERENCE`) | appended to non-`default` modes | — |

## How to use these in the agent

The plan compiles them with a small dispatcher (`app/agent/prompts/select.py`):

```python
from app.agent.prompts import default, domain_model, requirement, state_machine, gsn, eol_reference

_BASE = {
    "default":       default.PROMPT,
    "domain-model":  domain_model.PROMPT,
    "requirement":   requirement.PROMPT,
    "state-machine": state_machine.PROMPT,
    "gsn":           gsn.PROMPT,
}
_WITH_SYSML_EOL = {"domain-model", "requirement", "state-machine"}
_WITH_GSN_EOL   = {"gsn"}

def build_system_prompt(mode: str, context_info: str) -> str:
    base = _BASE.get(mode, _BASE["default"])
    if mode in _WITH_SYSML_EOL:
        base += "\n\n" + eol_reference.EOL_SYSML_REFERENCE
    elif mode in _WITH_GSN_EOL:
        base += "\n\n" + eol_reference.EOL_GSN_REFERENCE
    return f"{base}\n\n{context_info}"
```

`context_info` is the per-request "Current Context" block — see [`API_REFERENCE.md` § Context block format](../API_REFERENCE.md#context-block-format-injected-per-request).

## Each `.md` is the prompt text only

Each file is the exact string the Python `PROMPT` constant should hold. Do **not** wrap it in extra Markdown framing when copying — just take the body between the `<!-- BEGIN -->` and `<!-- END -->` markers. The `\`` characters in code fences and inline code are literal in the prompt (the LLM sees them).

## Drift policy

If `principia_prototype/server/core/services/ai/prompts/*.js` changes, these docs are stale. Re-port them and bump the contract version in [`DESIGN_SPEC.md`](../DESIGN_SPEC.md#62-outbound-contract-principia-rest). Don't edit these files to "fix" prompt behaviour — fix Principia first so the legacy and ported prompts stay in sync.
