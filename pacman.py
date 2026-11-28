#!/usr/bin/env python3
"""
Claude-Pacman: A detailed terminal-based Pac-Man clone.
Main character: Claude Code icon (🅒 spiral / C animation).
Dots: Tokens (◆ ◆ ◇). Ghosts with distinct AI behaviors.
Power tokens activate "Power Mode" letting you eat ghosts.
Features: title screen, high score, lives, levels, ghost house, tunnel wrap,
frightened/eyes states, animated Claude mouth, colored walls/ghosts/tokens.
"""

import curses
import random
import time
import os
import sys
import json
from dataclasses import dataclass, field
from typing import List, Tuple, Optional
from enum import Enum, auto


# ---------------------------------------------------------------------------
# Constants / configuration
# ---------------------------------------------------------------------------

GAME_TITLE = "CLAUDE-PACMAN"
VERSION = "1.0.0"

# Target FPS
FPS = 15
FRAME_TIME = 1.0 / FPS

# High score file (next to the script)
HIGHSCORE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "highscore.json")

# Maze tile characters
WALL = "█"
TOKEN = "◆"
POWER_TOKEN = "◇"
EMPTY = " "
GHOST_HOUSE_DOOR = "─"

# Direction vectors: (dy, dx)
UP = (-1, 0)
DOWN = (1, 0)
LEFT = (0, -1)
RIGHT = (0, 1)
NONE = (0, 0)

DIRECTIONS = [UP, DOWN, LEFT, RIGHT]

# Color pair indices
C_WALL = 1
C_TOKEN = 2
C_POWER = 3
C_CLAUDE = 4
C_BLINKY = 5    # red
C_PINKY = 6     # magenta
C_INKY = 7      # cyan
C_CLYDE = 8     # yellow
C_FRIGHTENED = 9  # blue
C_EYES = 10     # white
C_UI = 11       # white bold
C_POWERMSG = 12 # red bold blink


class Direction(Enum):
    UP = UP
    DOWN = DOWN
    LEFT = LEFT
    RIGHT = RIGHT
    NONE = NONE

    @property
    def delta(self) -> Tuple[int, int]:
        return self.value

    def opposite(self) -> 'Direction':
        opposites = {
            Direction.UP: Direction.DOWN,
            Direction.DOWN: Direction.UP,
            Direction.LEFT: Direction.RIGHT,
            Direction.RIGHT: Direction.LEFT,
            Direction.NONE: Direction.NONE,
        }
        return opposites[self]


@dataclass
class Pos:
    y: int
    x: int

    def __add__(self, d: Direction) -> 'Pos':
        dy, dx = d.delta
        return Pos(self.y + dy, self.x + dx)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Pos):
            return NotImplemented
        return self.y == other.y and self.x == other.x

    def __hash__(self) -> int:
        return hash((self.y, self.x))

    def dist(self, other: 'Pos') -> int:
        return abs(self.y - other.y) + abs(self.x - other.x)


# ---------------------------------------------------------------------------
# Maze definition (bigger, more detailed than classic)
# ---------------------------------------------------------------------------
# # = wall, . = token, o = power token, space = empty, G = ghost house start,
# - = ghost house door, T = Claude start
# ---------------------------------------------------------------------------

MAZE_RAW = [
    "################################",
    "#..##......##....##......##..#",
    "#o##.####.##.####.##.####.##o#",
    "#............................#",
    "#.##.########.##.########.##.#",
    "#....##............##....##..#",
    "####.## ## #### ## ## ####.##",
    "    #.##   ####   ##.#     #",
    "    #.##   ##  ##   ##.#     #",
    "#####.##          ##.#####",
    "     #.##   ####   ##.#     ",
    "     #.##   ####   ##.#     ",
    "#####.##   ####   ##.#####",
    "#............................#",
    "#.##.########.##.########.##.#",
    "#....##............##....##..#",
    "#o##.####.##.####.##.####.##o#",
    "#..##......##....##......##..#",
    "################################",
]

# Build mutable grid
MAZE: List[List[str]] = [list(row) for row in MAZE_RAW]
MAZE_H = len(MAZE)
MAZE_W = max(len(row) for row in MAZE)

# Pad rows to same width
for row in MAZE:
    while len(row) < MAZE_W:
        row.append(EMPTY)

# Locate special tiles
GHOST_HOUSE_POS = Pos(9, 17)          # center of ghost house
GHOST_SPAWNS = [
    Pos(8, 16), Pos(8, 17),
    Pos(9, 16), Pos(9, 17),
]
CLAUDE_START = Pos(18, 18)

GHOST_NAMES_COLORS = [
    ("Blinky", C_BLINKY),   # red - chases directly
    ("Pinky", C_PINKY),     # magenta - ambushes ahead
    ("Inky", C_INKY),       # cyan - complex targeting
    ("Clyde", C_CLYDE),     # yellow - chases then retreats
]


# ---------------------------------------------------------------------------
# High score persistence
# ---------------------------------------------------------------------------

def load_highscore() -> int:
    try:
        with open(HIGHSCORE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return int(data.get("highscore", 0))
    except Exception:
        return 0


def save_highscore(score: int) -> None:
    try:
        with open(HIGHSCORE_FILE, "w", encoding="utf-8") as f:
            json.dump({"highscore": score}, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Claude animation frames (spiral/C icon)
# ---------------------------------------------------------------------------

CLAUDE_FRAMES = [
    "🅒",
    "🅒",
    "C",
    "🅒",
]

# Simple ASCII Claude face for title screen
CLAUDE_ASCII = [
    "      🅒      ",
    "     (o o)    ",
    "      | |     ",
    "     /   \\    ",
    "    |     |   ",
]


# ---------------------------------------------------------------------------
# Ghost class
# ---------------------------------------------------------------------------

class Ghost:
    def __init__(self, name: str, color_pair: int, start: Pos):
        self.name = name
        self.color_pair = color_pair
        self.start = start
        self.pos = Pos(start.y, start.x)
        self.dir = Direction.NONE
        self.next_dir = Direction.NONE
        self.frightened = False
        self.frightened_timer = 0
        self.eaten = False  # returning to house as eyes
        self.in_house = True
        self.house_timer = 0  # frames before leaving house
        self.speed = 2        # move every N frames
        self.speed_counter = 0

    def reset(self) -> None:
        self.pos = Pos(self.start.y, self.start.x)
        self.dir = Direction.NONE
        self.next_dir = Direction.NONE
        self.frightened = False
        self.frightened_timer = 0
        self.eaten = False
        self.in_house = True
        self.house_timer = random.randint(40, 120)
        self.speed = 2
        self.speed_counter = 0

    def can_move(self, maze: List[List[str]], p: Pos) -> bool:
        if p.y < 0 or p.y >= len(maze) or p.x < 0 or p.x >= len(maze[0]):
            return False
        tile = maze[p.y][p.x]
        if tile == WALL:
            return False
        return True

    def valid_dirs(self, maze: List[List[str]]) -> List[Direction]:
        out = []
        for d in DIRECTIONS:
            p = self.pos + d
            if self.can_move(maze, p):
                out.append(d)
        return out

    def choose_target(self, claude: Pos, claude_dir: Direction,
                      ghosts: List['Ghost'], mode: str) -> Pos:
        """Return target tile for this ghost based on AI personality."""
        if mode == "scatter":
            # Each ghost has a corner target
            corners = {
                "Blinky": Pos(1, 1),
                "Pinky": Pos(1, MAZE_W - 2),
                "Inky": Pos(MAZE_H - 2, 1),
                "Clyde": Pos(MAZE_H - 2, MAZE_W - 2),
            }
            return corners.get(self.name, Pos(1, 1))

        if mode == "chase":
            if self.name == "Blinky":
                return Pos(claude.y, claude.x)
            if self.name == "Pinky":
                # 4 tiles ahead of Claude
                d = claude_dir if claude_dir != Direction.NONE else Direction.UP
                p = Pos(claude.y, claude.x)
                for _ in range(4):
                    p = p + d
                return p
            if self.name == "Inky":
                # Vector: 2 tiles ahead of Claude, doubled from Blinky
                d = claude_dir if claude_dir != Direction.NONE else Direction.UP
                ahead = Pos(claude.y, claude.x)
                for _ in range(2):
                    ahead = ahead + d
                blinky = ghosts[0] if ghosts else None
                if blinky:
                    vec = Pos(ahead.y - blinky.pos.y, ahead.x - blinky.pos.x)
                    return Pos(ahead.y + vec.y, ahead.x + vec.x)
                return ahead
            if self.name == "Clyde":
                if claude.dist(self.pos) > 8:
                    return Pos(claude.y, claude.x)
                else:
                    return Pos(MAZE_H - 2, MAZE_W - 2)

        # frightened: random valid
        return self.pos

    def pick_move(self, maze: List[List[str]], target: Pos,
                  forbidden: Direction) -> Direction:
        valids = self.valid_dirs(maze)
        if not valids:
            return Direction.NONE
        # Never reverse unless only option
        if len(valids) > 1 and forbidden != Direction.NONE:
            valids = [d for d in valids if d != forbidden]
            if not valids:
                valids = self.valid_dirs(maze)
        # Choose direction minimizing distance to target
        best = valids[0]
        best_dist = (self.pos + best).dist(target)
        for d in valids[1:]:
            d2 = (self.pos + d).dist(target)
            if d2 < best_dist:
                best = d
                best_dist = d2
        return best

    def update(self, maze: List[List[str]], claude: Pos, claude_dir: Direction,
               ghosts: List['Ghost'], mode: str) -> None:
        self.speed_counter += 1
        if self.speed_counter < self.speed:
            return
        self.speed_counter = 0

        # Frightened timer
        if self.frightened:
            self.frightened_timer -= 1
            if self.frightened_timer <= 0:
                self.frightened = False
                self.speed = 2

        # Ghost house logic
        if self.in_house:
            self.house_timer -= 1
            if self.house_timer <= 0:
                self.in_house = False
                # exit house upward
                self.dir = Direction.UP
            else:
                # wander inside house
                self.dir = Direction(random.choice([Direction.UP, Direction.DOWN,
                                                    Direction.LEFT, Direction.RIGHT]))
            self._step(maze)
            return

        if self.eaten:
            # Return to ghost house
            target = GHOST_HOUSE_POS
            new_dir = self.pick_move(maze, target, self.dir.opposite())
            if new_dir != Direction.NONE:
                self.dir = new_dir
            self._step(maze)
            if self.pos == GHOST_HOUSE_POS:
                self.eaten = False
                self.in_house = True
                self.house_timer = 60
                self.frightened = False
                self.speed = 2
            return

        # Normal mode
        target = self.choose_target(claude, claude_dir, ghosts, mode)
        new_dir = self.pick_move(maze, target, self.dir.opposite())
        if new_dir != Direction.NONE:
            self.dir = new_dir
        self._step(maze)

    def _step(self, maze: List[List[str]]) -> None:
        nxt = self.pos + self.dir
        # Tunnel wrap
        if nxt.x < 0:
            nxt.x = MAZE_W - 1
        elif nxt.x >= MAZE_W:
            nxt.x = 0
        if self.can_move(maze, nxt):
            self.pos = nxt
        else:
            # Try any valid dir
            for d in DIRECTIONS:
                p2 = self.pos + d
                if self.can_move(maze, p2):
                    self.dir = d
                    self.pos = p2
                    break

    def frighten(self, duration: int = 80) -> None:
        if not self.eaten and not self.in_house:
            self.frightened = True
            self.frightened_timer = duration
            self.speed = 3

    def eat_ghost(self) -> None:
        self.eaten = True
        self.frightened = False
        self.speed = 4


# ---------------------------------------------------------------------------
# Main Game
# ---------------------------------------------------------------------------

class Game:
    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.height, self.width = stdscr.getmaxyx()
        self.maze = [row[:] for row in MAZE]
        self.score = 0
        self.highscore = load_highscore()
        self.lives = 3
        self.level = 1
        self.tokens_total = self.count_tokens()
        self.tokens_eaten = 0
        self.fruit_score = 100

        self.claude_pos = Pos(CLAUDE_START.y, CLAUDE_START.x)
        self.claude_dir = Direction.NONE
        self.claude_next = Direction.NONE
        self.claude_anim_frame = 0

        self.ghosts: List[Ghost] = []
        for i, (name, c) in enumerate(GHOST_NAMES_COLORS):
            self.ghosts.append(Ghost(name, c, GHOST_SPAWNS[i % len(GHOST_SPAWNS)]))

        self.mode = "chase"  # chase / scatter
        self.mode_timer = 0
        self.scatter_interval = 400
        self.chase_interval = 600

        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0

        self.game_state = "TITLE"  # TITLE, PLAYING, PAUSED, GAMEOVER, WIN, LEVELUP
        self.message = ""
        self.message_timer = 0

        self.init_curses()
        self.draw_title()

    # -- curses setup -------------------------------------------------------

    def init_curses(self) -> None:
        curses.start_color()
        curses.use_default_colors()
        curses.curs_set(0)
        self.stdscr.nodelay(True)
        self.stdscr.keypad(True)

        curses.init_pair(C_WALL, curses.COLOR_BLUE, -1)
        curses.init_pair(C_TOKEN, curses.COLOR_YELLOW, -1)
        curses.init_pair(C_POWER, curses.COLOR_CYAN, -1)
        curses.init_pair(C_CLAUDE, curses.COLOR_GREEN, -1)
        curses.init_pair(C_BLINKY, curses.COLOR_RED, -1)
        curses.init_pair(C_PINKY, curses.COLOR_MAGENTA, -1)
        curses.init_pair(C_INKY, curses.COLOR_CYAN, -1)
        curses.init_pair(C_CLYDE, curses.COLOR_YELLOW, -1)
        curses.init_pair(C_FRIGHTENED, curses.COLOR_BLUE, -1)
        curses.init_pair(C_EYES, curses.COLOR_WHITE, -1)
        curses.init_pair(C_UI, curses.COLOR_WHITE, -1)
        curses.init_pair(C_POWERMSG, curses.COLOR_RED, -1)

    # -- helpers ------------------------------------------------------------

    def count_tokens(self) -> int:
        return sum(
            row.count(TOKEN) + row.count(POWER_TOKEN)
            for row in self.maze
        )

    def can_move(self, p: Pos) -> bool:
        if p.y < 0 or p.y >= MAZE_H or p.x < 0 or p.x >= MAZE_W:
            return False
        return self.maze[p.y][p.x] != WALL

    def tile_at(self, p: Pos) -> str:
        if 0 <= p.y < MAZE_H and 0 <= p.x < MAZE_W:
            return self.maze[p.y][p.x]
        return WALL

    def eat_token(self, p: Pos) -> None:
        tile = self.maze[p.y][p.x]
        if tile == TOKEN:
            self.maze[p.y][p.x] = EMPTY
            self.score += 10
            self.tokens_eaten += 1
        elif tile == POWER_TOKEN:
            self.maze[p.y][p.x] = EMPTY
            self.score += 50
            self.tokens_eaten += 1
            self.activate_power()

    def activate_power(self) -> None:
        self.power_mode = True
        self.power_timer = 100
        self.ghosts_eaten_streak = 0
        for g in self.ghosts:
            if not g.in_house and not g.eaten:
                g.frighten(100)

    def toggle_pause(self) -> None:
        if self.game_state == "PLAYING":
            self.game_state = "PAUSED"
        elif self.game_state == "PAUSED":
            self.game_state = "PLAYING"

    # -- input --------------------------------------------------------------

    def handle_input(self, key: int) -> bool:
        """Return False if should quit."""
        if key == -1:
            return True

        if self.game_state == "TITLE":
            if key in (ord(" "), ord("\n"), ord("\r"), ord("p"), ord("P")):
                self.start_game()
            elif key in (ord("q"), ord("Q"), 27):
                return False
            return True

        if self.game_state == "GAMEOVER":
            if key in (ord(" "), ord("\n"), ord("\r")):
                self.draw_title()
                self.game_state = "TITLE"
            elif key in (ord("q"), ord("Q"), 27):
                return False
            return True

        if self.game_state == "WIN":
            if key in (ord(" "), ord("\n"), ord("\r")):
                self.next_level()
            elif key in (ord("q"), ord("Q"), 27):
                return False
            return True

        if self.game_state == "LEVELUP":
            if key in (ord(" "), ord("\n"), ord("\r")):
                self.start_level()
            return True

        if self.game_state == "PAUSED":
            if key in (ord("p"), ord("P")):
                self.toggle_pause()
            elif key in (ord("q"), ord("Q"), 27):
                return False
            return True

        # PLAYING
        if key in (curses.KEY_UP, ord("w"), ord("W")):
            self.claude_next = Direction.UP
        elif key in (curses.KEY_DOWN, ord("s"), ord("S")):
            self.claude_next = Direction.DOWN
        elif key in (curses.KEY_LEFT, ord("a"), ord("A")):
            self.claude_next = Direction.LEFT
        elif key in (curses.KEY_RIGHT, ord("d"), ord("D")):
            self.claude_next = Direction.RIGHT
        elif key in (ord("p"), ord("P")):
            self.toggle_pause()
        elif key in (ord("q"), ord("Q"), 27):
            return False
        return True

    # -- game flow ----------------------------------------------------------

    def start_game(self) -> None:
        self.score = 0
        self.lives = 3
        self.level = 1
        self.tokens_total = self.count_tokens()
        self.tokens_eaten = 0
        self.maze = [row[:] for row in MAZE]
        self.start_level()
        self.game_state = "PLAYING"

    def start_level(self) -> None:
        self.claude_pos = Pos(CLAUDE_START.y, CLAUDE_START.x)
        self.claude_dir = Direction.NONE
        self.claude_next = Direction.NONE
        self.mode = "chase"
        self.mode_timer = 0
        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0
        for g in self.ghosts:
            g.reset()
        self.game_state = "PLAYING"

    def next_level(self) -> None:
        self.level += 1
        self.tokens_total = self.count_tokens()
        self.tokens_eaten = 0
        self.maze = [row[:] for row in MAZE]
        self.start_level()
        self.game_state = "PLAYING"

    def lose_life(self) -> None:
        self.lives -= 1
        if self.lives <= 0:
            if self.score > self.highscore:
                self.highscore = self.score
                save_highscore(self.highscore)
            self.game_state = "GAMEOVER"
        else:
            self.claude_pos = Pos(CLAUDE_START.y, CLAUDE_START.x)
            self.claude_dir = Direction.NONE
            self.claude_next = Direction.NONE
            self.power_mode = False
            self.power_timer = 0
            for g in self.ghosts:
                g.reset()
            # small pause handled by message
            self.message = "LIFE LOST"
            self.message_timer = 30

    def check_win(self) -> None:
        if self.tokens_eaten >= self.tokens_total:
            if self.score > self.highscore:
                self.highscore = self.score
                save_highscore(self.highscore)
            self.game_state = "WIN"

    # -- updates ------------------------------------------------------------

    def update_claude(self) -> None:
        # Try to change direction (buffered turn)
        if self.claude_next != Direction.NONE:
            p = self.claude_pos + self.claude_next
            if self.can_move(p):
                self.claude_dir = self.claude_next
                self.claude_next = Direction.NONE
            elif self.claude_dir != Direction.NONE:
                # try to keep current if blocked? no, just wait
                pass

        # Move
        if self.claude_dir != Direction.NONE:
            nxt = self.claude_pos + self.claude_dir
            # Tunnel wrap
            if nxt.x < 0:
                nxt.x = MAZE_W - 1
            elif nxt.x >= MAZE_W:
                nxt.x = 0
            if self.can_move(nxt):
                self.claude_pos = nxt
                self.eat_token(self.claude_pos)
            else:
                self.claude_dir = Direction.NONE

        self.claude_anim_frame = (self.claude_anim_frame + 1) % len(CLAUDE_FRAMES)

    def update_ghosts(self) -> None:
        # Mode switching chase/scatter
        self.mode_timer += 1
        if self.mode == "chase" and self.mode_timer >= self.chase_interval:
            self.mode = "scatter"
            self.mode_timer = 0
        elif self.mode == "scatter" and self.mode_timer >= self.scatter_interval:
            self.mode = "chase"
            self.mode_timer = 0

        for g in self.ghosts:
            g.update(self.maze, self.claude_pos, self.claude_dir,
                     self.ghosts, self.mode)

            # Collision
            if g.pos == self.claude_pos:
                if g.eaten:
                    continue
                if self.power_mode and g.frightened:
                    g.eat_ghost()
                    self.score += 200 * (2 ** self.ghosts_eaten_streak)
                    self.ghosts_eaten_streak += 1
                    self.message = f"+{200 * (2 ** (self.ghosts_eaten_streak - 1))} GHOST!"
                    self.message_timer = 40
                else:
                    self.lose_life()
                    return

        if self.power_mode:
            self.power_timer -= 1
            if self.power_timer <= 0:
                self.power_mode = False
                for g in self.ghosts:
                    if not g.eaten and not g.in_house:
                        g.frightened = False
                        g.speed = 2

    # -- drawing ------------------------------------------------------------

    def center_x(self, text: str) -> int:
        return max(0, (self.width - len(text)) // 2)

    def center_y(self, h: int) -> int:
        return max(0, (self.height - h) // 2)

    def draw_border_box(self) -> None:
        # Draw a nice border around play area
        top = self.center_y(MAZE_H + 4) - 1
        left = self.center_x(MAZE_W) - 1
        # Just use the maze offset directly
        pass

    def maze_offset(self) -> Tuple[int, int]:
        oy = self.center_y(MAZE_H + 4)
        ox = self.center_x(MAZE_W)
        return oy, ox

    def draw(self) -> None:
        self.stdscr.erase()
        oy, ox = self.maze_offset()

        if self.game_state == "TITLE":
            self.draw_title_screen()
        elif self.game_state == "GAMEOVER":
            self.draw_game_over()
            return
        elif self.game_state == "WIN":
            self.draw_win_screen()
            return
        elif self.game_state == "LEVELUP":
            self.draw_level_up()
            return

        # UI header
        self.draw_ui(oy, ox)

        # Maze
        for y in range(MAZE_H):
            dy = oy + y
            if dy >= self.height:
                break
            for x in range(MAZE_W):
                dx = ox + x
                if dx >= self.width:
                    break
                tile = self.maze[y][x]
                if tile == WALL:
                    self.stdscr.addstr(dy, dx, tile, curses.color_pair(C_WALL) | curses.A_BOLD)
                elif tile == TOKEN:
                    self.stdscr.addstr(dy, dx, tile, curses.color_pair(C_TOKEN))
                elif tile == POWER_TOKEN:
                    attr = curses.color_pair(C_POWER)
                    if int(time.time() * 4) % 2 == 0:
                        attr |= curses.A_BOLD
                    self.stdscr.addstr(dy, dx, tile, attr)

        # Ghosts
        for g in self.ghosts:
            dy = oy + g.pos.y
            dx = ox + g.pos.x
            if 0 <= dy < self.height and 0 <= dx < self.width:
                if g.eaten:
                    ch = "👁"
                    attr = curses.color_pair(C_EYES)
                elif self.power_mode and g.frightened:
                    ch = "😱"
                    attr = curses.color_pair(C_FRIGHTENED) | curses.A_BOLD
                    if int(time.time() * 5) % 2 == 0:
                        ch = "💀"
                else:
                    ch = "👻"
                    attr = curses.color_pair(g.color_pair)
                self.stdscr.addstr(dy, dx, ch, attr)

        # Claude
        dy = oy + self.claude_pos.y
        dx = ox + self.claude_pos.x
        if 0 <= dy < self.height and 0 <= dx < self.width:
            ch = CLAUDE_FRAMES[self.claude_anim_frame]
            attr = curses.color_pair(C_CLAUDE) | curses.A_BOLD
            self.stdscr.addstr(dy, dx, ch, attr)

        # Messages
        if self.message and self.message_timer > 0:
            my = oy + MAZE_H + 2
            mx = ox + max(0, (MAZE_W - len(self.message)) // 2)
            attr = curses.color_pair(C_UI) | curses.A_BOLD
            if self.power_mode:
                attr = curses.color_pair(C_POWERMSG) | curses.A_BOLD | curses.A_BLINK
            self.stdscr.addstr(my, mx, self.message, attr)
            self.message_timer -= 1
            if self.message_timer <= 0:
                self.message = ""

        # Power mode hint
        if self.power_mode and self.game_state == "PLAYING":
            my = oy + MAZE_H + 3
            mx = ox + max(0, (MAZE_W - 26) // 2)
            self.stdscr.addstr(my, mx, "POWER MODE - EAT GHOSTS!",
                               curses.color_pair(C_POWERMSG) | curses.A_BOLD | curses.A_BLINK)

        # Controls hint
        cy = oy + MAZE_H + 5
        if cy < self.height:
            self.stdscr.addstr(cy, ox, "WASD/Arrows move  |  P pause  |  Q quit",
                               curses.color_pair(C_UI))

        self.stdscr.refresh()

    def draw_ui(self, oy: int, ox: int) -> None:
        uy = oy - 2
        if uy < 0:
            uy = 0
        # Score line
        line1 = f"  SCORE: {self.score:06d}    HIGH: {self.highscore:06d}    LEVEL: {self.level}"
        line2 = f"  LIVES: {'♥' * self.lives}    TOKENS: {self.tokens_eaten}/{self.tokens_total}"
        try:
            self.stdscr.addstr(uy, ox, line1, curses.color_pair(C_UI) | curses.A_BOLD)
            self.stdscr.addstr(uy + 1, ox, line2, curses.color_pair(C_UI))
        except curses.error:
            pass

    # -- screens ------------------------------------------------------------

    def draw_title_screen(self) -> None:
        self.stdscr.erase()
        # ASCII art title
        title_lines = [
            "███████╗██╗   ██╗███╗   ██╗████████╗███████╗██████╗  ",
            "██╔════╝██║   ██║████╗  ██║╚══██╔══╝██╔════╝██╔══██╗ ",
            "███████╗██║   ██║██╔██╗ ██║   ██║   █████╗  ██████╔╝ ",
            "╚════██║██║   ██║██║╚██╗██║   ██║   ██╔══╝  ██╔══██╗ ",
            "███████║╚██████╔╝██║ ╚████║   ██║   ███████╗██║  ╚██╗",
            "╚══════╝ ╚═════╝ ╚═╝  ╚═══╝   ╚═╝   ╚══════╝╚═╝   ╚═╝",
        ]
        ty = self.center_y(len(title_lines) + 10)
        tx = max(0, (self.width - 55) // 2)
        for i, line in enumerate(title_lines):
            try:
                self.stdscr.addstr(ty + i, tx, line, curses.color_pair(C_CLAUDE) | curses.A_BOLD)
            except curses.error:
                pass

        # Claude icon
        for i, line in enumerate(CLAUDE_ASCII):
            try:
                self.stdscr.addstr(ty + len(title_lines) + 2, tx + 8, line,
                                   curses.color_pair(C_CLAUDE) | curses.A_BOLD)
            except curses.error:
                pass

        # Menu
        menu = [
            "  SPACE / ENTER  - START GAME",
            "  P              - PAUSE (in-game)",
            "  Q              - QUIT",
            "",
            f"  HIGH SCORE: {self.highscore:06d}",
        ]
        my = ty + len(title_lines) + 8
        for i, m in enumerate(menu):
            try:
                self.stdscr.addstr(my + i, tx + 2, m, curses.color_pair(C_UI))
            except curses.error:
                pass

        # Footer
        try:
            self.stdscr.addstr(self.height - 2, 2,
                               "Claude-Pacman v1.0  |  Terminal Pac-Man with Claude Code icon & tokens",
                               curses.color_pair(C_UI))
        except curses.error:
            pass
        self.stdscr.refresh()

    def draw_game_over(self) -> None:
        self.stdscr.erase()
        oy, ox = self.maze_offset()
        lines = [
            "  G A M E   O V E R",
            "",
            f"  Final Score: {self.score:06d}",
            f"  High Score : {self.highscore:06d}",
            "",
            "  SPACE / ENTER  - MAIN MENU",
            "  Q              - QUIT",
        ]
        ty = oy + max(0, (MAZE_H - len(lines)) // 2)
        tx = ox + max(0, (MAZE_W - 26) // 2)
        for i, line in enumerate(lines):
            try:
                attr = curses.color_pair(C_POWERMSG) | curses.A_BOLD if i == 0 else curses.color_pair(C_UI)
                self.stdscr.addstr(ty + i, tx, line, attr)
            except curses.error:
                pass
        self.stdscr.refresh()

    def draw_win_screen(self) -> None:
        self.stdscr.erase()
        oy, ox = self.maze_offset()
        lines = [
            "  Y O U   W I N !",
            "",
            f"  Score: {self.score:06d}",
            f"  High Score: {self.highscore:06d}",
            "",
            "  SPACE / ENTER  - NEXT LEVEL",
            "  Q              - QUIT",
        ]
        ty = oy + max(0, (MAZE_H - len(lines)) // 2)
        tx = ox + max(0, (MAZE_W - 26) // 2)
        for i, line in enumerate(lines):
            try:
                attr = curses.color_pair(C_CLAUDE) | curses.A_BOLD if i == 0 else curses.color_pair(C_UI)
                self.stdscr.addstr(ty + i, tx, line, attr)
            except curses.error:
                pass
        self.stdscr.refresh()

    def draw_level_up(self) -> None:
        self.stdscr.erase()
        oy, ox = self.maze_offset()
        lines = [
            f"  L E V E L   {self.level}",
            "",
            "  GET READY...",
            "",
            "  SPACE / ENTER  - CONTINUE",
        ]
        ty = oy + max(0, (MAZE_H - len(lines)) // 2)
        tx = ox + max(0, (MAZE_W - 22) // 2)
        for i, line in enumerate(lines):
            try:
                attr = curses.color_pair(C_CLAUDE) | curses.A_BOLD if i == 0 else curses.color_pair(C_UI)
                self.stdscr.addstr(ty + i, tx, line, attr)
            except curses.error:
                pass
        self.stdscr.refresh()

    # -- main loop ----------------------------------------------------------

    def run(self) -> None:
        last = time.time()
        while True:
            now = time.time()
            dt = now - last
            if dt >= FRAME_TIME:
                last = now
                try:
                    key = self.stdscr.getch()
                except curses.error:
                    key = -1
                if not self.handle_input(key):
                    break
                if self.game_state == "PLAYING":
                    self.update_claude()
                    self.update_ghosts()
                    self.check_win()
                self.draw()
            else:
                time.sleep(0.001)


def main(stdscr):
    game = Game(stdscr)
    game.run()


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"Error: {exc}")
        sys.exit(1)