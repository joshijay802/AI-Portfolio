
import numpy as np

# Grid Constants
GRID_SIZE = 1000

# Terrain Types
TERRAIN_PLAINS = 0
TERRAIN_FOREST = 1
TERRAIN_HILLS = 2
TERRAIN_WATER = 3
TERRAIN_CAVE = 4

TERRAIN_SPEED = {
    TERRAIN_PLAINS: 20,
    TERRAIN_FOREST: 12, # Dense vegetation
    TERRAIN_HILLS: 8,   # Steep
    TERRAIN_WATER: 10,  # Drag of water
    TERRAIN_CAVE: 8     # Dark and narrow
}

# Thermodynamics Factors (Cooling Factor)
# Higher = faster heat loss
TERRAIN_THERMAL = {
    TERRAIN_PLAINS: 1.0,  # Exposed to wind
    TERRAIN_FOREST: 0.6,  # Shelter from trees
    TERRAIN_HILLS: 1.2,   # Exposed and high
    TERRAIN_WATER: 2.0,   # Immersion
    TERRAIN_CAVE: 0.1     # Natural insulation
}

# Evolution 3.0 Constants
MAX_HEALTH = 100.0
MAX_STAMINA = 100.0
MAX_CALORIES = 2000.0
IDEAL_TEMP = 37.0
CAVE_AMBIENT = 18.0   # Caves are stable

# Physics Constants
BASE_COOLING_RATE = 0.02
BODY_HEAT = 0.4  # degrees a body can make back per step while below IDEAL_TEMP; enough for open ground by day, not by night
WETNESS_COOLING_MULTIPLIER = 5.0
DRYING_RATE = 0.01

# Metabolism
BASE_METABOLISM = 0.5
MOVE_COST_BASE = 2.0
GROWTH_COST = 1.0

# Life Cycle
AGE_INFANT = 200
AGE_ELDER = 800
MAX_LIFESPAN = 1200

# Resources
FOOD_TYPES = {
    "Berries": {"cal": 150, "health": 2, "color": "#2ecc71"},
    "Wild Fruit": {"cal": 250, "health": 5, "color": "#27ae60"},
    "Roots": {"cal": 200, "health": 0, "color": "#d35400"},
    "Grain": {"cal": 400, "health": 1, "color": "#f1c40f"},
    "Mushrooms": {"cal": 100, "health": 10, "color": "#9b59b6"},
    "Honey": {"cal": 300, "health": 20, "color": "#e67e22"},
    "Eggs": {"cal": 350, "health": 10, "color": "#ecf0f1"},
    "Fish": {"cal": 500, "health": 5, "color": "#3498db"},
    "Small Game": {"cal": 800, "health": 8, "color": "#c0392b"},
    "Large Game": {"cal": 2000, "health": 25, "color": "#7f8c8d"}
}

# Entity State Index
# [x, y, health, calories, hydration, stamina, age, body_temp, wood, stone, tool_level, wetness]
IDX_X = 0
IDX_Y = 1
IDX_HEALTH = 2
IDX_CALORIES = 3
IDX_HYDRATION = 4
IDX_STAMINA = 5
IDX_AGE = 6
IDX_TEMP = 7
IDX_WOOD = 8
IDX_STONE = 9
IDX_TOOL = 10
IDX_WETNESS = 11

def initial_state(civ_idx=0, is_infant=False):
    """Returns the initial state vector."""
    if civ_idx == 0: x, y = np.random.randint(50, 150), np.random.randint(50, 150)
    elif civ_idx == 1: x, y = np.random.randint(850, 950), np.random.randint(50, 150)
    else: x, y = np.random.randint(450, 550), np.random.randint(850, 950)
    
    age = 0 if is_infant else 250
    calories = 500 if is_infant else 1500
    return np.array([
        x, y, 
        MAX_HEALTH, calories, 100.0, MAX_STAMINA, 
        age, IDEAL_TEMP, 
        0, 0, 0, 0.0
    ], dtype=np.float32)

def get_terrain_at(x, y, terrain_map):
    tx, ty = int(x // 10), int(y // 10)
    h, w = terrain_map.shape
    tx = max(0, min(tx, w-1))
    ty = max(0, min(ty, h-1))
    return terrain_map[ty, tx]

def get_world_temp(world_time, terrain_type):
    # Base temp cycle: 5°C at night to 25°C at day
    # Hour 14 (2 PM) is peak, Hour 4 AM is low
    cycle = np.sin((world_time - 8) * (np.pi / 12)) # Peak at 14, low at 02
    base_temp = 15.0 + (10.0 * cycle)
    
    if terrain_type == TERRAIN_CAVE:
        return CAVE_AMBIENT
    return base_temp

def update_civilization(state, action_code, world_time, terrain_map, food_map, water_map):
    """
    Hydro-Thermal Simulation Step.
    """
    s = state.copy()
    x, y = s[IDX_X], s[IDX_Y]
    health = s[IDX_HEALTH]
    cal = s[IDX_CALORIES]
    hydro = s[IDX_HYDRATION]
    stamina = s[IDX_STAMINA]
    age = s[IDX_AGE]
    body_temp = s[IDX_TEMP]
    wetness = s[IDX_WETNESS]
    
    dyn_info = {}
    
    terrain_type = get_terrain_at(x, y, terrain_map)
    ambient_temp = get_world_temp(world_time, terrain_type)
    
    # --- 1. Hydro Logic ---
    if terrain_type == TERRAIN_WATER:
        wetness = 1.0 # Instant soaking
    else:
        wetness = max(0, wetness - DRYING_RATE)
        
    # --- 2. Advanced Thermodynamics ---
    # CoolingFactor = BaseRate * TerrainInsulation * WetnessPenalty
    cooling_factor = BASE_COOLING_RATE * TERRAIN_THERMAL.get(terrain_type, 1.0)
    if wetness > 0:
        cooling_factor *= (1.0 + wetness * WETNESS_COOLING_MULTIPLIER)
    
    temp_diff = ambient_temp - body_temp
    # Body temp tends towards ambient at a rate relative to cooling factor
    body_temp += temp_diff * cooling_factor
    # The body makes its own heat, up to IDEAL_TEMP. Shelter and dry skin decide whether that is enough.
    if body_temp < IDEAL_TEMP:
        body_temp = min(IDEAL_TEMP, body_temp + BODY_HEAT)
    
    # Hypothermia Thresholds
    if body_temp < 35.0:
        severity = 35.0 - body_temp
        health -= severity * 0.2
        dyn_info["status"] = "Hypothermia"
    elif body_temp > 39.0:
        severity = body_temp - 39.0
        health -= severity * 0.5
        dyn_info["status"] = "Heatstroke"

    # --- 3. Metabolism & Aging ---
    age += 1
    cal -= BASE_METABOLISM
    if age < AGE_INFANT: cal -= GROWTH_COST
    
    if cal <= 0: health -= 0.5
    if hydro <= 0: health -= 1.0
    
    speed = TERRAIN_SPEED.get(terrain_type, 20)
    
    if action_code == 0:
        # Rest: recovers more stamina if in shelter
        rest_gain = 5.0 if terrain_type in [TERRAIN_CAVE, TERRAIN_FOREST] else 3.0
        stamina = min(MAX_STAMINA, stamina + rest_gain)
    elif 1 <= action_code <= 8 and stamina > 0:
        dx, dy = 0, 0
        if action_code in [1, 5, 6]: dy = speed
        elif action_code in [2, 7, 8]: dy = -speed
        if action_code in [3, 5, 7]: dx = speed
        elif action_code in [4, 6, 8]: dx = -speed
        
        x = np.clip(x + dx, 0, GRID_SIZE-1)
        y = np.clip(y + dy, 0, GRID_SIZE-1)
        
        cal -= MOVE_COST_BASE * (1.2 if terrain_type == TERRAIN_HILLS else 1.0)
        stamina -= 1.5 # Movement is tiring
        
    # --- 4. Consumption ---
    PICKUP_RADIUS = 25
    
    # Food
    consumed_food = None
    for fx, fy in list(food_map.keys()):
        if abs(x - fx) <= PICKUP_RADIUS and abs(y - fy) <= PICKUP_RADIUS:
            consumed_food = (fx, fy)
            break
    if consumed_food:
        f_type = food_map[consumed_food]
        stats = FOOD_TYPES.get(f_type, {"cal": 150, "health": 2})
        cal = min(MAX_CALORIES, cal + stats['cal'])
        health = min(MAX_HEALTH, health + stats['health'])
        del food_map[consumed_food]
        dyn_info["consumed"] = f_type

    # Water
    consumed_water = None
    for wx, wy in list(water_map.keys()):
        if abs(x - wx) <= PICKUP_RADIUS and abs(y - wy) <= PICKUP_RADIUS:
            consumed_water = (wx, wy)
            break
    if consumed_water:
        hydro = 100.0
        del water_map[consumed_water]
        
    # Natural Death
    if age > MAX_LIFESPAN or health <= 0:
        if age > MAX_LIFESPAN and np.random.rand() < 0.05: health = 0
        else: pass

    # Update State
    s[IDX_X], s[IDX_Y] = x, y
    s[IDX_HEALTH] = health
    s[IDX_CALORIES] = cal
    s[IDX_HYDRATION] = hydro
    s[IDX_STAMINA] = stamina
    s[IDX_AGE] = age
    s[IDX_TEMP] = body_temp
    s[IDX_WETNESS] = wetness
    
    return s, {"collapsed": health <= 0, **dyn_info}

def handle_interactions(civilizations, civ_map, gender_map):
    log = []
    spawn_events = []
    agents = list(civilizations.keys())
    
    for i in range(len(agents)):
        for j in range(i + 1, len(agents)):
            a1, a2 = agents[i], agents[j]
            s1, s2 = civilizations[a1], civilizations[a2]
            dist = max(abs(s1[IDX_X] - s2[IDX_X]), abs(s1[IDX_Y] - s2[IDX_Y]))
            
            if dist <= 30:
                age1, age2 = s1[IDX_AGE], s2[IDX_AGE]
                is_infant1 = age1 < AGE_INFANT
                is_infant2 = age2 < AGE_INFANT
                
                # Feeding infants
                if is_infant1 and not is_infant2 and s2[IDX_CALORIES] > 600:
                    s2[IDX_CALORIES] -= 300
                    s1[IDX_CALORIES] += 300
                    log.append(f"🍼 {a2} fed infant {a1}")
                elif is_infant2 and not is_infant1 and s1[IDX_CALORIES] > 600:
                    s1[IDX_CALORIES] -= 300
                    s2[IDX_CALORIES] += 300
                    log.append(f"🍼 {a1} fed infant {a2}")
                # Huddling for warmth
                elif s1[IDX_TEMP] < 36.5 or s2[IDX_TEMP] < 36.5:
                    avg_t = (s1[IDX_TEMP] + s2[IDX_TEMP]) / 2.0
                    s1[IDX_TEMP] = s1[IDX_TEMP] * 0.9 + avg_t * 0.1
                    s2[IDX_TEMP] = s2[IDX_TEMP] * 0.9 + avg_t * 0.1
                # Mating
                elif not is_infant1 and not is_infant2:
                    if s1[IDX_HEALTH] > 60 and s2[IDX_HEALTH] > 60 and s1[IDX_CALORIES] > 1000:
                        if civ_map[a1] == civ_map[a2] and gender_map[a1] != gender_map[a2]:
                            if np.random.rand() < 0.03:
                                log.append(f"👶 {a1} and {a2} had a baby!")
                                spawn_events.append({'civ': civ_map[a1], 'x': s1[IDX_X], 'y': s1[IDX_Y]})
                                
    return log, spawn_events
