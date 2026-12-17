
import streamlit as st
import time
import numpy as np
import pandas as pd
from PIL import Image, ImageDraw
import os
import sys

root_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_path not in sys.path:
    sys.path.append(root_path)

from civilization.env import CivilizationEnv
from civilization.policy import choose_action
from civilization.dynamics import (
    GRID_SIZE, FOOD_TYPES,
    IDX_X, IDX_Y, IDX_HEALTH, IDX_CALORIES, IDX_AGE, IDX_TEMP, IDX_WETNESS,
)

st.set_page_config(layout="wide", page_title="Tribe survival simulation")

# Custom CSS
st.markdown("""
<style>
    .metric-card { padding: 10px; background-color: #262730; border-radius: 5px; margin-bottom: 5px; }
    .log-box { height: 250px; overflow-y: scroll; background-color: #0e1117; font-family: monospace; font-size: 0.9em; padding: 10px; border: 1px solid #444; color: #ddd; }
    .clock-box { font-size: 2.5em; font-weight: bold; text-align: center; background-color: #111; color: #0f0; padding: 15px; border-radius: 12px; border: 2px solid #555; margin-bottom: 20px; }
</style>
""", unsafe_allow_html=True)

st.title("Tribe survival simulation")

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

    env = st.session_state.env
    world_time = env.world_time
    actions = {
        agent: choose_action(env.civilizations[agent], world_time, env.terrain_map, env.water_map, env.food_map, env.traits_for(agent))
        for agent in active_agents
    }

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

# --- Map rendering with PIL ---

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

    if speed_mode:
        map_holder.caption("Map hidden while Speed Mode is on.")
    else:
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
