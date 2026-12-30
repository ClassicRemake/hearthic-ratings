# Hearthic Ratings

Hearthic Ratings estimates a Hearthstone Classic matchup from two starting
classes and their 30-card decks. Use it to compare decks offline or calculate
a matchup adjustment for a rating system. The model runs independently of
[Hearthic Engine](https://github.com/ClassicRemake/hearthic-engine).

This independent fan project provides a Python API and model weights for
analysis. It has no GUI or game client and is not intended to replace
[Hearthstone](https://hearthstone.blizzard.com/). Blizzard Entertainment
does not sponsor or endorse this project.

## Try a matchup

Copy [standalone.py](standalone.py), [weights.zip](weights.zip) and
[LICENSE](LICENSE) into the same directory. Leave the ZIP intact. The model
runs offline with Python 3.10 or later and its standard library.

Run this example from that directory. It uses the two decks from the engine's
[opening example](https://github.com/ClassicRemake/hearthic-engine/blob/main/examples/opening.py).

```python
from standalone import Deck, Matchups

model = Matchups()
mage = Deck("Mage", """
    VAN_CS2_022 VAN_CS2_023 VAN_CS2_024 VAN_CS2_026 VAN_CS2_027
    VAN_CS2_028 VAN_CS2_029 VAN_CS2_032 VAN_CS2_033 VAN_EX1_096
    VAN_EX1_277 VAN_EX1_284 VAN_EX1_287 VAN_EX1_608 VAN_NEW1_012
""".split() * 2)
warrior = Deck("Warrior", """
    VAN_CS2_106 VAN_CS2_108 VAN_CS2_112 VAN_CS2_179 VAN_CS2_200
    VAN_EX1_391 VAN_EX1_392 VAN_EX1_398 VAN_EX1_400 VAN_EX1_402
    VAN_EX1_407 VAN_EX1_603 VAN_EX1_604 VAN_EX1_606 VAN_NEW1_011
""".split() * 2)
result = model.predict(mage, warrior)
print(result.deck_win, result.supported_copies)
print(result.matchup_win, result.edge)
```

Mage has a **33.66%** estimated chance of winning with these decks. The
rating adjustment alone gives **38.81%** at equal known skill. Both estimates
use only the starting classes and deck lists.

## Using the outputs

- `deck_win` combines the difference in overall deck strength with the effect
  of this specific pairing. It estimates the first deck's chance of winning a
  decisive game.
- `edge` is the signed probit offset for a matchup-aware TrueSkill update.
  It includes only the pairing effect, multiplied by 0.75 and both coverage
  factors. For a ladder, call `model.edge(left, right)` directly. This leaves
  deck construction as part of player performance.
- `matchup_win` converts that offset to a probability using the standard
  normal CDF. A mirror matchup has zero offset and a 50% matchup probability.
- `supported_copies` counts how many first and second copies per deck have
  support in the weights. This example has 28 and 27 respectively.

Supply canonical `VAN_` IDs. The caller should check deck legality, class
restrictions and legendary limits. The helper checks length and the two-copy
limit. Order is irrelevant. Unknown IDs contribute no card feature. Each deck's
coverage factor increases linearly from zero at 10 supported copies to one at
22. If either factor is zero, the model returns `deck_win=None` and `edge=0`.
A collection of familiar cards can still form an unfamiliar strategy, so even
full coverage does not guarantee a reliable forecast.

## Licence

The [MIT licence](LICENSE) covers the inference code in `standalone.py`, the
model weights and feature metadata in `weights.zip`, and the
documentation. Include the copyright and permission notice when redistributing
the code or weights, whether together or separately.
