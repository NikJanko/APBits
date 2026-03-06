import time
import random
import sys

# ENVIRONMENT
grid = [
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 0, 1, 0, 0, 1, 0, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1, 1, 0, 1, 1, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1],
    [1, 0, 1, 0, 1, 1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 0, 0, 0, 1, 1, 0, 0, 1, 1, 0, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 0, 0, 1, 1, 1, 0, 0, 0, 0, 1],
    [1, 0, 1, 0, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 0, 1],
    [1, 0, 0, 0, 0, 1, 1, 0, 0, 0, 1, 0, 0, 1, 0, 1],
    [1, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0, 1],
    [1, 1, 1, 1, 1, 0, 1, 0, 1, 1, 1, 0, 1, 1, 0, 1],
    [1, 2, 0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 1],
    [1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1]
]

# HARDWARE
ram = [0x00] * 2048  # Expanded to 2048 bytes to store unique coordinate states
actions = {0b00: "North", 0b01: "East", 0b10: "South", 0b11: "West"}
lfsr_register = 0xAB

def tick_lfsr():
    global lfsr_register
    # Isolate lowest bit
    lsb = lfsr_register & 0b00000001
    # Shift right
    lfsr_register = lfsr_register >> 1
    # Multiply by 0xFF makes a bitmask of all 1s or all 0s.
    xor_mask = (lsb * 0xFF) & 0xB4
    # Apply mask
    lfsr_register = lfsr_register ^ xor_mask
    return lfsr_register

def read_signed_8bit(hex_val):
    # Hardware reads 0xFF as -1. Python reads it as 255
    return hex_val - 256 if hex_val & 0b10000000 else hex_val

# DECISION LOGIC
def choose_action(state):
    current_random_byte = tick_lfsr()

    # EXPLORE (25% chance when last 2 bits are 00)
    if (current_random_byte & 0b00000011) == 0:
        action_bits = tick_lfsr() & 0b00000011
        print(f"-> Exploring: LFSR chose {actions[action_bits]}")
        return action_bits
    
    # EXPLOIT (Hardware Comparator Loop)
    print("-> Exploiting: Agent consults Q-table memory...")
    
    # Initialize our "tracking" registers
    # -128 is the lowest possible 8-bit signed number (0b10000000)
    best_score = -128 
    best_action = 0b00
    
    # loop through all 4 possible actions using bitwise math
    for a in [0b00, 0b01, 0b10, 0b11]:
        # Calculate exact memory address for this State + Action combo
        addr = (state << 2) | a
        
        # Read memory and translate to signed integer
        raw_score = ram[addr]
        signed_score = read_signed_8bit(raw_score)
        
        # Hardware Comparator logic:
        # If the score we just read is better than our running best. update
        if signed_score > best_score:
            best_score = signed_score
            best_action = a
            
    print(f"   Best action found: {actions[best_action]} (Q-value {best_score})")
    return best_action


def get_sensor_byte(x, y):
    # Build 8-bit perception byte based on the agent surroundings.
    byte = 0x00
    if grid[y-1][x] == 1: byte |= 0b00010000  # Wall North
    if grid[y+1][x] == 1: byte |= 0b00001000  # Wall South
    if grid[y][x+1] == 1: byte |= 0b00000100  # Wall East
    if grid[y][x-1] == 1: byte |= 0b00000010  # Wall West
    return byte

def draw_map(agent_x, agent_y):
    print("\n" + "="*20)
    for y, row in enumerate(grid):
        line = ""
        for x, tile in enumerate(row):
            if x == agent_x and y == agent_y: line += "[A]"
            elif tile == 1: line += "###"
            elif tile == 2: line += " * "
            else: line += " . "
        print(line)
    print("="*20)

# Game loop
def play_game(episodes=5):
    for ep in range(episodes):
        print(f"\n====================\nEpisode {ep+1} START\n====================")
        agent_x, agent_y = 1, 1  # Starting position
        turns = 0
        
        while True:
            draw_map(agent_x, agent_y)
            # time.sleep(0.2)  # Uncomment this to slow down the visuals
            turns += 1

            # PERCEPTION
            sensor = get_sensor_byte(agent_x, agent_y)
            state = (agent_y << 3) | agent_x  
            print(f"Turn {turns} | Sensor={bin(sensor)} | State={bin(state)}")

            chosen_action = choose_action(state)
            
            # INTENTION (Vector Math)
            intended_x, intended_y = agent_x, agent_y
            if chosen_action == 0b00: intended_y -= 1    # North
            elif chosen_action == 0b01: intended_x += 1  # East
            elif chosen_action == 0b10: intended_y += 1  # South
            elif chosen_action == 0b11: intended_x -= 1  # West

            # MEMORY & REWARD
            ram_addr = (state << 2) | chosen_action
            current_score = ram[ram_addr]
            target_tile = grid[intended_y][intended_x]

            if target_tile == 1:  # Hit wall
                print("   [!] Hit a wall! -2 points (0xFE)")
                reward = 0xFE
                # Note: agent_x and agent_y are NOT updated. The agent doesn't move.
            elif target_tile == 2:  # Found goal
                print("   [+] Yippee! Found energy core. Reward +1 (0x01)")
                reward = 0x01
                agent_x, agent_y = intended_x, intended_y
            else:  # Empty space
                print("   [ ] Moved to empty space. Reward -1 (0xFF) to prevent looping")
                reward = 0xFF
                agent_x, agent_y = intended_x, intended_y

            # Perform 8-bit hardware Two's Complement addition
            ram[ram_addr] = (current_score + reward) & 0xFF

            if target_tile == 2:
                draw_map(agent_x, agent_y)
                print(f"*** Episode {ep+1} completed in {turns} turns! ***\n")
                break

            if turns >= 10000:
                print(f"*** Episode {ep+1} timed out after 10000 turns. The agent is still learning... ***"*29)
                break

if __name__ == "__main__":
    print(f"running with {sys.argv[1]} episodes")
    time.sleep(1)
    play_game(int(sys.argv[1]))