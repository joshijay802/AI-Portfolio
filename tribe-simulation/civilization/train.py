"""Evolve each tribe's survival traits over generations, headless.

Usage: python -m civilization.train [generations] [max_steps] [seed]

A generation runs until every person has died or `max_steps` (15 minutes each) pass.
Then the best tribe's traits are kept with a small mutation and copied to the others
with a larger one (CivilizationEnv.evolve_traits). Results go to results/training.csv.
"""
import csv
import sys
from pathlib import Path

import numpy as np

from civilization.env import CivilizationEnv
from civilization.policy import choose_action


def run_generation(env, max_steps):
    steps = 0
    peak = len(env.agents)
    while env.agents and steps < max_steps:
        actions = {
            a: choose_action(env.civilizations[a], env.world_time, env.terrain_map, env.water_map, env.food_map, env.traits_for(a))
            for a in env.agents
        }
        env.step(actions)
        peak = max(peak, len(env.agents))
        steps += 1
    return steps, peak


def train(generations=20, max_steps=2000, seed=0, out="results/training.csv"):
    np.random.seed(seed)
    env = CivilizationEnv()
    rows = []
    for gen in range(1, generations + 1):
        env.reset(options={"evolve": gen > 1})
        traits = {civ: env.civ_traits[civ].round(2).tolist() for civ in env.civ_names}
        steps, peak = run_generation(env, max_steps)
        best = max(env.performance, key=env.performance.get)
        rows.append({
            "generation": gen,
            "survived_hours": steps / 4,
            "alive_at_end": len(env.agents),
            "peak_population": peak,
            "best_tribe": best,
            "best_score": round(env.performance[best], 1),
            "best_traits": traits[best],
        })
        print(" | ".join(f"{k}={v}" for k, v in rows[-1].items()))

    Path(out).parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {out}")
    return rows


if __name__ == "__main__":
    args = [int(a) for a in sys.argv[1:4]]
    train(*args)
