import time
import random
import sys
import os  

# CONFIG
SHOW_VISUALS = 0  
TRAINING_EPISODES = 50

# Base grid to reset the map each episode
BASE_GRID = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 3, 0, 0, 0, 0, 1, 2, 1, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 1, 1, 0, 0, 0, 0, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0, 1],
    [1, 1, 1, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
]

# H/W
ram = [0x00] * 2048  
actions = {0b00: "North", 0b01: "East", 0b10: "South", 0b11: "West"}
lfsr_register = 0xAB

def tick_lfsr():
    global lfsr_register
    lsb = lfsr_register & 0b00000001
    lfsr_register = lfsr_register >> 1
    xor_mask = (lsb * 0xFF) & 0xB4
    lfsr_register = lfsr_register ^ xor_mask
    return lfsr_register

def read_signed_8bit(hex_val):
    return hex_val - 256 if hex_val & 0b10000000 else hex_val

# Color mapping for our Q-Table Heatmap
def get_heatmap_color(score):
    if score >= 15:  return "\033[97m" # White (Best Path / Near Goal)
    if score >= 0:   return "\033[95m" # Purple (Good Path)
    if score >= -20: return "\033[93m" # Light Yellow (OK / Neutral)
    if score >= -50: return "\033[33m" # Orange (Bored)
    if score >= -90: return "\033[91m" # Light Red (Very Bored)
    return "\033[31m"                  # Dark Red (Apathetic / Dead End)

def choose_action(state):
    current_random_byte = tick_lfsr()

    if (current_random_byte & 0b00000011) == 0: # EXPLORE (25% chance)
        return tick_lfsr() & 0b00000011
    
    # EXPLOIT
    best_score = -128 
    best_action = 0b00
    
    for a in [0b00, 0b01, 0b10, 0b11]:
        addr = (state << 2) | a
        raw_score = ram[addr]
        signed_score = read_signed_8bit(raw_score)
        
        if signed_score > best_score:
            best_score = signed_score
            best_action = a
            
    return best_action

def draw_map(grid, agent_x, agent_y, has_core, visited=None, clear_screen=False):
    if clear_screen:
        os.system('cls' if os.name == 'nt' else 'clear')
        
    print("\n" + "="*48)
    for y, row in enumerate(grid):
        line = ""
        for x, tile in enumerate(row):
            if x == agent_x and y == agent_y: 
                line += "\033[94m[C]\033[0m" if has_core else "\033[92m[A]\033[0m"
            elif tile == 1: line += "###"
            elif tile == 2: line += " * "
            elif tile == 3: line += " D " 
            elif visited and (x, y) in visited: 
                state = (has_core << 8) | (y << 4) | x
                best_score = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    addr = (state << 2) | a
                    score = read_signed_8bit(ram[addr])
                    if score > best_score:
                        best_score = score
                
                color = get_heatmap_color(best_score)
                line += f"{color} █ \033[0m"
            else: line += " . "
        print(line)
    
    # VISUAL LEGEND
    print("="*48)
    print(" ICONS:   \033[92m[A]\033[0m Agent  \033[94m[C]\033[0m Carrying Core   * Core   D Drop")
    print(" HEATMAP: \033[97m█\033[0m Best Path  \033[95m█\033[0m Good  \033[93m█\033[0m OK  \033[33m█\033[0m Bored  \033[31m█\033[0m Dead End")
    print("="*48)

# GAME LOOP
def play_game(episodes=5):
    for ep in range(episodes):
        print(f"\n====================\nEpisode {ep+1} START\n====================")
        # time.sleep(1) 
        
        grid = [row[:] for row in BASE_GRID]
        agent_x, agent_y = 1, 1 
        has_core = 0
        turns = 0
        visited_path = set() 
        
        while True:
            visited_path.add((agent_x, agent_y)) 
            
            if SHOW_VISUALS:
                draw_map(grid, agent_x, agent_y, has_core, clear_screen=True)
                # time.sleep(0.02)  
                
            turns += 1
            state = (has_core << 8) | (agent_y << 4) | agent_x  
            chosen_action = choose_action(state)
            
            intended_x, intended_y = agent_x, agent_y
            if chosen_action == 0b00: intended_y -= 1    
            elif chosen_action == 0b01: intended_x += 1  
            elif chosen_action == 0b10: intended_y += 1  
            elif chosen_action == 0b11: intended_x -= 1  

            ram_addr = (state << 2) | chosen_action
            current_score_signed = read_signed_8bit(ram[ram_addr])
            target_tile = grid[intended_y][intended_x]

            # BELLMAN EQUATION
            if target_tile == 1:  
                reward = -2
                max_next_q = current_score_signed
                
            elif target_tile == 2 and has_core == 0:  
                if SHOW_VISUALS: print("   [+] Picked up the core!")
                reward = 32
                max_next_q = 0 # Terminal state for this phase
                has_core = 1
                grid[intended_y][intended_x] = 0 
                agent_x, agent_y = intended_x, intended_y
                
            elif target_tile == 3 and has_core == 1:
                reward = 32
                max_next_q = 0 # Terminal state for this phase
                agent_x, agent_y = intended_x, intended_y
                
            else:  
                # Empty Space. Cost of moving is -1, but we add the value of the next tile!
                reward = -1
                agent_x, agent_y = intended_x, intended_y
                
                # Peek at the best possible score of the NEXT tile we just stepped onto
                next_state = (has_core << 8) | (agent_y << 4) | agent_x
                max_next_q = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    sq = read_signed_8bit(ram[(next_state << 2) | a])
                    if sq > max_next_q: 
                        max_next_q = sq

            # Combine immediate reward with future gradient
            new_q = reward + max_next_q
            
            # Saturated Add Clamping (prevents hardware memory wrapping)
            min_val = -128 if target_tile == 1 else -120
            if new_q > 127: new_q = 127
            if new_q < min_val: new_q = min_val
            
            ram[ram_addr] = new_q & 0xFF
            # ---------------------------------------

            if target_tile == 3 and has_core == 1:
                draw_map(grid, agent_x, agent_y, has_core, visited=visited_path, clear_screen=True)
                print(f"*** Episode {ep+1} completed! Core delivered in {turns} turns! ***\n")
                time.sleep(.5) 
                break
                
            if turns > 10000:
                draw_map(grid, agent_x, agent_y, has_core, visited=visited_path, clear_screen=True)
                print(f"*** Episode {ep+1} timed out after 10000 turns. The agent is still learning... ***")
                time.sleep(1)
                break

# Run it! 
if __name__ == "__main__":
    episodes = int(sys.argv[1]) if len(sys.argv) > 1 else TRAINING_EPISODES
    print(f"Running with {episodes} episodes")
    time.sleep(1)
    play_game(episodes)