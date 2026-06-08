from app.agent.prompts import (
    default,
    domain_model,
    requirement,
    state_machine,
    gsn,
    eol_reference,
)

_BASE = {
    "default": default.PROMPT,
    "domain-model": domain_model.PROMPT,
    "requirement": requirement.PROMPT,
    "state-machine": state_machine.PROMPT,
    "gsn": gsn.PROMPT,
}
_WITH_SYSML_EOL = {"domain-model", "requirement", "state-machine"}
_WITH_GSN_EOL = {"gsn"}


def build_system_prompt(mode: str, context_info: str) -> str:
    base = _BASE.get(mode, _BASE["default"])
    if mode in _WITH_SYSML_EOL:
        base += "\n\n" + eol_reference.EOL_SYSML_REFERENCE
    elif mode in _WITH_GSN_EOL:
        base += "\n\n" + eol_reference.EOL_GSN_REFERENCE
    return f"{base}\n\n{context_info}"
