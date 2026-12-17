
import functools
import gymnasium
from gymnasium.spaces import Discrete, Box
from pettingzoo import ParallelEnv
import numpy as np
from civilization.dynamics import (
    initial_state, update_civilization, handle_interactions, 
    GRID_SIZE, FOOD_TYPES, 
    TERRAIN_PLAINS, TERRAIN_FOREST, TERRAIN_HILLS, TERRAIN_WATER, TERRAIN_CAVE
)

class CivilizationEnv(ParallelEnv):
    metadata = {
        "name": "civilization_v3",
        "render_modes": ["human"],
    }

    def __init__(self, render_mode=None):
        self.possible_agents = [f"civ_{i}" for i in range(5000)]
        self.agents = []
        self.render_mode = render_mode
        
        self.civ_names = ["Alpha", "Beta", "Gamma"]
        self.civ_traits = {name: np.random.uniform(0.1, 0.9, size=2) for name in self.civ_names}
        self.performance = {name: 0.0 for name in self.civ_names}
        self.generation = 1
        
        self.action_space_ = Discrete(9)
        # State vector size 12 now
        self.observation_space_ = Box(low=0.0, high=2000.0, shape=(12,), dtype=np.float32)
        
        self.civilizations = {}
        self.food_map = {}
        self.water_map = {}
        self.terrain_map = None
        self.world_time = 8 # Start morning
        self.timestep = 0
        self.max_steps = 25000

    def reset(self, seed=None, options=None):
        if seed is not None:
            np.random.seed(seed)  # ponytail: global NumPy seed; a per-env Generator if several envs run in one process
        # A wipeout starts the next generation. Pass options={"evolve": True/False} to decide explicitly.
        if (options or {}).get("evolve", self.timestep > 0 and len(self.agents) == 0):
            self.evolve_traits()
            
        self.agents = [f"civ_{i}" for i in range(10)] # Start with more
        self.agent_count = 10
        
        self.civ_map = {}
        self.gender_map = {}
        for i in range(10):
            agent = f"civ_{i}"
            self.civ_map[agent] = self.civ_names[i % 3]
            self.gender_map[agent] = "Male" if i % 2 == 0 else "Female"
            
        self.civilizations = {agent: initial_state(i % 3, is_infant=False) for i, agent in enumerate(self.agents)}
        self._generate_terrain()
        
        self.food_clusters = [(np.random.randint(100, 900), np.random.randint(100, 900)) for _ in range(8)]
        self.water_clusters = [(np.random.randint(0, GRID_SIZE), np.random.randint(0, GRID_SIZE)) for _ in range(4)]
        
        self.food_map = {}
        self.water_map = {}
        for _ in range(400): self._spawn_food()
        for _ in range(200): self._spawn_water()
            
        self.timestep = 0
        self.world_time = 8
        self.performance = {name: 0.0 for name in self.civ_names}
        
        observations = {agent: self.civilizations[agent] for agent in self.agents}
        infos = {agent: {"civ": self.civ_map[agent], "gender": self.gender_map[agent]} for agent in self.agents}
        return observations, infos

    def _generate_terrain(self):
        # 100x100 grid (scale 10)
        self.terrain_map = np.zeros((100, 100), dtype=int)
        
        # Forest areas
        for _ in range(15):
            cx, cy = np.random.randint(0, 100), np.random.randint(0, 100)
            r = np.random.randint(5, 12)
            yy, xx = np.ogrid[-cx:100-cx, -cy:100-cy]
            self.terrain_map[xx*xx + yy*yy <= r*r] = TERRAIN_FOREST
            
        # Hill areas
        for _ in range(10):
            cx, cy = np.random.randint(0, 100), np.random.randint(0, 100)
            r = np.random.randint(4, 10)
            yy, xx = np.ogrid[-cx:100-cx, -cy:100-cy]
            mask = xx*xx + yy*yy <= r*r
            self.terrain_map[mask] = TERRAIN_HILLS
            
            # Spawn Caves inside Hills
            if np.random.rand() < 0.6:
                cave_x = int(np.clip(cx + np.random.randint(-2, 3), 0, 99))
                cave_y = int(np.clip(cy + np.random.randint(-2, 3), 0, 99))
                self.terrain_map[cave_y, cave_x] = TERRAIN_CAVE

        # Water clusters
        for _ in range(6):
            cx, cy = np.random.randint(0, 100), np.random.randint(0, 100)
            r = np.random.randint(3, 7)
            yy, xx = np.ogrid[-cx:100-cx, -cy:100-cy]
            self.terrain_map[xx*xx + yy*yy <= r*r] = TERRAIN_WATER

    def traits_for(self, agent):
        """The evolved traits of this person's tribe, read by civilization.policy."""
        return self.civ_traits[self.civ_map[agent]]

    def evolve_traits(self):
        """Start the next generation: the best tribe's traits get a small mutation, the others copy it with a larger one."""
        if not self.performance: return
        best_civ = max(self.performance, key=self.performance.get)
        best_dna = self.civ_traits[best_civ]
        for civ in self.civ_names:
            if civ == best_civ:
                self.civ_traits[civ] = np.clip(best_dna + np.random.normal(0, 0.05, 2), 0.1, 1.0)
            else:
                self.civ_traits[civ] = np.clip(best_dna + np.random.normal(0, 0.2, 2), 0.1, 1.0)
        self.generation += 1

    def _spawn_food(self):
        food_names = list(FOOD_TYPES.keys())
        weights = [0.25, 0.2, 0.15, 0.1, 0.08, 0.06, 0.06, 0.04, 0.04, 0.02]
        food_type = np.random.choice(food_names, p=weights)
        center = self.food_clusters[np.random.randint(len(self.food_clusters))]
        x = int(np.clip(center[0] + np.random.normal(0, 50), 0, GRID_SIZE-1))
        y = int(np.clip(center[1] + np.random.normal(0, 50), 0, GRID_SIZE-1))
        self.food_map[(x, y)] = food_type

    def _spawn_water(self):
        center = self.water_clusters[np.random.randint(len(self.water_clusters))]
        x = int(np.clip(center[0] + np.random.normal(0, 60), 0, GRID_SIZE-1))
        y = int(np.clip(center[1] + np.random.normal(0, 60), 0, GRID_SIZE-1))
        self.water_map[(x, y)] = True

    def _spawn_agent(self, civ_name, x, y):
        if self.agent_count >= 5000: return
        new_agent = f"civ_{self.agent_count}"
        self.agent_count += 1
        self.agents.append(new_agent)
        self.civ_map[new_agent] = civ_name
        self.gender_map[new_agent] = np.random.choice(["Male", "Female"])
        civ_idx = self.civ_names.index(civ_name) if civ_name in self.civ_names else 0
        self.civilizations[new_agent] = initial_state(civ_idx, is_infant=True)
        self.civilizations[new_agent][0] = x
        self.civilizations[new_agent][1] = y

    def step(self, actions):
        observations, rewards, terminations, truncations, infos = {}, {}, {}, {}, {}
        # 1 step = 15 mins
        self.world_time = (self.world_time + 0.25) % 24
        
        if self.timestep % 4 == 0: self._spawn_food()
        if self.timestep % 8 == 0: self._spawn_water()
        
        interaction_logs = []
        for agent in self.agents:
            if agent in actions:
                current_state = self.civilizations[agent]
                next_state, dyn_info = update_civilization(
                    current_state, actions[agent], self.world_time, 
                    self.terrain_map, self.food_map, self.water_map
                )
                self.civilizations[agent] = next_state
                observations[agent] = next_state
                terminations[agent] = dyn_info["collapsed"]
                truncations[agent] = (self.timestep >= self.max_steps)
                rewards[agent] = 0.01 
                
                if "consumed" in dyn_info:
                    interaction_logs.append(f"🍴 {agent} ate {dyn_info['consumed']}")
                if "status" in dyn_info:
                    interaction_logs.append(f"⚠️ {agent}: {dyn_info['status']}")

                if not terminations[agent]:
                    self.performance[self.civ_map[agent]] += 0.02

        active_civs_dict = {a: s for a, s in self.civilizations.items() if a in self.agents and not terminations.get(a, False)}
        shared_logs, spawn_events = handle_interactions(active_civs_dict, self.civ_map, self.gender_map)
        interaction_logs.extend(shared_logs)
        
        for event in spawn_events:
            self._spawn_agent(event['civ'], event['x'], event['y'])
            self.performance[event['civ']] += 10.0
        
        active_agents = [a for a in self.agents if not terminations.get(a, False)]
        insight_text = f"T: {int(self.world_time):02d}:{(int(self.world_time*60)%60):02d} | Pop: {len(active_agents)}"
        all_dead = (len(active_agents) == 0)
        
        for agent in self.agents:
            infos[agent] = {
                "world_insight": insight_text,
                "interaction_logs": interaction_logs,
                "full_world_state": self.civilizations,
                "terrain_map": self.terrain_map,
                "world_time": self.world_time,
                "civ_map": self.civ_map,
                "all_dead": all_dead,
                "generation": self.generation
            }
            
        self.timestep += 1
        self.agents = active_agents
        return observations, rewards, terminations, truncations, infos

    def observation_space(self, agent): return self.observation_space_
    def action_space(self, agent): return self.action_space_
