import time
import random
import sys
import os  

# 8x8 grid
SHOW_VISUALS = False  
TRAINING_EPISODES = 100 

BASE_GRID = [
    [1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 1, 0, 0, 0, 1],
    [1, 0, 1, 1, 0, 1, 0, 1],
    [1, 0, 1, 0, 0, 1, 3, 1],
    [1, 0, 0, 0, 1, 0, 0, 1],
    [1, 0, 1, 0, 2, 0, 0, 1],
    [1, 0, 0, 0, 1, 1, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1]
]

# ISO HARDWARE BRAINS
ram_A = [0x00] * 32768  # Agent A (Runner)
ram_B = [0x00] * 16384  # Agent B (Hunter)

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

# Clamp bellman eqn (FML)
def clamp_q(value, is_wall=False):
    min_val = -128 if is_wall else -120
    if value > 127: return 127 & 0xFF
    if value < min_val: return min_val & 0xFF
    return value & 0xFF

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

def draw_map(grid, A_x, A_y, B_x, B_y, has_core, clear_screen=False, ep=None):
    if clear_screen:
        os.system('cls' if os.name == 'nt' else 'clear')
        
    print("\n" + "="*30 + " - " + ep)
    for y, row in enumerate(grid):
        line = ""
        for x, tile in enumerate(row):
            if x == A_x and y == A_y: 
                line += "\033[94m[C]\033[0m" if has_core else "\033[92m[A]\033[0m"
            elif x == B_x and y == B_y:
                line += "\033[91m[B]\033[0m" # Red Hunter
            elif tile == 1: line += "###"
            elif tile == 2: line += " * "
            elif tile == 3: line += " D " 
            else: line += " . "
        print(line)
    
    print("="*30)
    print(" \033[92m[A]\033[0m Runner  \033[91m[B]\033[0m Hunter  \033[94m[C]\033[0m Core")
    print("="*30)

# Game loop
def play_game(episodes=5):
    escaped_check = []
    for ep in range(episodes):
        grid = [row[:] for row in BASE_GRID]
        
        A_x, A_y = 1, 1 
        B_x, B_y = 6, 6 
        has_core = 0
        turns = 0
        
        # randomly place the drop point (D) in an empty cell --uncomment below--
        # empty_spots = [(x, y) for y in range(len(grid)) for x in range(len(grid[0])) if grid[y][x] == 0 and (x,y) != (1,1) and (x,y) != (6,6)]
        # drop_x, drop_y = random.choice(empty_spots)
        # grid[drop_y][drop_x] = 3
        
        while True:
            if SHOW_VISUALS:
                draw_map(grid, A_x, A_y, B_x, B_y, has_core, clear_screen=True, ep=f"Episode {ep+1}")
                time.sleep(0.05)  
                
            turns += 1
            
            # ==========================================
            # AGENT A (THE RUNNER)
            # ==========================================
            state_A = (has_core << 12) | (A_y << 9) | (A_x << 6) | (B_y << 3) | B_x
            action_A = choose_action(state_A, ram_A)
            
            int_Ax, int_Ay = A_x, A_y
            if action_A == 0b00: int_Ay -= 1    
            elif action_A == 0b01: int_Ax += 1  
            elif action_A == 0b10: int_Ay += 1  
            elif action_A == 0b11: int_Ax -= 1  

            addr_A = (state_A << 2) | action_A
            target_tile_A = grid[int_Ay][int_Ax]

            terminal_A = False
            
            if target_tile_A == 1:  
                rew_A = -2
            elif (int_Ax == B_x and int_Ay == B_y): 
                rew_A = -64 # Ran directly into the Hunter
                terminal_A = True
            elif target_tile_A == 2 and has_core == 0:  
                rew_A = 32
                has_core = 1
                grid[int_Ay][int_Ax] = 0 
                A_x, A_y = int_Ax, int_Ay
            elif target_tile_A == 3 and has_core == 1:
                rew_A = 64 # Victory
                A_x, A_y = int_Ax, int_Ay
                terminal_A = True
            else:  
                rew_A = -1
                A_x, A_y = int_Ax, int_Ay
                
            if terminal_A:
                max_next_QA = 0
            else:
                next_state_A = (has_core << 12) | (A_y << 9) | (A_x << 6) | (B_y << 3) | B_x
                max_next_QA = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    sq = read_signed_8bit(ram_A[(next_state_A << 2) | a])
                    if sq > max_next_QA: max_next_QA = sq
            
            # Write to RAM replacing the score (Bellman)
            ram_A[addr_A] = clamp_q(rew_A + max_next_QA, is_wall=(target_tile_A==1))

            if terminal_A:
                if rew_A == 64:
                    if SHOW_VISUALS: draw_map(grid, A_x, A_y, B_x, B_y, has_core, clear_screen=True, ep=f"Episode {ep+1}")
                    print(f"*** Agent [A] Escaped! Runner Wins in {turns} turns! ***\n")
                    escaped_check.append((has_core, ep, turns, "escaped"))
                elif rew_A == -64:
                    if SHOW_VISUALS: draw_map(grid, A_x, A_y, B_x, B_y, has_core, clear_screen=True, ep=f"Episode {ep+1}")
                    print(f"*** Agent [A] ran into the Hunter! Hunter Wins in {turns} turns! ***\n")
                    escaped_check.append((has_core, ep, turns, "caught"))
                break

            # ==========================================
            # AGENT B (THE HUNTER) - DELIBERATION
            # ==========================================
            state_B = (B_y << 9) | (B_x << 6) | (A_y << 3) | A_x
            action_B = choose_action(state_B, ram_B)
            
            int_Bx, int_By = B_x, B_y
            if action_B == 0b00: int_By -= 1    
            elif action_B == 0b01: int_Bx += 1  
            elif action_B == 0b10: int_By += 1  
            elif action_B == 0b11: int_Bx -= 1  

            addr_B = (state_B << 2) | action_B
            target_tile_B = grid[int_By][int_Bx]

            terminal_B = False
            
            if target_tile_B == 1:  
                rew_B = -2
            elif (int_Bx == A_x and int_By == A_y): 
                rew_B = 64 # CAUGHT THE RUNNER
                B_x, B_y = int_Bx, int_By
                terminal_B = True
            else:  
                rew_B = -1
                B_x, B_y = int_Bx, int_By
                
            if terminal_B:
                max_next_QB = 0
            else:
                next_state_B = (B_y << 9) | (B_x << 6) | (A_y << 3) | A_x
                max_next_QB = -128
                for a in [0b00, 0b01, 0b10, 0b11]:
                    sq = read_signed_8bit(ram_B[(next_state_B << 2) | a])
                    if sq > max_next_QB: max_next_QB = sq
            
            ram_B[addr_B] = clamp_q(rew_B + max_next_QB, is_wall=(target_tile_B==1))

            if terminal_B:
                # RETROACTIVE PUNISHMENT
                ram_A[addr_A] = clamp_q(-64)
                
                if SHOW_VISUALS: draw_map(grid, A_x, A_y, B_x, B_y, has_core, clear_screen=True, ep=f"Episode {ep+1}")
                print(f"*** Agent [B] Caught the Runner! Hunter Wins in {turns} turns! ***\n")
                escaped_check.append((has_core, ep, turns, "caught"))
                break

            if turns > 500:
                print(f"*** Timeout! Both Agents survived 500 turns. ***")
                escaped_check.append((has_core, ep, turns, "timeout"))
                break
                
    print("\n=== Summary of Escapes/Catches ===")
    for core_status, episode, turn_count, state in escaped_check:
        status = "\033[94mwith Core\033[0m" if core_status else "\033[31mwithout Core\033[0m"
        x = "\033[92mESC\033[0m" if state == "escaped" else "\033[31mCHT\033[0m" if state == "caught" else "\033[31mTMO\033[0m"
        print(f"Episode {episode+1}: {status}, Turns: {turn_count}, Result: {x}")

if __name__ == "__main__":
    episodes = int(sys.argv[1]) if len(sys.argv) > 1 else TRAINING_EPISODES
    os.system('cls' if os.name == 'nt' else 'clear')
    play_game(episodes)