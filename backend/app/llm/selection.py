"""Which LLM to use: the selection rules and the saved result."""

import json
from dataclasses import dataclass, field, replace

from app.config import Settings

NEAR_TIE_POINTS = 2.0
SIMILAR_LATENCY = 0.10
MAX_FAILURE_RATE = 0.10


@dataclass(frozen=True)
class ModelScore:
    model: str
    total: float
    median_latency: float
    failure_rate: float
    invented_citation: bool

    @property
    def disqualified(self) -> bool:
        return self.failure_rate > MAX_FAILURE_RATE or self.invented_citation


class NoUsableModelError(RuntimeError):
    pass


def select_model(first: ModelScore, second: ModelScore, tie_default: str) -> tuple[str, str]:
    """Return (winner, fallback). `tie_default` wins when score and latency are both close."""
    if first.disqualified and second.disqualified:
        raise NoUsableModelError("both LLM candidates were disqualified")
    if first.disqualified or second.disqualified:
        winner, loser = (second, first) if first.disqualified else (first, second)
        return winner.model, loser.model
    if abs(first.total - second.total) > NEAR_TIE_POINTS:
        winner, loser = sorted((first, second), key=lambda s: -s.total)
        return winner.model, loser.model
    fast, slow = sorted((first, second), key=lambda s: s.median_latency)
    similar = slow.median_latency <= fast.median_latency * (1 + SIMILAR_LATENCY)
    if similar and slow.model == tie_default:
        return slow.model, fast.model
    return fast.model, slow.model


@dataclass(frozen=True)
class ModelChoice:
    primary: str
    fallback: str
    methods: dict[str, str] = field(default_factory=dict)
    problem: str | None = None
    by_task: dict[str, tuple[str, ...]] = field(default_factory=dict)  # tasks that others do first


def load_choice(settings: Settings) -> ModelChoice:
    """An explicit LLM_MODEL wins; otherwise use the file written by compare_llms.py."""
    others = [*settings.llm_candidates, settings.llm_reserve_model]
    if settings.llm_model != "auto":
        fallback = next((model for model in others if model != settings.llm_model), "")
        choice = ModelChoice(settings.llm_model, fallback)
    elif (path := settings.model_selection_path).exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        choice = ModelChoice(saved["winner"], saved["fallback"], saved.get("methods", {}))
    else:
        choice = ModelChoice(others[0], others[1], problem="model selection has not been run")
    by_task = {
        "grade_documents": [settings.llm_grading_model],
        "verify": settings.llm_checking_model,
        # It sees the objection of the checker, so it need not find the slip itself.
        "judge_objections": [choice.primary, *settings.llm_checking_model[-1:]] if settings.llm_checking_model else [],
        # The writer would only make the same slip again, and the first checking model thinks too long for one word.
        "own_words": settings.llm_checking_model[::-1],
        # Another model remembers other hadiths, and one of the two is usually quick. If it does not answer, the
        # small one is asked, since the main model would only name the same ones again.
        "recall_again": (*settings.llm_checking_model[-1:], settings.llm_grading_model),
        # The main model chooses clearly better (eval/search.md), in about 2 seconds. The second checking model
        # only helps out. The first one refuses nearly every call.
        "choose_hadiths": [choice.primary, *settings.llm_checking_model[-1:]] if settings.llm_checking_model else [],
    }
    named = {task: tuple(filter(None, models)) for task, models in by_task.items()}
    return replace(choice, by_task={task: models for task, models in named.items() if models})
