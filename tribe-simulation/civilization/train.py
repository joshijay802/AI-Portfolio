
import os
import sys
import numpy as np
import pickle
import time

# Ensure root is in path
root_path = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if root_path not in sys.path:
    sys.path.append(root_path)

from civilization.env import CivilizationEnv
from civilization.dynamics import (
    IDX_X, IDX_Y, IDX_CALORIES, IDX_HYDRATION, IDX_STAMINA, IDX_AGE, IDX_TEMP, IDX_WETNESS,
    AGE_INFANT
)

def train_evolutionary(num_generations=50):
    print(f"Starting Evolutionary Training 3.0 (Caves & Hydro)...")
    env = CivilizationEnv()
    
    best_overall_score = -1
    best_overall_dna = None
    
    for gen in range(1, num_generations + 1):
        obs, infos = env.reset()
        done = False
        total_steps = 0
        
        while not done and total_steps < 8000:
            actions = {}
            active_agents = env.agents
            if not active_agents:
                break
                
            for agent in active_agents:
                state = env.civilizations[agent]
                x, y = state[IDX_X], state[IDX_Y]
                cal, hydro, stam = state[IDX_CALORIES], state[IDX_HYDRATION], state[IDX_STAMINA]
                temp, wet = state[IDX_TEMP], state[IDX_WETNESS]
                
                # DNA Weighting (Simple Utility Brain)
                # Goal: survive as long as possible
                is_night = env.world_time >= 19 or env.world_time < 6
                
                # Decision Tree
                action = 0
                if temp < 36.0 or wet > 0.5:
                    # Danger: seek shelter (simplified)
                    action = np.random.randint(1, 9)
                elif hydro < 50:
                    target_map = env.water_map
                    # Move to water
                elif cal < 800:
                    target_map = env.food_map
                    # Move to food
                elif stam < 30 or (is_night and stam < 70):
                    action = 0 # Sleep
                else:
                    action = np.random.randint(1, 9)
                    
                # Simple navigation for training
                if action != 0:
                    # (Navigation omitted for brevity, will use random move during training to favor DNA selection)
                    action = np.random.randint(1, 9)
                
                actions[agent] = action
            
            obs, rewards, terms, truncs, infos = env.step(actions)
            total_steps += 1
            if not env.agents: done = True

        gen_score = sum(env.performance.values())
        print(f"Gen {gen} Finished | Score: {gen_score:.2f} | Pop: {len(env.agents)}")
        
        if gen_score > best_overall_score:
            best_overall_score = gen_score
            best_overall_dna = env.civ_traits.copy()
            print(f"New DNA Record Captured.")

    if best_overall_dna:
        with open("best_dna.pkl", "wb") as f:
            pickle.dump(best_overall_dna, f)
        print("Model saved as best_dna.pkl")

if __name__ == "__main__":
    train_evolutionary(200)
