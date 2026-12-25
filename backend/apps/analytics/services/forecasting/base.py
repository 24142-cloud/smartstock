"""The ``Forecaster`` interface every candidate model implements."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any, ClassVar

import numpy as np


@dataclass(frozen=True)
class SeriesContext:
    """What a model may know about the series besides its values: the Monday of each
    observed week (oldest first) and the product's unit price."""

    weeks: tuple[date, ...]
    unit_price: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def future_weeks(self, steps: int) -> list[date]:
        """The Mondays of the ``steps`` weeks after the last observed one."""
        last = self.weeks[-1]
        return [last + timedelta(weeks=step + 1) for step in range(steps)]

    def head(self, length: int) -> SeriesContext:
        """The context of the first ``length`` weeks (a training window)."""
        return SeriesContext(self.weeks[:length], self.unit_price, self.extra)


class Forecaster(ABC):
    """A weekly demand model: ``fit`` on the history, ``predict`` the next weeks.

    ``name`` is the stored identifier (``Forecast.model_name``); ``params`` are the
    hyperparameters, chosen from ``grid()`` by the time-series cross-validation.
    """

    name: ClassVar[str]
    #: Fewest weeks of history the model needs to be fitted.
    min_history: ClassVar[int] = 1

    def __init__(self, **params: Any) -> None:
        self.params: dict[str, Any] = params

    @classmethod
    def grid(cls) -> list[dict[str, Any]]:
        """The small hyperparameter grid tuned inside the time-series CV."""
        return [{}]

    @abstractmethod
    def fit(self, y: np.ndarray, context: SeriesContext) -> Forecaster:
        """Learn from ``y`` (weekly demand, oldest first, no missing week)."""

    @abstractmethod
    def predict(self, steps: int) -> np.ndarray:
        """Demand of the ``steps`` weeks after the fitted history (never negative)."""

    def feature_importances(self) -> dict[str, float] | None:
        """Share of each feature in the predictions (ML models only)."""
        return None
