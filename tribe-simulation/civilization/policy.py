"""The survival policy every person follows, tuned per tribe by two evolved traits.

traits[0], foraging urgency: higher means going for water and food earlier.
traits[1], caution: higher means heading for shelter sooner when cooling down, and resting sooner.
Both traits sit in [0.1, 1.0]. The environment mutates them between generations.
"""
import numpy as np

from civilization.dynamics import (
    IDX_X, IDX_Y, IDX_CALORIES, IDX_HYDRATION, IDX_STAMINA, IDX_TEMP,
    TERRAIN_CAVE, TERRAIN_FOREST, get_terrain_at,
)

REST = 0
NORTH, SOUTH, EAST, WEST = 1, 2, 3, 4
SHELTER = (TERRAIN_FOREST, TERRAIN_CAVE)
NEAREST_OF = 10  # ponytail: only the first 10 known resources are scanned, the full map if pathing matters


def is_night(world_time):
    return world_time >= 19 or world_time < 6


def move_towards(x, y, tx, ty):
    dx, dy = tx - x, ty - y
    if abs(dx) > abs(dy):
        return EAST if dx > 0 else WEST
    return NORTH if dy > 0 else SOUTH


def nearest(x, y, points):
    return min(points, key=lambda p: max(abs(x - p[0]), abs(y - p[1])))


def nearest_shelter(x, y, terrain_map):
    """Centre of the closest forest or cave tile, in world units (tiles are 10 x 10)."""
    tiles = np.argwhere(np.isin(terrain_map, SHELTER))  # rows are (ty, tx)
    if len(tiles) == 0:
        return None
    ty, tx = tiles[np.argmin(np.maximum(np.abs(tiles[:, 1] * 10 + 5 - x), np.abs(tiles[:, 0] * 10 + 5 - y)))]
    return tx * 10 + 5, ty * 10 + 5


def choose_action(state, world_time, terrain_map, water_map, food_map, traits):
    """Survival order: warmth, thirst, hunger, sleep, then wander."""
    forage, caution = float(traits[0]), float(traits[1])
    x, y = state[IDX_X], state[IDX_Y]
    sheltered = get_terrain_at(x, y, terrain_map) in SHELTER

    if state[IDX_TEMP] < 35.5 + 1.5 * caution or (is_night(world_time) and caution > 0.5):
        if sheltered:
            return REST
        target = nearest_shelter(x, y, terrain_map)
        if target is not None:
            return move_towards(x, y, *target)
    if state[IDX_HYDRATION] < 30 + 60 * forage and water_map:
        return move_towards(x, y, *nearest(x, y, list(water_map)[:NEAREST_OF]))
    if state[IDX_CALORIES] < 500 + 1000 * forage and food_map:
        return move_towards(x, y, *nearest(x, y, list(food_map)[:NEAREST_OF]))
    if state[IDX_STAMINA] < 20 + 40 * caution:
        return REST
    return int(np.random.randint(1, 9))
