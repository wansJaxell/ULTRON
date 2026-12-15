"""Ajan olayları: oturumun beyinden (yerel ULTRON ya da yardımcı) beklediği ortak dil."""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class AgentEvent:
    kind: str  # "text" | "tool_start" | "tool_end"
    text: str = ""
    call_id: str = ""
    tool: str = ""
    args: dict = field(default_factory=dict)
    ok: bool = True
