
import streamlit as st
import time
import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from matplotlib.offsetbox import OffsetImage, AnnotationBbox
from PIL import Image
import os
import sys

root_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_path not in sys.path:
    sys.path.append(root_path)

from civilization.env import CivilizationEnv
from civilization.dynamics import (
    GRID_SIZE, FOOD_TYPES, TERRAIN_SPEED,
    IDX_X, IDX_Y, IDX_HEALTH, IDX_CALORIES, IDX_HYDRATION, IDX_STAMINA, IDX_AGE, IDX_TEMP, IDX_WETNESS,
    TERRAIN_FOREST, TERRAIN_HILLS, TERRAIN_WATER, TERRAIN_PLAINS, TERRAIN_CAVE
)
from matplotlib.colors import ListedColormap
TERRAIN_COLORS = ['#4caf50', '#1b5e20', '#6d4c41', '#0277bd', '#111111']
TERRAIN_CMAP = ListedColormap(TERRAIN_COLORS)

st.set_page_config(layout="wide", page_title="Evolution 3.0: The Shelter Age")

# Custom CSS
st.markdown("""
<style>
    .metric-card { padding: 10px; background-color: #262730; border-radius: 5px; margin-bottom: 5px; }
    .log-box { height: 250px; overflow-y: scroll; background-color: #0e1117; font-family: monospace; font-size: 0.9em; padding: 10px; border: 1px solid #444; color: #ddd; }
    .clock-box { font-size: 2.5em; font-weight: bold; text-align: center; background-color: #111; color: #0f0; padding: 15px; border-radius: 12px; border: 2px solid #555; margin-bottom: 20px; }
</style>
""", unsafe_allow_html=True)

st.title("Evolution 3.0: The Shelter Age")

if 'env' not in st.session_state:
    st.session_state.env = CivilizationEnv()
    obs, info = st.session_state.env.reset()
    st.session_state.interaction_history = []
    st.session_state.timestep = 0
    st.session_state.auto_step = False

def run_step():
    active_agents = st.session_state.env.agents
    if not active_agents:
        st.session_state.env.reset()
        st.session_state.interaction_history.append("🔄 SPECIES WIPEOUT. Evolution advances.")
        st.rerun()
        return

    actions = {}
    full_state = st.session_state.env.civilizations
    world_time = st.session_state.env.world_time
    terrain_map = st.session_state.env.terrain_map
    
    for agent in active_agents:
        s = full_state[agent]
        x, y = s[IDX_X], s[IDX_Y]
        cal, hydro, stam = s[IDX_CALORIES], s[IDX_HYDRATION], s[IDX_STAMINA]
        age, temp, wet = s[IDX_AGE], s[IDX_TEMP], s[IDX_WETNESS]
        
        # UtilityBrain Heuristic
        # Survival hierarchy: 1. Temp, 2. Thirst, 3. Hunger, 4. Sleep
        is_cold = temp < 36.5
        is_night = world_time >= 19 or world_time < 6
        
        target_map = None
        action = 0
        
        if is_cold:
            # SHIvering? Seek Cave or Forest
            # Scan nearby terrain logic simplified for heuristic
            action = np.random.randint(1, 9) # Placeholder for better pathing
        elif hydro < 60:
            target_map = st.session_state.env.water_map
        elif cal < 1000:
            target_map = st.session_state.env.food_map
        elif stam < 40 or (is_night and stam < 80):
            action = 0 # Sleep
        else:
            action = np.random.randint(1, 9)

        if target_map and action != 0:
            locs = list(target_map.keys())
            if locs:
                subset = locs[:10] # Speed up
                dists = [max(abs(x-lx), abs(y-ly)) for lx, ly in subset]
                target = subset[np.argmin(dists)]
                dx, dy = target[0]-x, target[1]-y
                if abs(dx) > abs(dy): action = 3 if dx > 0 else 4
                else: action = 1 if dy > 0 else 2
        
        actions[agent] = action

    obs, r, t, tr, infos = st.session_state.env.step(actions)
    
    if active_agents:
        first_agent = active_agents[0]
        if first_agent in infos:
            logs = infos[first_agent].get("interaction_logs", [])
            st.session_state.interaction_history.extend([f"[{int(world_time):02d}:00] {l}" for l in logs])
    
    st.session_state.timestep += 1

# Controls Layout
c1, c2, c3 = st.columns([1, 1, 2])
with c1:
    if st.button("Manual Step", width='stretch'): run_step()
    if st.button("Reset Simulation", width='stretch'):
        st.session_state.env.reset()
        st.session_state.interaction_history = []
        st.rerun()

with c2:
    st.session_state.auto_step = st.checkbox("Auto-Evolve", value=st.session_state.auto_step)
    speed_mode = st.checkbox("Speed Mode (No Map)", value=False)

with c3:
    tw = st.session_state.env.world_time
    is_d = 6 <= tw < 18
    st.markdown(f'<div class="clock-box">{"☀️" if is_d else "🌙"} {int(tw):02d}:{(int(tw*60)%60):02d}</div>', unsafe_allow_html=True)

if st.session_state.auto_step:
    # Run 2 steps per refresh for smooth, live but fast movement
    for _ in range(2):
        run_step()

# --- Ultra-Fast PIL Rendering Engine ---
from PIL import Image, ImageDraw

@st.cache_resource
def get_base_terrain_image():
    tm = st.session_state.env.terrain_map
    # Scale 100x100 to 1000x1000
    img = Image.new('RGB', (GRID_SIZE, GRID_SIZE))
    draw = ImageDraw.Draw(img)
    # 0: Plains, 1: Forest, 2: Hills, 3: Water, 4: Cave
    colors = {0: '#4caf50', 1: '#1b5e20', 2: '#6d4c41', 3: '#0277bd', 4: '#111111'}
    
    for y in range(100):
        for x in range(100):
            c = colors.get(tm[y, x], '#000000')
            draw.rectangle([x*10, (99-y)*10, (x+1)*10, (99-y+1)*10], fill=c)
    return img

m1, m2 = st.columns([2, 1])

with m1:
    map_holder = st.empty()
    # 1. Create/Get base terrain
    world_img = get_base_terrain_image().copy()
    draw = ImageDraw.Draw(world_img)
    
    # 2. Night Filter
    time_val = st.session_state.env.world_time
    is_day = 6 <= time_val < 18
    if not is_day:
        overlay = Image.new('RGBA', (GRID_SIZE, GRID_SIZE), (0, 0, 0, 100))
        world_img.paste(overlay, (0, 0), overlay)

    # 3. Resources
    # Simplified to single pixels or small squares for speed
    fm = st.session_state.env.food_map
    for (fx, fy), ft in fm.items():
        c = FOOD_TYPES.get(ft, {}).get("color", "white")
        # Invert Y for PIL (0,0 is top left)
        # Grid is 1000x1000, 0,0 is bottom left
        py = GRID_SIZE - fy
        draw.rectangle([fx-2, py-2, fx+2, py+2], fill=c)

    wm = st.session_state.env.water_map
    for (wx, wy) in wm.keys():
        py = GRID_SIZE - wy
        draw.ellipse([wx-2, py-2, wx+2, py+2], fill='#81d4fa')

    # 4. Agents
    civs = st.session_state.env.civilizations
    active = st.session_state.env.agents
    for aid in active:
        s = civs[aid]
        ax, ay = int(s[IDX_X]), int(GRID_SIZE - s[IDX_Y])
        is_baby = s[IDX_AGE] < 200
        
        c_name = st.session_state.env.civ_map.get(aid, "Alpha")
        ac = (0, 255, 255) if c_name == "Alpha" else (255, 0, 0) if c_name == "Beta" else (0, 255, 0)
        
        size = 2 if is_baby else 5
        # Status indications via borders
        outline = None
        if s[IDX_WETNESS] > 0.5: outline = (0, 0, 255)
        elif s[IDX_TEMP] < 35.5: outline = (255, 0, 255)
        
        draw.rectangle([ax-size, ay-size, ax+size, ay+size], fill=ac, outline=outline)

    map_holder.image(np.array(world_img), width='stretch')

with m2:
    st.subheader("Vitals Monitor")
    if active:
        # Optimization: Only process top 8 for speed
        vdata = []
        for aid in active[:8]:
            s = civs[aid]
            vdata.append({
                "ID": aid,
                "Health": f"{int(s[IDX_HEALTH])}%",
                "Cals": int(s[IDX_CALORIES])
            })
        st.dataframe(pd.DataFrame(vdata), width='stretch', hide_index=True)
    
    st.subheader("Event Horizon")
    hist = st.session_state.interaction_history[-20:]
    st.markdown(f'<div class="log-box">{"<br>".join(reversed(hist))}</div>', unsafe_allow_html=True)

if st.session_state.auto_step:
    time.sleep(0.01) # Critical for stability
    st.rerun()
