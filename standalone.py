"""Pregame Classic matchup estimates using the Python standard library."""

from __future__ import annotations

import json
import sys
from array import array
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations
from math import fsum, isfinite
from pathlib import Path
from statistics import NormalDist
from zipfile import ZipFile

WEIGHTS = Path(__file__).with_name("weights.zip")
MATCHUP_WEIGHT = 0.75
_CDF = NormalDist().cdf


@dataclass(frozen=True)
class Deck:
    """Supply a legal starting list with canonical Classic card IDs."""

    hero_class: str
    cards: tuple[str, ...]

    def __init__(self, hero_class: str, cards: Iterable[str]):
        if isinstance(cards, str):
            raise ValueError("Supply the 30 card IDs individually")
        ids = tuple(cards)
        if len(ids) != 30 or not all(isinstance(c, str) and c for c in ids):
            raise ValueError("Expected 30 nonempty starting card IDs")
        if max(Counter(ids).values()) > 2:
            raise ValueError("At most two copies of each card are supported")
        object.__setattr__(self, "hero_class", hero_class.upper().removeprefix("HERO_"))
        object.__setattr__(self, "cards", tuple(sorted(ids)))


@dataclass(frozen=True)
class Prediction:
    """All values use the first player's perspective."""

    deck_win: float | None
    edge: float
    supported_copies: tuple[int, int]

    @property
    def matchup_win(self) -> float:
        """Equal known skills, ignoring draws and general deck quality."""
        return _CDF(self.edge)


@dataclass(frozen=True)
class _Features:
    indices: tuple[int, ...]
    offset: float
    supported: int

    @property
    def confidence(self):
        return min(1.0, max(0.0, (self.supported - 10) / 12))


def _read(archive: ZipFile, key: str, size: int) -> array:
    name = key + ".f64"
    if archive.getinfo(name).file_size != 8 * size:
        raise ValueError(f"Unexpected size for {name}")
    values = array("d")
    values.frombytes(archive.read(name))
    if sys.byteorder != "little":
        values.byteswap()
    if not all(map(isfinite, values)):
        raise ValueError(f"Invalid coefficient in {name}")
    return values


def _matrix(archive: ZipFile, key: str, n: int, sign: int) -> list[array]:
    # Expand the strictly upper triangular coefficients once at load time.
    data = iter(_read(archive, key, n * (n - 1) // 2))
    rows = [array("d", [0.0]) * n for _ in range(n)]
    for i, j in combinations(range(n), 2):
        rows[i][j] = value = next(data)
        rows[j][i] = sign * value
    return rows


class Matchups:
    """Load once and score pairs of decks without a database or engine."""

    def __init__(self, path: Path = WEIGHTS):
        with ZipFile(path) as archive:
            spec = json.loads(archive.read("features.json"))
            classes, cards = spec["classes"], spec["cards"]
            if any(
                not names
                or len(set(names)) != len(names)
                or not all(isinstance(v, str) and v for v in names)
                for names in (classes, cards)
            ):
                raise ValueError("Invalid feature names")
            self._heroes = {h: i for i, h in enumerate(classes)}
            self._cards = {c: i + len(classes) for i, c in enumerate(cards)}
            n = len(classes) + 2 * len(cards)
            self._support = spec["support"]
            if (
                len(self._support) != n
                or any(v not in (0, 1) for v in self._support)
                or any(self._support[: len(classes)])
            ):
                raise ValueError("Invalid copy support")
            self._offset = _read(archive, "offset", n)
            self._interaction = _matrix(archive, "interaction", n, -1)
            self._strength = _read(archive, "strength", n)
            self._synergy = _matrix(archive, "synergy", n, 1)

    def _encode(self, deck: Deck) -> _Features:
        if deck.hero_class not in self._heroes:
            raise ValueError(f"Unknown hero class {deck.hero_class}")
        indices = [self._heroes[deck.hero_class]]
        for card, count in Counter(deck.cards).items():
            first = self._cards.get(card)
            if first is not None:
                indices.append(first)
                if count == 2:
                    indices.append(first + len(self._cards))
        return _Features(
            tuple(indices),
            fsum(self._offset[i] for i in indices),
            sum(self._support[i] for i in indices),
        )

    def _pairing(self, a: _Features, b: _Features) -> float:
        if a.indices == b.indices:
            return 0.0
        effect = fsum(self._interaction[i][j] for i in a.indices for j in b.indices)
        return effect + (a.offset - b.offset)

    def _quality(self, x: _Features) -> float:
        return fsum(self._strength[i] for i in x.indices) + fsum(
            self._synergy[i][j] for i, j in combinations(x.indices, 2)
        )

    def edge(self, left: Deck, right: Deck) -> float:
        """Probit offset for TrueSkill. Overall deck strength stays out of the update."""
        a, b = self._encode(left), self._encode(right)
        return MATCHUP_WEIGHT * (a.confidence * b.confidence) * self._pairing(a, b)

    def predict(self, left: Deck, right: Deck) -> Prediction:
        """Return the full deck forecast alongside the separate rating offset."""
        a, b = self._encode(left), self._encode(right)
        confidence = a.confidence * b.confidence
        pairing = self._pairing(a, b)
        full = _CDF(self._quality(a) - self._quality(b) + pairing) if confidence else None
        return Prediction(full, MATCHUP_WEIGHT * confidence * pairing, (a.supported, b.supported))
