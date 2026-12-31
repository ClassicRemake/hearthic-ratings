# Matchup Ratings

Calculate the signed rating change for one game of Hearthstone Classic.
This is an offline, stateless implementation of one-on-one Microsoft TrueSkill
with a deck matchup adjustment. Each calculation requires both starting decks.
There are no accounts, stored results, network calls or game engine dependencies.

## Get one number

Use Python 3.10 or later. Keep [standalone.py](standalone.py) and
[weights.zip](weights.zip) together and leave the ZIP intact. The Python
standard library is sufficient.

```sh
python3 standalone.py change examples/game.json
```

This prints `-101.77782978208711` for the Mage loss in
[the complete input](examples/game.json). The command also reads JSON from
standard input when the filename is omitted.

The same calculation in Python takes four arguments.

```python
import json
from pathlib import Path
from standalone import rating_change

decks = json.loads(Path("examples/mage-warrior.json").read_text())
public_info = {
    "opponent_rating": 1500,
    "opponent_deviation": 500,
    "decks": decks,
}
delta = rating_change(1500, 500, public_info, "loss")
print(delta)
```

- `rating` and `deviation` are your **pregame** skill estimate and standard
  deviation in points. Initial values are 1500 and 500.
- `public_info` contains the opponent's pregame rating and deviation and
  [both starting decks](examples/mage-warrior.json). Your deck is `left`.
  The opponent's deck is `right`.
- `result` is `"win"`, `"loss"` or `"draw"` from your perspective.

Each deck requires `hero_class` and a `cards` array of exactly 30 canonical
`VAN_` IDs. Repeat an ID for a second copy. Input order is irrelevant.
The calculator rejects missing lists, unknown IDs, off-class cards, duplicate
legendaries and more than two copies of any card. Use the actual starting
lists. The calculator can check deck legality but cannot verify which lists
were played.

## Carry ratings forward

Call `rating_update` with the same four arguments to get the new rating
**and** deviation. Both values are needed for the next game.

```python
from standalone import rating_update

update = rating_update(1500, 500, public_info, "loss")
print(update.after.rating, update.after.deviation)  # 1398.222... 485.367...
print(update.delta, update.matchup_change)  # -101.777... +24.446...
```

The matchup change is already included in the delta. An even loss between
two new sides costs about 126 points. In this example the counter reduces
that loss by about 24 points. Keep the unrounded values between games.

For both sides in one call, use `rate_match`. Supply a pair of `Deck` objects
in left-to-right order. The winner is `0` for left, `1` for right or `None`
for a draw. The same pair is accepted in `public_info["decks"]`.

```python
from standalone import Deck, Rating, predict_match, rate_match

pair = (Deck(**decks["left"]), Deck(**decks["right"]))
a, b = Rating(), Rating()
forecast = predict_match(a, b, decks=pair)
print(forecast.left_win, forecast.right_win, forecast.draw)

left, right = rate_match(a, b, winner=1, decks=pair)
a, b = left.after, right.after
```

Use the same two pregame ratings for both updates. Changes can differ in
magnitude when the deviations differ. A draw can change both estimates.

## Command line

```sh
python3 standalone.py predict --decks examples/mage-warrior.json
python3 standalone.py rate right --decks examples/mage-warrior.json
python3 standalone.py rate draw --left 1450 250 --right 1580 120 --decks examples/mage-warrior.json
```

`predict` and `rate` default to initial ratings. Each side can be specified as
`RATING DEVIATION`. Use `--json` for full precision. The `rate` result can
supply `--ratings` for the next game in the same seat order. Always supply
both decks again, even for a rematch.

```sh
python3 standalone.py rate right --decks examples/mage-warrior.json --json |
  python3 standalone.py rate left --ratings - --decks examples/mage-warrior.json
```

## How the adjustment works

The same game has three distinct estimates.

| Quantity | Example for Mage | Meaning |
| --- | ---: | --- |
| `forecast.prediction.deck_win` | 33.66% | Deck strength and pairing together, for a decisive game |
| `forecast.prediction.matchup_win` | 38.81% | Pairing alone at equal known skill, ignoring draws |
| `forecast.left_win` | 39.94% | Pregame win probability including both ratings, uncertainty and draws |

Use `Matchups().predict(left_deck, right_deck)` to compare two decks or
`Matchups().edge(left_deck, right_deck)` to get the pairing offset.
Only the pairing offset enters TrueSkill. Deck building still matters through
the results achieved with that deck. The full deck forecast has no effect on
rating changes.

The model counts supported first and second copies. Each deck's coverage
factor rises linearly from zero at 10 supported copies to one at 22.
The pairing offset is multiplied by both factors and 0.75. All legal cards
are accepted. With zero coverage on either side the full deck forecast
is unavailable and the adjustment is zero. Mirrors also have zero adjustment.
Both complete decks are still required in these cases. Even at full coverage,
estimates can be unreliable for unusual strategies.

The one-on-one TrueSkill update adds `sqrt(2) × beta × edge` to the pregame
performance difference. The defaults are `beta=1000`, `tau=5` and
`draw_probability=0.0005` in the 1500-point system. The first two parameters
control performance variability and skill drift respectively. To use different
settings, pass the same `TrueSkill(...)` as `env` to `predict_match` and
`rate_match`.

## Installation and tests

To install the package, run `python3 -m pip install .`. The installed Python
import is `matchup_ratings`. The command `matchup-ratings` accepts the same
arguments as `python3 standalone.py`. The wheel includes the weights.

Run the offline tests from the project directory.

```sh
python3 -m unittest discover -s tests
```

## Licence

The [MIT licence](LICENSE) covers the project code, documentation and model
weights. Keep the copyright and permission notice when redistributing them.
This independent fan project has no affiliation with Blizzard Entertainment
or Microsoft. Third-party trademarks belong to their respective owners.
