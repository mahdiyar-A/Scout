from dataclasses import dataclass, field
from typing import Any, Callable
from scout.config import load_settings
from scout.llm import BudgetGuard, Router
from scout.playbooks import load_playbooks
from scout.schemas import RunTrace
from scout.tools.cache import Cache

@dataclass
class RunContext:
    settings: dict[str, Any] = field(default_factory=load_settings)
    trace: RunTrace = field(default_factory=RunTrace)
    cache: Cache = field(default_factory=Cache)
    playbooks: dict[str, dict[str, Any]] = field(default_factory=load_playbooks)
    log: Callable[[str], None] = print
    guard: BudgetGuard = field(init=False)
    router: Router = field(init=False)
    def __post_init__(self) -> None:
        self.guard = BudgetGuard(self.settings['budgets'], self.trace)
        self.router = Router(self.settings, self.guard)
