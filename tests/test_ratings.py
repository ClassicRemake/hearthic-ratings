"""Numerical, deck model, and portable CLI regression tests."""

import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch

from standalone import (
    Deck,
    Matchups,
    Rating,
    TrueSkill,
    predict_match,
    rate_match,
    rating_change,
    rating_update,
)

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples/mage-warrior.json"
GAME = json.loads((ROOT / "examples/game.json").read_text(encoding="utf-8"))
PAIR = json.loads(EXAMPLE.read_text(encoding="utf-8"))
MAGE, WARRIOR = (Deck(**PAIR[side]) for side in ("left", "right"))
DECKS = MAGE, WARRIOR
MIRROR = MAGE, MAGE


class RatingTests(unittest.TestCase):
    def test_reference_trueskill(self):
        env = TrueSkill(beta=25 / 6, tau=25 / 300, draw_probability=0.1)
        initial = Rating(25, 25 / 3)
        win, loss = rate_match(initial, initial, 0, decks=MIRROR, env=env)
        self.assertAlmostEqual(win.after.rating, 29.395831693)
        self.assertAlmostEqual(loss.after.rating, 20.604168307)
        self.assertAlmostEqual(win.after.deviation, 7.171475807)
        self.assertEqual(win.after.deviation, loss.after.deviation)

    def test_point_scale_and_mirror_draw(self):
        initial = Rating()
        self.assertEqual(initial, Rating(1500, 500))
        win, loss = rate_match(initial, initial, 0, decks=MIRROR)
        self.assertAlmostEqual(win.delta, 126.22440898013537)
        self.assertAlmostEqual(loss.delta, -win.delta)
        self.assertAlmostEqual(win.after.deviation, 483.84252171571933)
        self.assertEqual(win.matchup_change, 0)
        draw, other = rate_match(initial, initial, None, decks=MIRROR)
        self.assertEqual(draw, other)
        self.assertEqual(draw.delta, 0)
        self.assertLess(draw.after.deviation, initial.deviation)

    def test_signed_scalar_and_complete_updates_agree(self):
        a, b = Rating(1740, 144), Rating(1440, 450)
        f = predict_match(a, b, decks=DECKS)
        g = predict_match(b, a, decks=DECKS[::-1])
        self.assertAlmostEqual(f.left_win, g.right_win)
        self.assertAlmostEqual(f.left_win + f.right_win + f.draw, 1)
        info = dict(opponent_rating=b.rating, opponent_deviation=b.deviation, decks=DECKS)
        for outcome, index, rev in (("win", 0, 1), ("loss", 1, 0), ("draw", None, None)):
            with self.subTest(outcome=outcome):
                updates = rate_match(a, b, index, decks=DECKS)
                swapped = rate_match(b, a, rev, decks=DECKS[::-1])
                for u, v in zip(updates, swapped[::-1], strict=True):
                    self.assertAlmostEqual(u.delta, v.delta)
                    self.assertAlmostEqual(u.after.deviation, v.after.deviation)
                self.assertNotAlmostEqual(updates[0].delta, -updates[1].delta)
                self.assertEqual(
                    rating_change(a.rating, a.deviation, info, outcome), updates[0].delta
                )
                self.assertEqual(rating_update(a.rating, a.deviation, info, outcome), updates[0])

    def test_repeatable_no_state_retained(self):
        self.assertEqual(GAME["public_info"]["decks"], PAIR)
        before = json.dumps(GAME)
        first = rating_update(**GAME)
        self.assertAlmostEqual(first.delta, -101.77782978208711)
        self.assertAlmostEqual(first.matchup_change, 24.446579198048255)
        self.assertAlmostEqual(first.after.deviation, 485.36749422693924)
        second = rate_match(first.after, Rating(), 0, decks=MIRROR)
        self.assertEqual(second[0].before, first.after)
        self.assertEqual(second[0].matchup_change, 0)
        self.assertEqual(rating_change(**GAME), first.delta)
        self.assertEqual(json.dumps(GAME), before)

    def test_extreme_upset(self):
        a, b = Rating(-60000, 120), Rating(60000, 180)
        for winner in (0, 1, None):
            for u in rate_match(a, b, winner, decks=DECKS):
                self.assertTrue(math.isfinite(u.after.rating))
                self.assertTrue(0 < u.after.deviation < 240)

    def test_invalid_inputs(self):
        for bad in (False, 2, "left", -1):
            with self.assertRaises(ValueError):
                rate_match(Rating(), Rating(), bad, decks=DECKS)
        for bad in (math.inf, 0, -1, math.nan, True):
            with self.assertRaises(ValueError):
                Rating(deviation=bad)
        with self.assertRaises(ValueError):
            rating_change(1500, 500, GAME["public_info"], "unknown")
        with self.assertRaises(ValueError):
            rate_match(Rating(), Rating(), None, decks=DECKS, env=TrueSkill(draw_probability=0))
        with self.assertRaises(ValueError):
            TrueSkill(beta=0)
        with self.assertRaises(ValueError):
            TrueSkill(tau=-1)


class DeckTests(unittest.TestCase):
    def test_deck_predictions(self):
        model = Matchups()
        p = model.predict(*DECKS)
        self.assertEqual(p.supported_copies, (28, 27))
        self.assertAlmostEqual(p.deck_win, 0.3365854833331251)
        self.assertAlmostEqual(p.matchup_win, 0.3881, places=4)
        self.assertAlmostEqual(p.edge, -0.2843884599109489)
        self.assertAlmostEqual(p.edge, -model.edge(WARRIOR, MAGE))
        shuffled = Deck("hero_mage", reversed(MAGE.cards))
        self.assertEqual(model.predict(shuffled, WARRIOR), p)
        self.assertAlmostEqual(
            predict_match(Rating(), Rating(), decks=DECKS).left_win, 0.39939139341982216
        )

    def test_credit_for_a_counter_and_unequal_uncertainties(self):
        a, b = Rating(1472, 220), Rating(1640, 101)
        for winner in (0, 1, None):
            adjusted = rate_match(a, b, winner, decks=DECKS)
            neutral = rate_match(a, b, winner, decks=MIRROR)
            self.assertGreater(adjusted[0].matchup_change, 0)
            self.assertLess(adjusted[1].matchup_change, 0)
            for u, v in zip(adjusted, neutral, strict=True):
                self.assertAlmostEqual(u.delta - v.delta, u.matchup_change)

    def test_deck_strength_never_enters_a_rating(self):
        a, b = Rating(), Rating()
        base = predict_match(a, b, decks=DECKS)
        expected = rate_match(a, b, 0, decks=DECKS)
        with patch.object(Matchups, "_quality", side_effect=[100.0, -100.0]):
            changed = predict_match(a, b, decks=DECKS)
        self.assertNotEqual(base.prediction.deck_win, changed.prediction.deck_win)
        self.assertEqual(base.left_win, changed.left_win)
        with patch.object(Matchups, "_quality", side_effect=AssertionError):
            self.assertEqual(rate_match(a, b, 0, decks=DECKS), expected)

    def test_legal_deck_with_zero_coverage(self):
        low_coverage = Deck(
            "Mage",
            [
                f"VAN_CS2_{i}"
                for i in (118, 121, 122, 125, 127, 141, 142, 147, 151, 155, 161, 162, 168, 169, 172)
            ]
            * 2,
        )
        f = predict_match(Rating(), Rating(), decks=(low_coverage, WARRIOR))
        self.assertIsNone(f.prediction.deck_win)
        self.assertEqual(f.edge, 0)
        self.assertEqual(f.left_win, f.right_win)
        self.assertEqual(
            rate_match(Rating(), Rating(), 1, decks=(low_coverage, WARRIOR)),
            rate_match(Rating(), Rating(), 1, decks=MIRROR),
        )

    def test_decks_are_mandatory(self):
        model = Matchups()
        for fn in (model.edge, model.predict):
            with self.assertRaises(ValueError):
                fn(MAGE, None)
        with self.assertRaises(TypeError):
            rate_match(Rating(), Rating(), 0)
        with self.assertRaises(TypeError):
            predict_match(Rating(), Rating())
        info = GAME["public_info"]
        for pair in (None, (), (MAGE,), (MAGE, None), (None, WARRIOR), (MAGE, WARRIOR, MAGE)):
            with self.assertRaises(ValueError):
                rate_match(Rating(), Rating(), 0, decks=pair)
            with self.assertRaises(ValueError):
                predict_match(Rating(), Rating(), decks=pair)
            with self.assertRaises(ValueError):
                rating_change(1500, 500, dict(info, decks=pair), "win")
        for key in ("decks", "opponent_rating", "opponent_deviation"):
            with self.assertRaises(ValueError):
                rating_update(1500, 500, {k: v for k, v in info.items() if k != key}, "loss")
        for bad in (
            {},
            {"left": PAIR["left"]},
            {"left": PAIR["left"], "right": {"hero_class": "Warrior"}},
        ):
            with self.assertRaises(ValueError):
                rating_change(1500, 500, dict(info, decks=bad), "win")

    def test_illegal_starting_lists(self):
        for cards in (
            MAGE.cards[:-1],
            MAGE.cards + ("VAN_EX1_012",),
            [""] * 30,
            ("VAN_XXX_000", *MAGE.cards[1:]),
            ("VAN_CS2_106", *MAGE.cards[1:]),
            ("VAN_EX1_012", "VAN_EX1_012", *MAGE.cards[2:]),
            ("VAN_CS2_029", *MAGE.cards[1:]),
        ):
            with self.assertRaises(ValueError):
                Deck("Mage", cards)
        with self.assertRaises(ValueError):
            Deck("Unknown", MAGE.cards)


class CommandTests(unittest.TestCase):
    def run_cli(self, *args, stdin=None, cwd=ROOT, status=0):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "standalone.py", *args],
            cwd=cwd,
            input=stdin,
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(result.returncode, status, result.stderr)
        return result.stdout if not status else result.stderr

    def test_change_with_only_script_and_weights(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("standalone.py", "weights.zip"):
                shutil.copyfile(ROOT / name, Path(d) / name)
            value = self.run_cli("change", stdin=json.dumps(GAME), cwd=d)
            self.assertEqual(json.loads(value), rating_change(**GAME))
            self.assertEqual({p.name for p in Path(d).iterdir()}, {"standalone.py", "weights.zip"})

    def test_display_and_precision(self):
        options = ("--decks", str(EXAMPLE))
        f = json.loads(self.run_cli("predict", *options, "--json"))
        self.assertAlmostEqual(f["left_win"], 0.39939139341982216)
        self.assertEqual(f["prediction"]["supported_copies"], [28, 27])
        text = self.run_cli("rate", "right", *options)
        self.assertIn("1398", text)
        self.assertIn("-102, includes +24", text)
        raw = self.run_cli("rate", "right", *options, "--json")
        data = json.loads(raw)
        self.assertAlmostEqual(data["left"]["rating"], 1398.222170217913)
        self.assertAlmostEqual(data["changes"]["left"]["matchup_change"], 24.446579198048255)
        following = json.loads(
            self.run_cli("rate", "draw", "--ratings", "-", *options, "--json", stdin=raw)
        )
        expected = rate_match(Rating(**data["left"]), Rating(**data["right"]), None, decks=DECKS)
        self.assertEqual(following["left"], asdict(expected[0].after))
        self.assertEqual(following["right"], asdict(expected[1].after))

    def test_no_cli_route_can_skip_decks(self):
        for args in (("rate", "left"), ("predict",)):
            self.assertIn("--decks", self.run_cli(*args, status=2))
        bad = dict(GAME, public_info=dict(opponent_rating=1500, opponent_deviation=500))
        error = self.run_cli("change", stdin=json.dumps(bad), status=2)
        self.assertIn("Both complete starting decks", error)
        self.assertNotIn("Traceback", error)
        self.assertIn(
            "left and right", self.run_cli("rate", "left", "--decks", "-", stdin="{}", status=2)
        )
