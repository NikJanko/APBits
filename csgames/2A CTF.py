import time
import sys
import os  

# 8x8
SHOW_VISUALS = False  
TRAINING_EPISODES = 100 

BASE_GRID = [
    [1, 1, 1, 1, 1, 1, 1, 1],
    [1, 3, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 1, 0, 1, 0, 1],
    [1, 0, 1, 0, 2, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 1, 3, 1],
    [1, 1, 1, 1, 1, 1, 1, 1]
]

# ISO HARDWARE BRAINS
ram_A = [0x00] * 65536  # Agent A
ram_B = [0x00] * 65536  # Agent B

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

def clamp_q(value, is_wall=False):
    min_val = -128 if is_wall else -120
    if value > 127: return 127 & 0xFF
    if value < min_val: return min_val & 0xFF
    return value & 0xFF

def get_heatmap_char(score):
    # 16 Categories (0-9, A-F). 
    # 3 categories for negative/bored values, 13 for positive/goal values
    if score < -60: return '0'
    if score < -20: return '1'
    if score < 0:   return '2'
    if score < 5:   return '3'
    if score < 10:  return '4'
    if score < 15:  return '5'
    if score < 20:  return '6'
    if score < 25:  return '7'
    if score < 30:  return '8'
    if score < 35:  return '9'
    if score < 40:  return 'A'
    if score < 45:  return 'B'
    if score < 50:  return 'C'
    if score < 55:  return 'D'
    if score < 60:  return 'E'
    return 'F'

def get_max_q(ram_array, my_x, my_y):
    best_overall = -128

    has_my_core = 1
    has_their_core = 0
    
    # Check the best action across ALL possible enemy locations
    for enemy_y in range(8):
        for enemy_x in range(8):
            if BASE_GRID[enemy_y][enemy_x] == 1: continue
            
            # Symmetrical State Builder
            state = (has_my_core << 13) | (has_their_core << 12) | (my_y << 9) | (my_x << 6) | (enemy_y << 3) | enemy_x
            
            for a in [0b00, 0b01, 0b10, 0b11]:
                score = read_signed_8bit(ram_array[(state << 2) | a])
                if score > best_overall:
                    best_overall = score
    return best_overall

def draw_dual_heatmap(ep):
    os.system('cls' if os.name == 'nt' else 'clear')
    print(f"\n================ PROGRESS HEATMAP: EPISODE {ep} ================")
    print("           [\033[92mAgent A\033[0m] [\033[91mAgent B\033[0m] side-by-side             ")
    print("==============================================================")
    for y, row in enumerate(BASE_GRID):
        line = "    " # Indent for aesthetics
        for x, tile in enumerate(row):
            if tile == 1: 
                line += "###"
            elif tile == 2: 
                line += " * "
            elif tile == 3: 
                line += " D "
            else:
                score_A = get_max_q(ram_A, x, y)
                char_A = get_heatmap_char(score_A)
                score_B = get_max_q(ram_B, x, y)
                char_B = get_heatmap_char(score_B)
                
                # Drawing Agent A's hex value (Green), a space, then Agent B's hex value (Red)
                line += f"\033[92m{char_A}\033[0m \033[91m{char_B}\033[0m "
        print(line)
    
    print("==============================================================")
    print(" HEX LEGEND: [0-2] Negative/Bored  |  [3-F] Positive (F is Goal)")
    print("==============================================================\n")

def choose_action(state, ram_array):
    if (tick_lfsr() & 0b00000011) == 0:  # 25% Explore
        return tick_lfsr() & 0b00000011
    
    best_score = -128 
    best_action = 0b00
    for a in [0b00, 0b01, 0b10, 0b11]:
        addr = (state << 2) | a
        score = read_signed_8bit(ram_array[addr])
        if score > best_score:
            best_score = score
            best_action = a
    return best_action

def draw_map(grid, A_x, A_y, B_x, B_y, has_core_A, has_core_B, clear_screen=False, ep=None):
    if clear_screen:
        os.system('cls' if os.name == 'nt' else 'clear')
        
    print("\n" + "="*30 + " - " + ep)
    for y, row in enumerate(grid):
        line = ""
        for x, tile in enumerate(row):
            if x == A_x and y == A_y: 
                line += "\033[94m[C]\033[0m" if has_core_A else "\033[92m[A]\033[0m"
            elif x == B_x and y == B_y:
                line += "\033[94m[C]\033[0m" if has_core_B else "\033[91m[B]\033[0m" 
            elif tile == 1: line += "###"
            elif tile == 2: line += " * "
            elif tile == 3: line += " D " 
            else: line += " . "
        print(line)
    
    print("="*30)
    print(" \033[92m[A]\033[0m Green  \033[91m[B]\033[0m Red  \033[94m[C]\033[0m Core Carrier")
    print("="*30)

# steal core game loop
def play_game(episodes=5):
    race_results = []
    
    for ep in range(episodes):
        grid = [row[:] for row in BASE_GRID]
        
        # A starts top-left, B starts bottom-left (both equal distance from core)
        A_x, A_y = 1, 1 
        B_x, B_y = 1, 6 
        has_core_A = 0
        has_core_B = 0
        turns = 0
        
        # Memory pointers for retroactive punishments
        addr_A = 0
        addr_B = 0
        
        while True:
            if SHOW_VISUALS:
                draw_map(grid, A_x, A_y, B_x, B_y, has_core_A, has_core_B, clear_screen=True, ep=f"Episode {ep+1}")
                time.sleep(0.05)  
                
            turns += 1
            
            # ==========================================
            # AGENT A's TURN
            # ==========================================
            # State structure: [My Core][Their Core][My Y][My X][Their Y][Their X]
            state_A = (has_core_A << 13) | (has_core_B << 12) | (A_y << 9) | (A_x << 6) | (B_y << 3) | B_x
            action_A = choose_action(state_A, ram_A)
            
            int_Ax, int_Ay = A_x, A_y
            if action_A == 0b00: int_Ay -= 1    
            elif action_A == 0b01: int_Ax += 1  
            elif action_A == 0b10: int_Ay += 1  
            elif action_A == 0b11: int_Ax -= 1  

            addr_A = (state_A << 2) | action_A
            target_tile_A = grid[int_Ay][int_Ax]
            terminal_A = False
            
            # Agent A Collision & Interaction Rules
            if target_tile_A == 1:  
                rew_A = -2
            elif (int_Ax == B_x and int_Ay == B_y): 
                if has_core_B == 1:
                    rew_A = 32 # Stole core
                    has_core_A, has_core_B = 1, 0
                    # Retro-punish B
                    ram_B[addr_B] = clamp_q(read_signed_8bit(ram_B[addr_B]) - 32) 
                elif has_core_A == 1:
                    rew_A = -32 # Got tagged
                    has_core_A, has_core_B = 0, 1
                    # Retro-reward B
                    ram_B[addr_B] = clamp_q(read_signed_8bit(ram_B[addr_B]) + 32)
                else:
                    rew_A = -2 
            elif target_tile_A == 2 and has_core_A == 0 and has_core_B == 0:  
                rew_A = 32 # Found Core on ground
                has_core_A = 1
                grid[int_Ay][int_Ax] = 0 
                A_x, A_y = int_Ax, int_Ay
            elif target_tile_A == 3 and has_core_A == 1:
                rew_A = 64 # Victory
                A_x, A_y = int_Ax, int_Ay
                terminal_A = True
            else:  
                rew_A = -1
                A_x, A_y = int_Ax, int_Ay
                
            if terminal_A:
                max_next_QA = 0
            else:
                next_state_A = (has_core_A << 13) | (has_core_B << 12) | (A_y << 9) | (A_x << 6) | (B_y << 3) | B_x
                max_next_QA = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    sq = read_signed_8bit(ram_A[(next_state_A << 2) | a])
                    if sq > max_next_QA: max_next_QA = sq
            
            ram_A[addr_A] = clamp_q(rew_A + max_next_QA, is_wall=(target_tile_A==1))

            if terminal_A:
                if SHOW_VISUALS: draw_map(grid, A_x, A_y, B_x, B_y, has_core_A, has_core_B, clear_screen=True, ep=f"Episode {ep+1}")
                print(f"*** Agent \033[95m[A] wins the race\033[0m in {turns} turns! ***\n")
                race_results.append(("Agent A", ep, turns))
                break

            # ==========================================
            # AGENT B's TURN
            # ==========================================
            state_B = (has_core_B << 13) | (has_core_A << 12) | (B_y << 9) | (B_x << 6) | (A_y << 3) | A_x
            action_B = choose_action(state_B, ram_B)
            
            int_Bx, int_By = B_x, B_y
            if action_B == 0b00: int_By -= 1    
            elif action_B == 0b01: int_Bx += 1  
            elif action_B == 0b10: int_By += 1  
            elif action_B == 0b11: int_Bx -= 1  

            addr_B = (state_B << 2) | action_B
            target_tile_B = grid[int_By][int_Bx]
            terminal_B = False
            
            # Agent B Collision & Interaction Rules
            if target_tile_B == 1:  
                rew_B = -2
            elif (int_Bx == A_x and int_By == A_y): 
                if has_core_A == 1:
                    rew_B = 32 # Stole core
                    has_core_B, has_core_A = 1, 0
                    # Retro-punish A
                    ram_A[addr_A] = clamp_q(read_signed_8bit(ram_A[addr_A]) - 32)
                elif has_core_B == 1:
                    rew_B = -32 # Got tagged
                    has_core_B, has_core_A = 0, 1
                    # Retro-reward A
                    ram_A[addr_A] = clamp_q(read_signed_8bit(ram_A[addr_A]) + 32)
                else:
                    rew_B = -2
            elif target_tile_B == 2 and has_core_A == 0 and has_core_B == 0:  
                rew_B = 32 # Found Core on ground
                has_core_B = 1
                grid[int_By][int_Bx] = 0 
                B_x, B_y = int_Bx, int_By
            elif target_tile_B == 3 and has_core_B == 1:
                rew_B = 64 # Victory
                B_x, B_y = int_Bx, int_By
                terminal_B = True
            else:  
                rew_B = -1
                B_x, B_y = int_Bx, int_By
                
            if terminal_B:
                max_next_QB = 0
            else:
                next_state_B = (has_core_B << 13) | (has_core_A << 12) | (B_y << 9) | (B_x << 6) | (A_y << 3) | A_x
                max_next_QB = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    sq = read_signed_8bit(ram_B[(next_state_B << 2) | a])
                    if sq > max_next_QB: max_next_QB = sq
            
            ram_B[addr_B] = clamp_q(rew_B + max_next_QB, is_wall=(target_tile_B==1))

            if terminal_B:
                if SHOW_VISUALS: draw_map(grid, A_x, A_y, B_x, B_y, has_core_A, has_core_B, clear_screen=True, ep=f"Episode {ep+1}")
                print(f"*** Agent \033[93m[B] wins the race\033[0m in {turns} turns! ***\n")
                race_results.append(("Agent B", ep, turns))
                break

            if turns > 5000:
                print(f"*** Timeout! Both Agents survived 5000 turns. ***")
                race_results.append(("Timeout", ep, turns))
                break
                
        # Dual Heatmap Generation every 10% of episodes ---
        if (ep + 1) % max(1, episodes // 10) == 0:
            draw_dual_heatmap(ep + 1)
            time.sleep(2.5)
            
    print("\n=== Summary of Race Results ===")
    a_wins = sum(1 for r in race_results if r[0] == "Agent A")
    b_wins = sum(1 for r in race_results if r[0] == "Agent B")
    n_wins = sum(1 for r in race_results if r[0] == "Timeout")
    print(f"Agent A Wins: {a_wins} | Agent B Wins: {b_wins} | Timeouts: {n_wins}")

if __name__ == "__main__":
    episodes = int(sys.argv[1]) if len(sys.argv) > 1 else TRAINING_EPISODES
    os.system('cls' if os.name == 'nt' else 'clear')
    play_game(episodes)