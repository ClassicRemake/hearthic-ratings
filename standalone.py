"""Stateless 1v1 TrueSkill updates for two complete Classic starting decks."""

from __future__ import annotations

import argparse
import json
import sys
from array import array
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from functools import cache
from itertools import combinations
from math import erfc, exp, floor, fsum, isfinite, pi, sqrt
from pathlib import Path
from statistics import NormalDist
from zipfile import BadZipFile, ZipFile

__all__ = [
    "Deck",
    "Forecast",
    "Matchups",
    "Prediction",
    "Rating",
    "TrueSkill",
    "Update",
    "predict_match",
    "rate_match",
    "rating_change",
    "rating_update",
]

WEIGHTS = Path(__file__).with_name("weights.zip")
MATCHUP_WEIGHT = 0.75
_CDF = NormalDist().cdf

# Constructed Classic ID suffixes grouped by class. Check legality separately
# from the model's coverage of individual cards.
_CARD_CLASS = {
    "VAN_" + key: hero
    for hero, keys in {
        "DRUID": """
            CS2_005 CS2_007 CS2_008 CS2_009 CS2_011 CS2_012 CS2_013 CS2_232 EX1_154 EX1_155
            EX1_158 EX1_160 EX1_161 EX1_164 EX1_165 EX1_166 EX1_169 EX1_173 EX1_178 EX1_570
            EX1_571 EX1_573 EX1_578 NEW1_007 NEW1_008
        """,
        "HUNTER": """
            CS2_084 CS2_237 DS1_070 DS1_175 DS1_178 DS1_183 DS1_184 DS1_185 DS1_188 EX1_531
            EX1_533 EX1_534 EX1_536 EX1_537 EX1_538 EX1_539 EX1_543 EX1_544 EX1_549 EX1_554
            EX1_609 EX1_610 EX1_611 EX1_617 NEW1_031
        """,
        "MAGE": """
            CS2_022 CS2_023 CS2_024 CS2_025 CS2_026 CS2_027 CS2_028 CS2_029 CS2_031 CS2_032
            CS2_033 EX1_274 EX1_275 EX1_277 EX1_279 EX1_287 EX1_289 EX1_294 EX1_295 EX1_559
            EX1_594 EX1_608 EX1_612 NEW1_012 tt_010
        """,
        "NEUTRAL": """
            CS1_042 CS1_069 CS2_117 CS2_118 CS2_119 CS2_120 CS2_121 CS2_122 CS2_124 CS2_125
            CS2_127 CS2_131 CS2_141 CS2_142 CS2_146 CS2_147 CS2_150 CS2_151 CS2_155 CS2_161
            CS2_162 CS2_168 CS2_169 CS2_171 CS2_172 CS2_173 CS2_179 CS2_181 CS2_182 CS2_186
            CS2_187 CS2_188 CS2_189 CS2_196 CS2_197 CS2_200 CS2_201 CS2_203 CS2_213 CS2_221
            CS2_222 CS2_226 CS2_227 CS2_231 DS1_055 EX1_001 EX1_002 EX1_004 EX1_005 EX1_006
            EX1_007 EX1_008 EX1_009 EX1_010 EX1_011 EX1_012 EX1_014 EX1_015 EX1_016 EX1_017
            EX1_019 EX1_020 EX1_021 EX1_023 EX1_025 EX1_028 EX1_029 EX1_032 EX1_033 EX1_043
            EX1_044 EX1_045 EX1_046 EX1_048 EX1_049 EX1_050 EX1_055 EX1_057 EX1_058 EX1_059
            EX1_062 EX1_066 EX1_067 EX1_076 EX1_080 EX1_082 EX1_083 EX1_085 EX1_089 EX1_093
            EX1_095 EX1_096 EX1_097 EX1_100 EX1_102 EX1_103 EX1_105 EX1_110 EX1_112 EX1_116
            EX1_162 EX1_170 EX1_249 EX1_283 EX1_284 EX1_298 EX1_390 EX1_393 EX1_396 EX1_399
            EX1_405 EX1_412 EX1_506 EX1_507 EX1_508 EX1_509 EX1_556 EX1_557 EX1_558 EX1_560
            EX1_561 EX1_562 EX1_563 EX1_564 EX1_572 EX1_577 EX1_582 EX1_583 EX1_584 EX1_586
            EX1_590 EX1_593 EX1_595 EX1_597 EX1_614 EX1_616 EX1_620 NEW1_016 NEW1_017 NEW1_018
            NEW1_019 NEW1_020 NEW1_021 NEW1_022 NEW1_023 NEW1_024 NEW1_025 NEW1_026 NEW1_027
            NEW1_029 NEW1_030 NEW1_037 NEW1_038 NEW1_040 NEW1_041 PRO_001 tt_004
        """,
        "PALADIN": """
            CS2_087 CS2_088 CS2_089 CS2_091 CS2_092 CS2_093 CS2_094 CS2_097 EX1_130 EX1_132
            EX1_136 EX1_349 EX1_354 EX1_355 EX1_360 EX1_362 EX1_363 EX1_365 EX1_366 EX1_371
            EX1_379 EX1_382 EX1_383 EX1_384 EX1_619
        """,
        "PRIEST": """
            CS1_112 CS1_113 CS1_129 CS1_130 CS2_003 CS2_004 CS2_234 CS2_235 CS2_236 DS1_233
            EX1_091 EX1_332 EX1_334 EX1_335 EX1_339 EX1_341 EX1_345 EX1_350 EX1_591 EX1_621
            EX1_622 EX1_623 EX1_624 EX1_625 EX1_626
        """,
        "ROGUE": """
            CS2_072 CS2_073 CS2_074 CS2_075 CS2_076 CS2_077 CS2_080 CS2_233 EX1_124 EX1_126
            EX1_128 EX1_129 EX1_131 EX1_133 EX1_134 EX1_137 EX1_144 EX1_145 EX1_278 EX1_522
            EX1_581 EX1_613 NEW1_004 NEW1_005 NEW1_014
        """,
        "SHAMAN": """
            CS2_037 CS2_038 CS2_039 CS2_041 CS2_042 CS2_045 CS2_046 CS2_053 EX1_238 EX1_241
            EX1_243 EX1_244 EX1_245 EX1_246 EX1_247 EX1_248 EX1_250 EX1_251 EX1_258 EX1_259
            EX1_565 EX1_567 EX1_575 EX1_587 NEW1_010
        """,
        "WARLOCK": """
            CS2_057 CS2_059 CS2_061 CS2_062 CS2_063 CS2_064 CS2_065 EX1_301 EX1_302 EX1_303
            EX1_304 EX1_306 EX1_308 EX1_309 EX1_310 EX1_312 EX1_313 EX1_315 EX1_316 EX1_317
            EX1_319 EX1_320 EX1_323 EX1_596 NEW1_003
        """,
        "WARRIOR": """
            CS2_103 CS2_104 CS2_105 CS2_106 CS2_108 CS2_112 CS2_114 EX1_084 EX1_391 EX1_392
            EX1_398 EX1_400 EX1_402 EX1_407 EX1_408 EX1_409 EX1_410 EX1_411 EX1_414 EX1_603
            EX1_604 EX1_606 EX1_607 NEW1_011 NEW1_036
        """,
    }.items()
    for key in keys.split()
}
_LEGENDARY = frozenset(
    "VAN_" + key
    for key in """
    EX1_002 EX1_012 EX1_014 EX1_016 EX1_062 EX1_083 EX1_100 EX1_110 EX1_112 EX1_116 EX1_249
    EX1_298 EX1_323 EX1_350 EX1_383 EX1_414 EX1_543 EX1_557 EX1_558 EX1_559 EX1_560 EX1_561
    EX1_562 EX1_563 EX1_572 EX1_573 EX1_577 EX1_613 EX1_614 NEW1_010 NEW1_024 NEW1_029 NEW1_030
    NEW1_038 NEW1_040 PRO_001
""".split()
)
_HEROES = frozenset(_CARD_CLASS.values()) - {"NEUTRAL"}


@dataclass(frozen=True)
class Deck:
    """Supply a legal starting list with canonical Classic card IDs."""

    hero_class: str
    cards: tuple[str, ...]

    def __init__(self, hero_class: str, cards: Iterable[str]):
        if not isinstance(hero_class, str) or not hero_class.strip():
            raise ValueError("Supply the starting hero class")
        hero = hero_class.upper().removeprefix("HERO_")
        if hero not in _HEROES:
            raise ValueError(f"Unknown Classic class {hero}")
        if not isinstance(cards, Iterable) or isinstance(cards, (str, Mapping)):
            raise ValueError("Supply the 30 card IDs individually")
        ids = tuple(cards)
        if len(ids) != 30 or not all(isinstance(c, str) and c for c in ids):
            raise ValueError("Expected 30 nonempty starting card IDs")
        for key, count in Counter(ids).items():
            if key not in _CARD_CLASS:
                raise ValueError(f"Unknown Classic collectible {key}")
            if _CARD_CLASS[key] not in (hero, "NEUTRAL"):
                raise ValueError(f"{key} cannot be used by {hero}")
            if count > (1 if key in _LEGENDARY else 2):
                raise ValueError(f"Too many copies of {key}")
        object.__setattr__(self, "hero_class", hero)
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
        if not isinstance(deck, Deck):
            raise ValueError("Both complete starting decks are required")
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


@dataclass(frozen=True)
class Rating:
    """The full state of one side, with both values in rating points."""

    rating: float = 1500.0
    deviation: float = 500.0

    def __post_init__(self):
        if not all(type(x) in (float, int) and isfinite(x) for x in (self.rating, self.deviation)):
            raise ValueError("Rating and deviation must be finite numbers")
        if self.deviation <= 0:
            raise ValueError("Deviation must be positive")


@dataclass(frozen=True)
class Update:
    """Carry after into the next game. Delta already includes the matchup change."""

    before: Rating
    after: Rating
    matchup_change: float

    @property
    def delta(self) -> float:
        return self.after.rating - self.before.rating


@dataclass(frozen=True)
class Forecast:
    """Pre-game probabilities plus the separate deck forecast."""

    left_win: float
    right_win: float
    draw: float
    prediction: Prediction

    @property
    def edge(self) -> float:
        return self.prediction.edge


# The 1v1 Gaussian update follows Dangauthier et al., TrueSkill Through Time,
# section 3.1. Use erfc here so large upsets retain precision in the lower tail.
def _cdf(x):
    return 0.5 * erfc(-x / sqrt(2))


def _pdf(x):
    return exp(-x * x / 2) / sqrt(2 * pi)


def _win_moments(x):
    if x < -10:
        # Continued fraction for the inverse Mills ratio. Avoid 0/0 on
        # extreme upsets and cancellation in v + x.
        tail = 0.0
        for k in range(12, 0, -1):
            tail = k / (tail - x)
        return tail - x, (tail - x) * tail
    v = _pdf(x) / _cdf(x)
    return v, v * (v + x)


def _draw_moments(t, margin):
    # Reflect the interval into the lower tail to avoid subtracting two
    # probabilities rounded to one.
    low, high = -abs(t) - margin, -abs(t) + margin
    mass = _cdf(high) - _cdf(low)
    if mass < 1e-280:
        return -t, 1.0
    v = (_pdf(low) - _pdf(high)) / mass
    w = v * v + (high * _pdf(high) - low * _pdf(low)) / mass
    return (v if t >= 0 else -v), min(1.0, max(0.0, w))


@dataclass(frozen=True)
class TrueSkill:
    """Two single-participant teams. Beta and tau use the same units as Rating."""

    beta: float = 1000.0
    tau: float = 5.0
    draw_probability: float = 0.0005

    def __post_init__(self):
        if not (
            isfinite(self.beta)
            and self.beta > 0
            and isfinite(self.tau)
            and self.tau >= 0
            and 0 <= self.draw_probability < 1
        ):
            raise ValueError("Invalid TrueSkill parameters")

    def _performance(self, a: Rating, b: Rating, edge: float):
        if not isfinite(edge):
            raise ValueError("Expected a finite matchup edge")
        va, vb = a.deviation**2 + self.tau**2, b.deviation**2 + self.tau**2
        noise = sqrt(2) * self.beta
        c = sqrt(va + vb + noise**2)
        margin = noise * NormalDist().inv_cdf((1 + self.draw_probability) / 2)
        # The probit offset is for known equal skills. Both uncertainties
        # dilute it in exactly the same way as they dilute the mean difference.
        return va, vb, c, (a.rating - b.rating + noise * edge) / c, margin / c

    def _probabilities(
        self, left: Rating, right: Rating, edge: float
    ) -> tuple[float, float, float]:
        """Probabilities of a left win, a right win and a draw, in that order."""
        _, _, _, t, margin = self._performance(left, right, edge)
        a, b = _cdf(t - margin), _cdf(-t - margin)
        return a, b, max(0.0, 1.0 - a - b)

    def _rate(
        self, left: Rating, right: Rating, winner: int | None, edge: float
    ) -> tuple[Rating, Rating]:
        """Update both sides for winner 0 (left), 1 (right) or None (draw)."""
        va, vb, c, t, margin = self._performance(left, right, edge)
        if winner is None:
            if not margin:
                raise ValueError("Cannot rate a draw with draws disabled")
            v, w = _draw_moments(t, margin)
        elif type(winner) is int and winner in (0, 1):
            sign = 1 if winner == 0 else -1
            v, w = _win_moments(sign * t - margin)
            v *= sign
        else:
            raise ValueError("Winner must be 0, 1 or None for a draw")
        return (
            Rating(left.rating + va / c * v, sqrt(va * (1 - va / c**2 * w))),
            Rating(right.rating - vb / c * v, sqrt(vb * (1 - vb / c**2 * w))),
        )


_DEFAULT = TrueSkill()
_Decks = tuple[Deck, Deck]


@cache
def _default_model() -> Matchups:
    # Only the read-only coefficients are reused. No game inputs are cached.
    return Matchups()


def _check_decks(decks: _Decks) -> None:
    if (
        not isinstance(decks, (tuple, list))
        or len(decks) != 2
        or not all(isinstance(d, Deck) for d in decks)
    ):
        raise ValueError("Both complete starting decks are required")


def predict_match(
    left: Rating,
    right: Rating,
    *,
    decks: _Decks,
    env: TrueSkill = _DEFAULT,
) -> Forecast:
    """Preview win and draw probabilities without updating either input."""
    _check_decks(decks)
    prediction = _default_model().predict(*decks)
    return Forecast(*env._probabilities(left, right, prediction.edge), prediction)


def rate_match(
    left: Rating,
    right: Rating,
    winner: int | None,
    *,
    decks: _Decks,
    env: TrueSkill = _DEFAULT,
) -> tuple[Update, Update]:
    """Rate one result. Supply both original lists for a matchup-only adjustment."""
    _check_decks(decks)
    # Keep general deck strength out of both updates. The neutral calculation
    # isolates the part of the change due to the pairing for reporting.
    edge = _default_model().edge(*decks)
    after = env._rate(left, right, winner, edge)
    neutral = env._rate(left, right, winner, 0.0) if edge else after
    return (
        Update(left, after[0], after[0].rating - neutral[0].rating),
        Update(right, after[1], after[1].rating - neutral[1].rating),
    )


def _read_json(path: str) -> dict:
    data = json.loads(sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return data


def _pair(data: dict, kind):
    if not isinstance(data, dict) or not all(
        isinstance(data.get(s), dict) for s in ("left", "right")
    ):
        raise ValueError("Expected left and right objects")

    def read(side):
        obj = data[side]
        if kind is Rating:
            if set(obj) != {"rating", "deviation"}:
                raise ValueError(f"Expected rating and deviation for {side}")
            return Rating(**obj)
        if not isinstance(obj.get("hero_class"), str) or not isinstance(obj.get("cards"), list):
            raise ValueError(f"Expected hero_class and a cards array for {side}")
        return Deck(obj["hero_class"], obj["cards"])

    return read("left"), read("right")


def rating_update(rating: float, deviation: float, public_info: Mapping, result: str) -> Update:
    """Return one side's full update. The first deck and the result are yours.

    public_info must supply opponent_rating, opponent_deviation and decks.
    decks accepts two Deck objects or a JSON-style object with left and right lists.
    """
    outcomes = {"win": 0, "loss": 1, "draw": None}
    if not isinstance(result, str) or result not in outcomes:
        raise ValueError("Result must be 'win', 'loss' or 'draw'")
    if not isinstance(public_info, Mapping) or not {
        "opponent_rating",
        "opponent_deviation",
    }.issubset(public_info):
        raise ValueError("Supply opponent_rating and opponent_deviation in public_info")
    opponent = Rating(public_info["opponent_rating"], public_info["opponent_deviation"])
    decks = public_info.get("decks")
    if isinstance(decks, dict):
        decks = _pair(decks, Deck)
    return rate_match(Rating(rating, deviation), opponent, outcomes[result], decks=decks)[0]


def rating_change(rating: float, deviation: float, public_info: Mapping, result: str) -> float:
    """Return the signed, unrounded point change using the same inputs as rating_update."""
    return rating_update(rating, deviation, public_info, result).delta


def _points(value: float, signed: bool = False) -> str:
    n = floor(abs(value) + 0.5)
    sign = "-" if value < 0 else "+" if signed else ""
    return f"{sign}{n}" if n else "0"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    change = sub.add_parser("change", help="Read one JSON game and print just the point change")
    change.add_argument("game", nargs="?", default="-", help="JSON file (default stdin)")
    predict = sub.add_parser("predict", help="Estimate win and draw probabilities")
    rate = sub.add_parser("rate", help="Update both ratings for one completed game")
    results = {"left": 0, "right": 1, "draw": None}
    rate.add_argument("result", choices=results)
    for cmd in (predict, rate):
        cmd.add_argument("--left", type=float, nargs=2, metavar=("RATING", "DEVIATION"))
        cmd.add_argument("--right", type=float, nargs=2, metavar=("RATING", "DEVIATION"))
        cmd.add_argument("--ratings", help="Read both ratings from a JSON file or - for stdin")
        cmd.add_argument(
            "--decks", required=True, help="Both starting decks in JSON or - for stdin"
        )
        cmd.add_argument("--json", action="store_true", help="Emit full-precision JSON")
    args = parser.parse_args(argv)
    try:
        if args.command == "change":
            game = _read_json(args.game)
            if set(game) != {"rating", "deviation", "public_info", "result"}:
                parser.error("Supply rating, deviation, public_info and result")
            print(rating_change(**game))
            return 0
        if args.ratings and (args.left or args.right):
            parser.error("Choose either --ratings or individual side values")
        if args.ratings == args.decks == "-":
            parser.error("Only one input can use stdin")
        if args.ratings:
            a, b = _pair(_read_json(args.ratings), Rating)
        else:
            a, b = Rating(*(args.left or [])), Rating(*(args.right or []))
        decks = _pair(_read_json(args.decks), Deck)
        if args.command == "predict":
            f = predict_match(a, b, decks=decks)
            if args.json:
                data = asdict(f)
                data["prediction"]["matchup_win"] = f.prediction.matchup_win
                print(json.dumps(data, allow_nan=False))
            else:
                print(f"Left {f.left_win:.2%}  Right {f.right_win:.2%}  Draw {f.draw:.3%}")
                p = f.prediction
                if p.deck_win is None:
                    print("Insufficient deck coverage. The matchup adjustment is zero.")
                else:
                    print(f"Left deck forecast {p.deck_win:.2%}  Matchup alone {p.matchup_win:.2%}")
        else:
            updates = rate_match(a, b, results[args.result], decks=decks)
            sides = dict(zip(("left", "right"), updates, strict=True))
            if args.json:
                data = {side: asdict(u.after) for side, u in sides.items()}
                data["changes"] = {
                    side: {"delta": u.delta, "matchup_change": u.matchup_change}
                    for side, u in sides.items()
                }
                print(json.dumps(data, allow_nan=False))
            else:
                for side, u in sides.items():
                    print(
                        f"{side.title()}  {_points(u.after.rating)} ± {_points(u.after.deviation)}"
                        f"  ({_points(u.delta, True)}, includes {_points(u.matchup_change, True)} for matchup)"
                    )
    except (ValueError, OSError, BadZipFile) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
