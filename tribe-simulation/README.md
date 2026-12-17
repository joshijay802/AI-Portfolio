# Tribe survival simulation

Three tribes of ten people share a world where food, water and warmth run short. I built it to see which survival habits win when hunger, thirst, cold and night all compete.

![The world at 21:30: the map darkens, a tribe member has hypothermia, and adults feed an infant](docs/night.png)

## What is in the world

- A 1000 x 1000 world on a 100 x 100 terrain grid: plains, forest, hills, water and caves. One step is 15 minutes, with a day and night temperature cycle.
- Every person tracks health, calories, hydration, stamina, age, body temperature and wetness.
- Physics that matter: water soaks you and wet skin loses heat six times faster. Forest cuts heat loss, caves hold a steady 18 C, and hills cost more energy to climb.
- People feed infants, huddle for warmth, and have children with someone of the same tribe, which adds to the population.
- It is a PettingZoo `ParallelEnv` with a 12-number observation and 9 actions, so an RL library can train on it directly.

## How the tribes evolve

Everyone follows the same survival policy, [`civilization/policy.py`](civilization/policy.py): warmth first, then thirst, hunger and sleep. Two traits per tribe set its thresholds.

| Trait | Low value | High value |
|---|---|---|
| Foraging urgency | waits until thirst and hunger are serious | tops up water and food early |
| Caution | heads for shelter only when already cold | heads for forest or a cave as body temperature dips, and rests at night |

A generation runs until everyone has died or a step limit passes. Each tribe scores for every hour its people stay alive and for every child born. Then the best tribe's traits are kept with a small mutation, and the other tribes copy them with a larger one.

## Results

`python -m civilization.train 30 4000 0` runs 30 generations with seed 0 and writes [`results/training.csv`](results/training.csv).

| | Hours the last person survived |
|---|---|
| Shortest generation | 141 |
| Longest generation | 464 |
| Mean, generations 1 to 10 | 287 |
| Mean, generations 21 to 30 | 305 |

**What I take from it:** survival now depends on behaviour. A generation lasts 6 to 19 days, where the first version never got past one. But the improvement across generations is small next to the noise, and the winning traits jump around from one generation to the next. Each generation is scored on a single random world, so a lucky map outweighs better traits. The next step is to score every trait set on the same several worlds before selecting.

**What changed along the way:** in the first version, body temperature always sank to the air temperature, so everyone froze within a day whatever they did, and the evolved traits were never read. Adding body heat, shelter-seeking and trait-driven thresholds is what made the question answerable. The commit history shows both versions.

## Run it

Python 3.10 or newer.

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt            # Windows: .venv\Scripts\pip
.venv/bin/streamlit run civilization/ui.py           # the live view
.venv/bin/python -m civilization.train 30 4000 0     # generations, step limit, seed
```

In the view, **Manual Step** moves the world 15 minutes, **Auto-Evolve** keeps it running, and **Speed Mode** hides the map so it runs faster. When everyone has died, the next generation starts with evolved traits.

## Test

```bash
.venv/bin/python test_sim.py
```

The checks cover reset, body heat (a dry night in a cave is survivable, wet and in the open is not), the policy's choices, trait mutation staying in range, and seeded training giving the same results twice.

## Files

| File | Purpose |
|---|---|
| `civilization/dynamics.py` | Physics for one person for one step, and interactions between people |
| `civilization/env.py` | The PettingZoo environment: terrain, resources, births and evolution |
| `civilization/policy.py` | The survival policy and how the traits shape it |
| `civilization/train.py` | Headless evolution, results to CSV |
| `civilization/ui.py` | Streamlit view |
