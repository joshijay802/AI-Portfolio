"""Checks for the simulation. Run: python test_sim.py"""
import csv
import tempfile
from pathlib import Path

import numpy as np

from civilization.dynamics import (
    IDX_HEALTH, IDX_HYDRATION, IDX_TEMP, IDX_WETNESS, IDX_X, IDX_Y,
    TERRAIN_CAVE, TERRAIN_PLAINS, initial_state, update_civilization,
)
from civilization.env import CivilizationEnv
from civilization.policy import REST, choose_action
from civilization.train import train


def world(terrain):
    return np.full((100, 100), terrain, dtype=int)


def person(x=500, y=500):
    s = initial_state(0)
    s[IDX_X], s[IDX_Y] = x, y
    return s


def run(state, terrain_map, hours, start=2.0, action=REST):
    for step in range(hours * 4):
        state, info = update_civilization(state, action, (start + step / 4) % 24, terrain_map, {}, {})
    return state, info


def test_reset():
    env = CivilizationEnv()
    obs, infos = env.reset(seed=1)
    assert len(env.agents) == 10
    assert {infos[a]["civ"] for a in env.agents} == {"Alpha", "Beta", "Gamma"}
    assert all(obs[a][IDX_HEALTH] == 100 for a in env.agents)
    _, _, _, _, infos = env.step({a: REST for a in env.agents})
    assert "Pop: 10" in infos[env.agents[0]]["world_insight"]


def test_body_heat_and_shelter():
    rested, _ = run(person(), world(TERRAIN_CAVE), hours=10)
    assert rested[IDX_TEMP] >= 36.5, rested[IDX_TEMP]  # a dry night in a cave is survivable

    soaked = person()
    soaked[IDX_WETNESS] = 1.0
    out, info = run(soaked, world(TERRAIN_PLAINS), hours=2)
    assert out[IDX_TEMP] < 35 and info.get("status") == "Hypothermia"  # wet and in the open at night is not


def test_policy():
    cave_corner = world(TERRAIN_PLAINS)
    cave_corner[90:, 90:] = TERRAIN_CAVE  # shelter to the north-east
    cold = person(100, 100)
    cold[IDX_TEMP] = 34.0
    traits = (0.5, 0.5)
    assert choose_action(cold, 12.0, cave_corner, {}, {}, traits) in (1, 3)  # heads north or east
    cold[IDX_X], cold[IDX_Y] = 950, 950
    assert choose_action(cold, 12.0, cave_corner, {}, {}, traits) == REST  # already sheltered

    thirsty = person(100, 100)
    thirsty[IDX_HYDRATION] = 20
    assert choose_action(thirsty, 12.0, cave_corner, {(100, 400): True}, {}, traits) == 1  # north, to the water


def test_evolution():
    env = CivilizationEnv()
    env.reset(seed=2)
    env.performance = {"Alpha": 5.0, "Beta": 1.0, "Gamma": 0.0}
    before = {c: t.copy() for c, t in env.civ_traits.items()}
    env.evolve_traits()
    assert env.generation == 2
    for civ, t in env.civ_traits.items():
        assert np.all((0.1 <= t) & (t <= 1.0)) and not np.array_equal(t, before[civ])


def test_training_is_reproducible():
    with tempfile.TemporaryDirectory() as tmp:
        a = train(generations=2, max_steps=300, seed=3, out=f"{tmp}/a.csv")
        b = train(generations=2, max_steps=300, seed=3, out=f"{tmp}/b.csv")
        assert a == b
        assert len(list(csv.DictReader(open(Path(tmp) / "a.csv")))) == 2


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
    print("All checks passed.")
