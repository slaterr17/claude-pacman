#!/usr/bin/env python3
"""
Claude-Pacman — faithful Pac-Man clone with Claude Code icon.
Tile-based movement, proper ghost AI, tunnel wrap, correct maze.
"""

import json
import math
import os
import random
import sys
from dataclasses import dataclass
from typing import List, Tuple

import pygame
import numpy as np

# ---------------------------------------------------------------------------
# Constants - Match original Pac-Man specs
# ---------------------------------------------------------------------------

TITLE = "CLAUDE-PACMAN"
VERSION = "2.0.0"

TILE = 24
MAZE_W = 28
MAZE_H = 36  # Original Pac-Man is 36 rows including UI
WIDTH = MAZE_W * TILE
HEIGHT = MAZE_H * TILE
FPS = 60

# Speeds (tiles per frame at 60fps)
CLAUDE_SPEED = 2.0 / 60 * TILE  # ~80px/sec = 3.33 tiles/sec
GHOST_SPEED = 1.875 / 60 * TILE  # 75px/sec normal
GHOST_FRIGHT_SPEED = 1.25 / 60 * TILE  # 50px/sec frightened
GHOST_EATEN_SPEED = 3.0 / 60 * TILE  # 120px/sec returning

# Colors
C_BLACK = (0, 0, 0)
C_BLUE = (0, 0, 255)          # Maze walls - classic blue
C_DARK_BLUE = (0, 0, 180)
C_WHITE = (255, 255, 255)
C_YELLOW = (255, 255, 0)
C_RED = (255, 0, 0)
C_PINK = (255, 184, 255)
C_CYAN = (0, 255, 255)
C_ORANGE = (255, 184, 82)
C_CLAUDE_TEAL = (0, 188, 212)
C_CLAUDE_BODY = (255, 255, 255)

# Maze tiles
WALL = "#"
DOT = "."
POWER = "o"
EMPTY = " "
NONE = " "

# Original Pac-Man maze (28x31 playfield) - all rows exactly 28 chars
# Based on authentic arcade layout
MAZE_RAW = [
    "############################",  # 0
    "#............##............#",  # 1
    "#.####.#####.##.#####.####.#",  # 2
    "#o####.#####.##.#####.####o#",  # 3
    "#.####.#####.##.#####.####.#",  # 4
    "#..........................#",  # 5
    "#.####.##.########.##.####.#",  # 6
    "#.####.##.########.##.####.#",  # 7
    "#......##....##....##......#",  # 8
    "######.##.##### ## #####.##.",  # 9  (GHOST HOUSE TOP)
    "     .##.#           #.##   ",  # 10
    "     .##.#  ######  #.##    ",  # 11
    "######.##.#  ####  #.##.####",  # 12 GHOST HOUSE DOOR
    "      .   #  ####  #   .    ",  # 13
    "######.##.#  ####  #.##.####",  # 14
    "     .##.#        #.##      ",  # 15
    "     .##.#  ######  #.##    ",  # 16
    "######.##.########.##.######",  # 17 GHOST HOUSE BOTTOM
    "#............##............#",  # 18
    "#.####.#####.##.#####.####.#",  # 19
    "#.####.#####.##.#####.####.#",  # 20
    "#o..##..............##..o###",  # 21
    "###.##.##.########.##.##.###",  # 22
    "###.##.##.########.##.##.###",  # 23
    "#......##....##....##......#",  # 24
    "#.##########.##.##########.#",  # 25
    "#.##########.##.##########.#",  # 26
    "#..........................#",  # 27
    "############################",  # 28
]

# Pad to MAZE_H rows
while len(MAZE_RAW) < MAZE_H:
    MAZE_RAW.append(EMPTY * MAZE_W)

# Verify
assert len(MAZE_RAW) == MAZE_H
for i, row in enumerate(MAZE_RAW):
    assert len(row) == MAZE_W, f"Row {i}: {len(row)} != {MAZE_W}"

MAZE: List[List[str]] = [list(row) for row in MAZE_RAW]

# Key positions (row, col)
GHOST_HOME = (13, 13)  # Center of ghost house
GHOST_SPAWNS = [
    (13, 12), (13, 13),  # Inside house
    (13, 14), (13, 15),  # Inside house
]
CLAUDE_START = (23, 13)  # Start position (row 23, col 13)

# Ghost scatter targets (corners)
SCATTER_TARGETS = {
    "Blinky": (0, 0),
    "Pinky": (0, MAZE_W - 1),
    "Inky": (MAZE_H - 1, 0),
    "Clyde": (MAZE_H - 1, MAZE_W - 1),
}

GHOSTS_DATA = [
    {"name": "Blinky", "color": C_RED, "ai": "chase", "start": GHOST_SPAWNS[0]},
    {"name": "Pinky", "color": C_PINK, "ai": "ambush", "start": GHOST_SPAWNS[1]},
    {"name": "Inky", "color": C_CYAN, "ai": "complex", "start": GHOST_SPAWNS[2]},
    {"name": "Clyde", "color": C_ORANGE, "ai": "shy", "start": GHOST_SPAWNS[3]},
]

HIGHSCORE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "highscore.json")
STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json")


# ---------------------------------------------------------------------------
# Audio (procedural)
# ---------------------------------------------------------------------------

class Audio:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self.sample_rate = 44100
        if self.enabled and pygame.mixer.get_init():
            self._build_sounds()

    def _tone(self, freq: float, duration: float, volume: float = 0.5,
              wave: str = "square") -> np.ndarray:
        n = int(self.sample_rate * duration)
        t = np.linspace(0, duration, n, False)
        if wave == "square":
            sig = np.sign(np.sin(2 * np.pi * freq * t))
        elif wave == "saw":
            sig = 2 * (t * freq - np.floor(t * freq + 0.5))
        elif wave == "sine":
            sig = np.sin(2 * np.pi * freq * t)
        else:
            sig = np.sin(2 * np.pi * freq * t)
        sig = (sig * volume * 32767).astype(np.int16)
        return np.column_stack([sig, sig])

    def _build_sounds(self):
        def make(freq, dur, vol=0.4, wave="square"):
            return pygame.sndarray.make_sound(self._tone(freq, dur, vol, wave))

        self.snd_eat = make(660, 0.05, 0.3, "square")
        self.snd_power = make(440, 0.3, 0.5, "sine")
        self.snd_eat_ghost = make(880, 0.15, 0.5, "square")
        self.snd_death = make(150, 0.8, 0.7, "saw")
        self.snd_level = [make(660, 0.12, 0.4), make(880, 0.12, 0.4), make(1100, 0.3, 0.5)]

    def play(self, name: str):
        if not self.enabled:
            return
        try:
            snd = getattr(self, f"snd_{name}", None)
            if snd:
                snd.play()
        except Exception:
            pass

    def play_level_up(self):
        if not self.enabled:
            return
        for snd in self.snd_level:
            snd.play()
            pygame.time.wait(120)


# ---------------------------------------------------------------------------
# Data structures
# ---------------------------------------------------------------------------

@dataclass
class Vec:
    x: float
    y: float

    def __add__(self, o: "Vec") -> "Vec":
        return Vec(self.x + o.x, self.y + o.y)

    def __sub__(self, o: "Vec") -> "Vec":
        return Vec(self.x - o.x, self.y - o.y)

    def __mul__(self, f: float) -> "Vec":
        return Vec(self.x * f, self.y * f)

    def __eq__(self, o) -> bool:
        if not isinstance(o, Vec):
            return False
        return abs(self.x - o.x) < 0.001 and abs(self.y - o.y) < 0.001

    def length_sq(self) -> float:
        return self.x * self.x + self.y * self.y

    def tile(self) -> Tuple[int, int]:
        return (int(self.y // TILE), int(self.x // TILE))

    def center_of_tile(self, tile: Tuple[int, int]) -> "Vec":
        return Vec(tile[1] * TILE + TILE // 2, tile[0] * TILE + TILE // 2)


DIRECTIONS = {
    "UP": Vec(0, -1),
    "DOWN": Vec(0, 1),
    "LEFT": Vec(-1, 0),
    "RIGHT": Vec(1, 0),
    "NONE": Vec(0, 0),
}

DIR_LIST = [DIRECTIONS["UP"], DIRECTIONS["DOWN"], DIRECTIONS["LEFT"], DIRECTIONS["RIGHT"]]


# ---------------------------------------------------------------------------
# Stats & persistence
# ---------------------------------------------------------------------------

@dataclass
class Stats:
    games_played: int = 0
    total_score: int = 0
    best_score: int = 0
    dots_eaten: int = 0
    ghosts_eaten: int = 0
    power_pellets: int = 0
    levels_reached: int = 1

    def to_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d.get(k, v) for k, v in cls.__dataclass_fields__.items() if k in d})


def load_json(path: str, default):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def save_json(path: str, data):
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Claude Code icon (procedural spiral)
# ---------------------------------------------------------------------------

def draw_claude(surf: pygame.Surface, center: Tuple[int, int], size: int,
                angle: float, mouth_open: bool, direction: Vec):
    """Draw Claude Code spiral icon facing movement direction."""
    cx, cy = center
    radius = size // 2

    # Rotate spiral to face movement direction
    dir_angle = 0
    if direction.x > 0:
        dir_angle = 0
    elif direction.x < 0:
        dir_angle = math.pi
    elif direction.y < 0:
        dir_angle = -math.pi / 2
    elif direction.y > 0:
        dir_angle = math.pi / 2

    # Outer ring
    pygame.draw.circle(surf, C_CLAUDE_BODY, (cx, cy), radius, width=max(2, radius // 8))
    pygame.draw.circle(surf, C_CLAUDE_TEAL, (cx, cy), radius, width=max(2, radius // 10))

    # Spiral (3 turns)
    points = []
    for i in range(181):
        t = i / 180 * 3 * 2 * math.pi
        r = radius * 0.8 * (i / 180)
        x = cx + r * math.cos(t + angle + dir_angle)
        y = cy + r * math.sin(t + angle + dir_angle)
        points.append((x, y))
    if len(points) > 1:
        pygame.draw.lines(surf, C_CLAUDE_TEAL, False, points, max(2, radius // 7))

    # End dot
    if points:
        pygame.draw.circle(surf, C_CLAUDE_TEAL, (int(points[-1][0]), int(points[-1][1])), max(2, radius // 7))

    # Mouth (when moving)
    if mouth_open and (direction.x != 0 or direction.y != 0):
        mouth_angle = dir_angle
        # Draw pac-man style mouth
        pts = [(cx, cy)]
        for i in range(-30, 31):
            a = mouth_angle + i * math.pi / 180 * 45
            pts.append((cx + radius * math.cos(a), cy + radius * math.sin(a)))
        pygame.draw.polygon(surf, C_BLACK, pts)


# ---------------------------------------------------------------------------
# Ghost
# ---------------------------------------------------------------------------

class Ghost:
    def __init__(self, name: str, color: Tuple[int, int, int], ai: str,
                 start: Tuple[int, int]):
        self.name = name
        self.color = color
        self.ai = ai
        self.start_tile = start
        self.reset()

    def reset(self):
        self.pos = Vec(self.start_tile[1] * TILE + TILE // 2,
                       self.start_tile[0] * TILE + TILE // 2)
        self.dir = DIRECTIONS["NONE"]
        self.target_dir = DIRECTIONS["NONE"]
        self.frightened = False
        self.fright_timer = 0
        self.eaten = False
        self.in_house = True
        self.house_exit_timer = random.randint(0, 180)  # Staggered exit
        self.speed = GHOST_SPEED
        self.anim_frame = 0
        self.scatter_target = SCATTER_TARGETS.get(self.name, (0, 0))

    def get_tile(self) -> Tuple[int, int]:
        return (int(self.pos.y // TILE), int(self.pos.x // TILE))

    def is_at_tile_center(self) -> bool:
        tx, ty = self.get_tile()
        center = Vec(ty * TILE + TILE // 2, tx * TILE + TILE // 2)
        return (self.pos - center).length_sq() < (self.speed * 2) ** 2

    def can_move(self, maze, d: Vec) -> bool:
        tx = int((self.pos.x + d.x * TILE) // TILE)
        ty = int((self.pos.y + d.y * TILE) // TILE)
        if ty < 0 or ty >= len(maze) or tx < 0 or tx >= len(maze[0]):
            return False
        return maze[ty][tx] != WALL

    def valid_dirs(self, maze) -> List[Vec]:
        out = []
        for d in DIR_LIST:
            if self.can_move(maze, d):
                out.append(d)
        return out

    def opposite(self, d: Vec) -> Vec:
        return Vec(-d.x, -d.y)

    def choose_target(self, claude_pos: Vec, claude_dir: Vec,
                      ghosts: List["Ghost"], mode: str) -> Tuple[int, int]:
        """Return target tile (row, col)."""
        if self.eaten:
            return GHOST_HOME
        if mode == "scatter":
            return self.scatter_target
        if mode == "chase":
            if self.ai == "chase":  # Blinky
                return claude_pos.tile()
            if self.ai == "ambush":  # Pinky - 4 tiles ahead
                ahead = Vec(claude_pos.x + claude_dir.x * 4 * TILE,
                            claude_pos.y + claude_dir.y * 4 * TILE)
                return ahead.tile()
            if self.ai == "complex":  # Inky
                ahead = Vec(claude_pos.x + claude_dir.x * 2 * TILE,
                            claude_pos.y + claude_dir.y * 2 * TILE)
                blinky = ghosts[0] if ghosts else None
                if blinky:
                    vec = Vec(ahead.x - blinky.pos.x, ahead.y - blinky.pos.y)
                    target = Vec(ahead.x + vec.x, ahead.y + vec.y)
                    return target.tile()
                return ahead.tile()
            if self.ai == "shy":  # Clyde
                dist = abs(claude_pos.x - self.pos.x) + abs(claude_pos.y - self.pos.y)
                if dist > 8 * TILE:
                    return claude_pos.tile()
                return SCATTER_TARGETS["Clyde"]
        return claude_pos.tile()

    def pick_direction(self, maze, target_tile: Tuple[int, int]) -> Vec:
        """Choose best direction toward target, avoiding 180° turns."""
        valids = self.valid_dirs(maze)
        if not valids:
            return DIRECTIONS["NONE"]

        # Remove reverse direction unless it's the only option
        if len(valids) > 1:
            rev = self.opposite(self.dir)
            valids = [d for d in valids if d != rev]
            if not valids:
                valids = self.valid_dirs(maze)

        # Pick direction minimizing distance to target
        target_pos = Vec(target_tile[1] * TILE + TILE // 2,
                         target_tile[0] * TILE + TILE // 2)
        best = valids[0]
        best_dist = (self.pos + best * TILE - target_pos).length_sq()
        for d in valids[1:]:
            dist = (self.pos + d * TILE - target_pos).length_sq()
            if dist < best_dist:
                best = d
                best_dist = dist
        return best

    def update(self, maze, claude_pos: Vec, claude_dir: Vec,
               ghosts: List["Ghost"], mode: str, dt: float):
        self.anim_frame += dt * 10

        # Frightened timer
        if self.frightened:
            self.fright_timer -= dt * 1000
            if self.fright_timer <= 0:
                self.frightened = False
                self.speed = GHOST_SPEED

        # House logic
        if self.in_house:
            self.house_exit_timer -= dt * 1000
            if self.house_exit_timer <= 0:
                self.in_house = False
                self.dir = DIRECTIONS["UP"]
            else:
                # Move up/down inside house
                if self.pos.y > (GHOST_HOME[0] * TILE + TILE // 2):
                    self.dir = DIRECTIONS["UP"]
                else:
                    self.dir = DIRECTIONS["DOWN"]
            self._move(maze, dt)
            return

        if self.eaten:
            # Return to house
            target = GHOST_HOME
            if self.is_at_tile_center():
                self.dir = self.pick_direction(maze, target)
            self._move(maze, dt)
            if self.get_tile() == GHOST_HOME:
                self.eaten = False
                self.in_house = True
                self.house_exit_timer = 2000
                self.frightened = False
                self.speed = GHOST_SPEED
            return

        # Normal movement - only decide new direction at tile centers
        if self.is_at_tile_center():
            # Snap to center
            tx, ty = self.get_tile()
            self.pos = Vec(ty * TILE + TILE // 2, tx * TILE + TILE // 2)
            target = self.choose_target(claude_pos, claude_dir, ghosts, mode)
            self.dir = self.pick_direction(maze, target)

        self._move(maze, dt)

    def _move(self, maze, dt: float):
        # Handle tunnel wrap
        nx = self.pos.x + self.dir.x * self.speed
        ny = self.pos.y + self.dir.y * self.speed

        if nx < TILE // 2:
            nx = (MAZE_W - 1) * TILE + TILE // 2
        elif nx >= (MAZE_W - 1) * TILE + TILE // 2:
            nx = TILE // 2

        # Check wall collision at tile level
        tx = int(nx // TILE)
        ty = int(ny // TILE)
        if 0 <= ty < len(maze) and 0 <= tx < len(maze[0]) and maze[ty][tx] != WALL:
            self.pos = Vec(nx, ny)
        else:
            self.dir = DIRECTIONS["NONE"]

    def frighten(self, duration: int = 6000):
        if not self.eaten and not self.in_house:
            self.frightened = True
            self.fright_timer = duration
            self.speed = GHOST_FRIGHT_SPEED
            # Reverse direction
            self.dir = self.opposite(self.dir)

    def eat_ghost(self):
        self.eaten = True
        self.frightened = False
        self.speed = GHOST_EATEN_SPEED

    def draw(self, surf: pygame.Surface):
        cx = int(self.pos.x)
        cy = int(self.pos.y)
        r = TILE // 2 - 2

        if self.eaten:
            # Eyes only
            pygame.draw.circle(surf, C_WHITE, (cx, cy), r)
            pygame.draw.circle(surf, C_BLACK, (cx + 4, cy - 2), 3)
            pygame.draw.circle(surf, C_BLACK, (cx - 4, cy - 2), 3)
        elif self.frightened:
            # Flashing blue/white
            flash = int(self.anim_frame * 2) % 2 == 0
            col = C_BLUE if flash else C_WHITE
            pygame.draw.circle(surf, col, (cx, cy), r)
            # Scared eyes
            pygame.draw.circle(surf, C_WHITE, (cx + 4, cy - 2), 3)
            pygame.draw.circle(surf, C_WHITE, (cx - 4, cy - 2), 3)
            pygame.draw.circle(surf, C_BLACK, (cx + 5, cy - 2), 2)
            pygame.draw.circle(surf, C_BLACK, (cx - 5, cy - 2), 2)
        else:
            # Normal
            pygame.draw.circle(surf, self.color, (cx, cy), r)
            # Eyes follow direction
            ex, ey = 0, 0
            if self.dir.x > 0:
                ex = 3
            elif self.dir.x < 0:
                ex = -3
            if self.dir.y > 0:
                ey = 3
            elif self.dir.y < 0:
                ey = -3
            pygame.draw.circle(surf, C_WHITE, (cx + ex + 4, cy + ey - 3), 4)
            pygame.draw.circle(surf, C_WHITE, (cx + ex - 4, cy + ey - 3), 4)
            pygame.draw.circle(surf, C_BLACK, (cx + ex + 5, cy + ey - 3), 2)
            pygame.draw.circle(surf, C_BLACK, (cx + ex - 5, cy + ey - 3), 2)


# ---------------------------------------------------------------------------
# Claude (Pac-Man)
# ---------------------------------------------------------------------------

class Claude:
    def __init__(self, start: Tuple[int, int]):
        self.start_tile = start
        self.reset()

    def reset(self):
        self.pos = Vec(self.start_tile[1] * TILE + TILE // 2,
                       self.start_tile[0] * TILE + TILE // 2)
        self.dir = DIRECTIONS["NONE"]
        self.next_dir = DIRECTIONS["NONE"]
        self.anim_frame = 0
        self.mouth_open = True
        self.death_anim = 0
        self.dead = False

    def get_tile(self) -> Tuple[int, int]:
        return (int(self.pos.y // TILE), int(self.pos.x // TILE))

    def is_at_tile_center(self) -> bool:
        tx, ty = self.get_tile()
        center = Vec(ty * TILE + TILE // 2, tx * TILE + TILE // 2)
        return (self.pos - center).length_sq() < (CLAUDE_SPEED * 2) ** 2

    def can_move(self, maze, d: Vec) -> bool:
        tx = int((self.pos.x + d.x * TILE) // TILE)
        ty = int((self.pos.y + d.y * TILE) // TILE)
        if ty < 0 or ty >= len(maze) or tx < 0 or tx >= len(maze[0]):
            return False
        return maze[ty][tx] != WALL

    def update(self, maze, dt: float):
        self.anim_frame += dt * 15

        if self.dead:
            self.death_anim += dt * 1000
            return

        # Mouth animation
        self.mouth_open = int(self.anim_frame * 2) % 2 == 0

        # Buffered turn - try to change direction at tile centers
        if self.next_dir != DIRECTIONS["NONE"]:
            if self.can_move(maze, self.next_dir):
                if self.is_at_tile_center() or self.dir == DIRECTIONS["NONE"]:
                    self.dir = self.next_dir
                    self.next_dir = DIRECTIONS["NONE"]
                    # Snap to center
                    tx, ty = self.get_tile()
                    self.pos = Vec(ty * TILE + TILE // 2, tx * TILE + TILE // 2)

        # Move
        if self.dir != DIRECTIONS["NONE"]:
            nx = self.pos.x + self.dir.x * CLAUDE_SPEED
            ny = self.pos.y + self.dir.y * CLAUDE_SPEED

            # Tunnel wrap
            if nx < TILE // 2:
                nx = (MAZE_W - 1) * TILE + TILE // 2
            elif nx >= (MAZE_W - 1) * TILE + TILE // 2:
                nx = TILE // 2

            # Check wall
            tx = int(nx // TILE)
            ty = int(ny // TILE)
            if 0 <= ty < len(maze) and 0 <= tx < len(maze[0]) and maze[ty][tx] != WALL:
                self.pos = Vec(nx, ny)
            else:
                # Hit wall - stop
                self.dir = DIRECTIONS["NONE"]
                # Snap back to center of current tile
                tx, ty = self.get_tile()
                self.pos = Vec(ty * TILE + TILE // 2, tx * TILE + TILE // 2)

    def set_direction(self, d: Vec):
        self.next_dir = d

    def start_death(self):
        self.dead = True
        self.death_anim = 0
        self.dir = DIRECTIONS["NONE"]

    def draw(self, surf: pygame.Surface):
        cx = int(self.pos.x)
        cy = int(self.pos.y)
        size = TILE - 2
        angle = self.anim_frame * 0.3
        draw_claude(surf, (cx, cy), size, angle, self.mouth_open, self.dir)


# ---------------------------------------------------------------------------
# Particles
# ---------------------------------------------------------------------------

@dataclass
class Particle:
    pos: Vec
    vel: Vec
    life: float
    color: Tuple[int, int, int]
    size: float = 2.0

    def update(self, dt: float):
        self.pos = self.pos + self.vel * dt
        self.life -= dt
        self.vel = self.vel * 0.92

    def draw(self, surf: pygame.Surface):
        if self.life <= 0:
            return
        r = max(1, int(self.size * self.life))
        pygame.draw.circle(surf, self.color, (int(self.pos.x), int(self.pos.y)), r)


class ParticleSystem:
    def __init__(self):
        self.particles: List[Particle] = []

    def burst(self, pos: Vec, color: Tuple[int, int, int], count: int = 12):
        for _ in range(count):
            ang = random.random() * 2 * math.pi
            sp = random.uniform(20, 120)
            self.particles.append(Particle(
                Vec(pos.x, pos.y),
                Vec(math.cos(ang) * sp, math.sin(ang) * sp),
                random.uniform(0.3, 0.8),
                color,
                random.uniform(2, 5),
            ))

    def update(self, dt: float):
        for p in self.particles:
            p.update(dt)
        self.particles = [p for p in self.particles if p.life > 0]

    def draw(self, surf: pygame.Surface):
        for p in self.particles:
            p.draw(surf)


# ---------------------------------------------------------------------------
# Main Game
# ---------------------------------------------------------------------------

class Game:
    def __init__(self):
        pygame.init()
        pygame.mixer.init()
        self.screen = pygame.display.set_mode((WIDTH, HEIGHT))
        pygame.display.set_caption(TITLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("monospace", 20, bold=True)
        self.font_big = pygame.font.SysFont("monospace", 48, bold=True)
        self.font_small = pygame.font.SysFont("monospace", 16)

        self.audio = Audio(enabled=True)
        self.stats = Stats.from_dict(load_json(STATS_FILE, {}))
        self.highscore = load_json(HIGHSCORE_FILE, {"highscore": 0})["highscore"]

        self.difficulty = "normal"
        self.sound = True
        self.audio.enabled = self.sound

        self.reset_game()
        self.state = "TITLE"
        self.message = ""
        self.message_timer = 0.0

        # Game timing
        self.mode = "scatter"
        self.mode_timer = 0.0
        self.scatter_times = [7, 20, 7, 20, 5, 5]  # seconds
        self.chase_times = [20, 20, 20, 20, 20, 20]  # seconds
        self.mode_index = 0

    def save_all(self):
        save_json(HIGHSCORE_FILE, {"highscore": self.highscore})
        save_json(STATS_FILE, self.stats.to_dict())

    def reset_game(self):
        self.score = 0
        self.lives = 3
        self.level = 1
        self.maze = [row[:] for row in MAZE]
        self.dots_total = sum(r.count(DOT) + r.count(POWER) for r in self.maze)
        self.dots_eaten = 0
        self.claude = Claude(CLAUDE_START)
        self.ghosts = [Ghost(g["name"], g["color"], g["ai"], g["start"]) for g in GHOSTS_DATA]
        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0
        self.mode = "scatter"
        self.mode_timer = 0
        self.mode_index = 0
        self.particles = ParticleSystem()
        self.extra_life_given = False

    def count_dots(self) -> int:
        return sum(row.count(DOT) + row.count(POWER) for row in self.maze)

    def start_level(self):
        self.claude = Claude(CLAUDE_START)
        for g in self.ghosts:
            g.reset()
        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0
        self.mode = "scatter"
        self.mode_timer = 0
        self.mode_index = 0
        self.state = "PLAYING"
        self.extra_life_given = False

    def next_level(self):
        self.level += 1
        self.stats.levels_reached = max(self.stats.levels_reached, self.level)
        self.maze = [row[:] for row in MAZE]
        self.dots_total = self.count_dots()
        self.dots_eaten = 0
        self.start_level()
        self.state = "LEVELUP"
        self.message = f"LEVEL {self.level}"
        self.message_timer = 2.0
        if self.sound:
            self.audio.play_level_up()

    def lose_life(self):
        self.claude.start_death()
        self.state = "DEATH"
        self.message_timer = 2.0

    def handle_death(self):
        self.lives -= 1
        if self.lives <= 0:
            if self.score > self.highscore:
                self.highscore = self.score
            self.stats.games_played += 1
            self.stats.total_score += self.score
            self.stats.best_score = max(self.stats.best_score, self.score)
            self.save_all()
            self.state = "GAMEOVER"
            if self.sound:
                self.audio.play("death")
        else:
            self.claude = Claude(CLAUDE_START)
            for g in self.ghosts:
                g.reset()
            self.power_mode = False
            self.power_timer = 0
            self.state = "PLAYING"

    def check_win(self):
        if self.dots_eaten >= self.dots_total:
            if self.score > self.highscore:
                self.highscore = self.score
            self.stats.games_played += 1
            self.stats.total_score += self.score
            self.stats.best_score = max(self.stats.best_score, self.score)
            self.save_all()
            self.state = "WIN"

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.QUIT:
            return False

        if event.type == pygame.KEYDOWN:
            if self.state == "TITLE":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.start_level()
                elif event.key == pygame.K_h:
                    self.state = "HIGHSCORES"
                elif event.key == pygame.K_s:
                    self.state = "SETTINGS"
                elif event.key == pygame.K_q:
                    return False
            elif self.state == "HIGHSCORES":
                if event.key in (pygame.K_ESCAPE, pygame.K_SPACE, pygame.K_RETURN):
                    self.state = "TITLE"
            elif self.state == "SETTINGS":
                if event.key == pygame.K_ESCAPE:
                    self.state = "TITLE"
                elif event.key == pygame.K_1:
                    self.difficulty = "easy"
                elif event.key == pygame.K_2:
                    self.difficulty = "normal"
                elif event.key == pygame.K_3:
                    self.difficulty = "hard"
                elif event.key == pygame.K_m:
                    self.sound = not self.sound
                    self.audio.enabled = self.sound
            elif self.state == "PAUSED":
                if event.key == pygame.K_p:
                    self.state = "PLAYING"
                elif event.key == pygame.K_q:
                    self.state = "TITLE"
            elif self.state == "GAMEOVER":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.reset_game()
                    self.state = "TITLE"
                elif event.key == pygame.K_q:
                    return False
            elif self.state == "WIN":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.next_level()
                elif event.key == pygame.K_q:
                    return False
            elif self.state == "LEVELUP":
                if event.key in (pygame.K_SPACE, pygame.K_RETURN):
                    self.start_level()
            elif self.state == "PLAYING":
                if event.key in (pygame.K_w, pygame.K_UP):
                    self.claude.set_direction(DIRECTIONS["UP"])
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    self.claude.set_direction(DIRECTIONS["DOWN"])
                elif event.key in (pygame.K_a, pygame.K_LEFT):
                    self.claude.set_direction(DIRECTIONS["LEFT"])
                elif event.key in (pygame.K_d, pygame.K_RIGHT):
                    self.claude.set_direction(DIRECTIONS["RIGHT"])
                elif event.key == pygame.K_p:
                    self.state = "PAUSED"
                elif event.key == pygame.K_q:
                    self.state = "TITLE"
        return True

    def update(self, dt: float):
        if self.state == "TITLE" or self.state == "HIGHSCORES" or self.state == "SETTINGS":
            return

        if self.state == "PAUSED":
            return

        if self.state == "DEATH":
            self.message_timer -= dt
            if self.message_timer <= 0:
                self.handle_death()
            return

        if self.state == "GAMEOVER" or self.state == "WIN" or self.state == "LEVELUP":
            if self.message_timer > 0:
                self.message_timer -= dt
                if self.message_timer <= 0:
                    self.message = ""
            return

        # PLAYING
        speed_mod = {"easy": 0.9, "normal": 1.0, "hard": 1.15}[self.difficulty]

        # Update mode timer (scatter/chase)
        self.mode_timer += dt
        scatter_dur = self.scatter_times[min(self.mode_index, len(self.scatter_times) - 1)]
        chase_dur = self.chase_times[min(self.mode_index, len(self.chase_times) - 1)]

        if self.mode == "scatter" and self.mode_timer >= scatter_dur:
            self.mode = "chase"
            self.mode_timer = 0
            self.mode_index += 1
        elif self.mode == "chase" and self.mode_timer >= chase_dur:
            self.mode = "scatter"
            self.mode_timer = 0
            self.mode_index += 1

        # Update Claude
        self.claude.update(self.maze, dt)

        # Update ghosts
        for g in self.ghosts:
            g.update(self.maze, self.claude.pos, self.claude.dir,
                     self.ghosts, self.mode, dt)

            # Collision check
            if not g.eaten and not g.in_house:
                dist = math.hypot(self.claude.pos.x - g.pos.x, self.claude.pos.y - g.pos.y)
                if dist < TILE * 0.7:
                    if self.power_mode and g.frightened:
                        g.eat_ghost()
                        self.ghosts_eaten_streak += 1
                        pts = 200 * (2 ** (self.ghosts_eaten_streak - 1))
                        self.score += pts
                        self.stats.ghosts_eaten += 1
                        self.particles.burst(g.pos, C_WHITE, 18)
                        if self.sound:
                            self.audio.play("eat_ghost")
                        self.message = f"+{pts}"
                        self.message_timer = 1.0
                    elif not self.power_mode:
                        self.lose_life()
                        return

        # Dot eating
        ty, tx = self.claude.get_tile()
        if 0 <= ty < len(self.maze) and 0 <= tx < len(self.maze[0]):
            cell = self.maze[ty][tx]
            if cell == DOT:
                self.maze[ty][tx] = EMPTY
                self.score += 10
                self.dots_eaten += 1
                self.stats.dots_eaten += 1
                self.particles.burst(self.claude.pos, C_YELLOW, 5)
                if self.sound:
                    self.audio.play("eat")
            elif cell == POWER:
                self.maze[ty][tx] = EMPTY
                self.score += 50
                self.dots_eaten += 1
                self.stats.power_pellets += 1
                self.power_mode = True
                self.power_timer = 6.0
                self.ghosts_eaten_streak = 0
                for g in self.ghosts:
                    if not g.in_house and not g.eaten:
                        g.frighten(6000)
                self.particles.burst(self.claude.pos, C_CYAN, 20)
                if self.sound:
                    self.audio.play("power")

        # Power timer
        if self.power_mode:
            self.power_timer -= dt
            if self.power_timer <= 0:
                self.power_mode = False
                for g in self.ghosts:
                    if not g.eaten and not g.in_house:
                        g.frightened = False
                        g.speed = GHOST_SPEED * speed_mod

        # Extra life at 10000
        if not self.extra_life_given and self.score >= 10000:
            self.lives += 1
            self.extra_life_given = True
            if self.sound:
                self.audio.play("extra")

        self.particles.update(dt)
        self.check_win()

    # -- Drawing ------------------------------------------------------------

    def draw_maze(self):
        for y, row in enumerate(self.maze):
            for x, cell in enumerate(row):
                px = x * TILE
                py = y * TILE
                if cell == WALL:
                    pygame.draw.rect(self.screen, C_BLUE, (px, py, TILE, TILE))
                    pygame.draw.rect(self.screen, C_DARK_BLUE, (px, py, TILE, TILE), width=2)
                elif cell == DOT:
                    pygame.draw.circle(self.screen, C_WHITE,
                                       (px + TILE // 2, py + TILE // 2), 2)
                elif cell == POWER:
                    r = 5 + int(2 * math.sin(pygame.time.get_ticks() * 0.01))
                    pygame.draw.circle(self.screen, C_WHITE,
                                       (px + TILE // 2, py + TILE // 2), r)

    def draw_ui(self):
        # Score
        score_s = self.font.render(f"SCORE: {self.score:06d}", True, C_WHITE)
        self.screen.blit(score_s, (10, 5))
        hi_s = self.font.render(f"HI: {self.highscore:06d}", True, C_YELLOW)
        self.screen.blit(hi_s, (WIDTH // 2 - hi_s.get_width() // 2, 5))
        lvl_s = self.font.render(f"LEVEL: {self.level}", True, C_CLAUDE_TEAL)
        self.screen.blit(lvl_s, (WIDTH - lvl_s.get_width() - 10, 5))

        # Lives
        for i in range(self.lives):
            draw_claude(self.screen, (20 + i * 28, 38), 20,
                        pygame.time.get_ticks() * 0.002, False, DIRECTIONS["LEFT"])

        # Power indicator
        if self.power_mode:
            pws = self.font.render("POWER!", True, C_RED)
            self.screen.blit(pws, (10, 30))
            bar_w = int(150 * max(0, self.power_timer) / 6.0)
            pygame.draw.rect(self.screen, C_RED, (80, 34, bar_w, 6))

        # Dots counter
        prog = self.font_small.render(f"Tokens: {self.dots_eaten}/{self.dots_total}", True, C_GRAY)
        self.screen.blit(prog, (WIDTH - prog.get_width() - 10, 32))

    def draw_message(self):
        if self.message and self.message_timer > 0:
            ms = self.font_big.render(self.message, True, C_YELLOW)
            r = ms.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 60))
            self.screen.blit(ms, r)

    def draw_title(self):
        self.screen.fill(C_BLACK)
        title = self.font_big.render(TITLE, True, C_CLAUDE_TEAL)
        self.screen.blit(title, title.get_rect(center=(WIDTH // 2, 100)))

        draw_claude(self.screen, (WIDTH // 2, 200), 120,
                    pygame.time.get_ticks() * 0.002, True, DIRECTIONS["LEFT"])

        menu = [
            "SPACE / ENTER - START",
            "H             - HIGH SCORES",
            "S             - SETTINGS",
            "Q             - QUIT",
        ]
        for i, m in enumerate(menu):
            s = self.font.render(m, True, C_WHITE)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, 350 + i * 35)))

        hi = self.font.render(f"HIGH SCORE: {self.highscore:06d}", True, C_YELLOW)
        self.screen.blit(hi, hi.get_rect(center=(WIDTH // 2, 500)))

    def draw_pause(self):
        ov = pygame.Surface((WIDTH, HEIGHT))
        ov.set_alpha(150)
        ov.fill(C_BLACK)
        self.screen.blit(ov, (0, 0))
        p = self.font_big.render("PAUSED", True, C_WHITE)
        self.screen.blit(p, p.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        h = self.font.render("P - resume   Q - menu", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40)))

    def draw_game_over(self):
        ov = pygame.Surface((WIDTH, HEIGHT))
        ov.set_alpha(150)
        ov.fill(C_BLACK)
        self.screen.blit(ov, (0, 0))
        lines = [
            ("GAME OVER", C_RED, 48),
            (f"Score: {self.score:06d}", C_WHITE, 28),
            (f"High Score: {self.highscore:06d}", C_YELLOW, 24),
            ("SPACE/ENTER - MENU", C_WHITE, 20),
            ("Q - QUIT", C_GRAY, 18),
        ]
        cy = HEIGHT // 2 - 80
        for text, col, size in lines:
            f = pygame.font.SysFont("monospace", size, bold=True)
            s = f.render(text, True, col)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, cy)))
            cy += size + 12

    def draw_win(self):
        ov = pygame.Surface((WIDTH, HEIGHT))
        ov.set_alpha(150)
        ov.fill(C_BLACK)
        self.screen.blit(ov, (0, 0))
        lines = [
            ("YOU WIN!", C_CLAUDE_TEAL, 48),
            (f"Score: {self.score:06d}", C_WHITE, 28),
            (f"High Score: {self.highscore:06d}", C_YELLOW, 24),
            ("SPACE/ENTER - NEXT LEVEL", C_WHITE, 20),
            ("Q - QUIT", C_GRAY, 18),
        ]
        cy = HEIGHT // 2 - 80
        for text, col, size in lines:
            f = pygame.font.SysFont("monospace", size, bold=True)
            s = f.render(text, True, col)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, cy)))
            cy += size + 12

    def draw_level_up(self):
        ov = pygame.Surface((WIDTH, HEIGHT))
        ov.set_alpha(150)
        ov.fill(C_BLACK)
        self.screen.blit(ov, (0, 0))
        l = self.font_big.render(f"LEVEL {self.level}", True, C_CLAUDE_TEAL)
        self.screen.blit(l, l.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        h = self.font.render("SPACE / ENTER - CONTINUE", True, C_WHITE)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))

    def draw_highscores(self):
        self.screen.fill(C_BLACK)
        t = self.font_big.render("HIGH SCORES", True, C_CLAUDE_TEAL)
        self.screen.blit(t, t.get_rect(center=(WIDTH // 2, 80)))
        rows = [
            ("Best Score", f"{self.stats.best_score:06d}"),
            ("Total Score", f"{self.stats.total_score:06d}"),
            ("Games Played", str(self.stats.games_played)),
            ("Dots Eaten", str(self.stats.dots_eaten)),
            ("Ghosts Eaten", str(self.stats.ghosts_eaten)),
            ("Power Pellets", str(self.stats.power_pellets)),
            ("Levels Reached", str(self.stats.levels_reached)),
        ]
        cy = 160
        for label, val in rows:
            ls = self.font.render(label, True, C_GRAY)
            vs = self.font.render(val, True, C_WHITE)
            self.screen.blit(ls, (WIDTH // 2 - 180, cy))
            self.screen.blit(vs, (WIDTH // 2 + 40, cy))
            cy += 35
        h = self.font_small.render("SPACE/ESC - BACK", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, 500)))

    def draw_settings(self):
        self.screen.fill(C_BLACK)
        t = self.font_big.render("SETTINGS", True, C_CLAUDE_TEAL)
        self.screen.blit(t, t.get_rect(center=(WIDTH // 2, 80)))

        diff = {"easy": "EASY", "normal": "NORMAL", "hard": "HARD"}[self.difficulty]
        rows = [
            ("DIFFICULTY", diff, "1/2/3"),
            ("SOUND", "ON" if self.sound else "OFF", "M - toggle"),
        ]
        cy = 180
        for label, val, hint in rows:
            ls = self.font.render(label, True, C_GRAY)
            vs = self.font.render(val, True, C_WHITE)
            hs = self.font_small.render(hint, True, C_GRAY)
            self.screen.blit(ls, (WIDTH // 2 - 220, cy))
            self.screen.blit(vs, (WIDTH // 2 - 20, cy))
            self.screen.blit(hs, (WIDTH // 2 + 120, cy))
            cy += 45
        h = self.font_small.render("ESC - BACK", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, 500)))

    def draw(self):
        self.screen.fill(C_BLACK)

        if self.state == "TITLE":
            self.draw_title()
        elif self.state == "HIGHSCORES":
            self.draw_highscores()
        elif self.state == "SETTINGS":
            self.draw_settings()
        else:
            self.draw_maze()
            self.particles.draw(self.screen)
            for g in self.ghosts:
                g.draw(self.screen)
            self.claude.draw(self.screen)
            self.draw_ui()
            self.draw_message()

            if self.state == "PAUSED":
                self.draw_pause()
            elif self.state == "GAMEOVER":
                self.draw_game_over()
            elif self.state == "WIN":
                self.draw_win()
            elif self.state == "LEVELUP":
                self.draw_level_up()

        pygame.display.flip()

    def run(self):
        running = True
        while running:
            dt = self.clock.tick(FPS) / 1000.0
            for event in pygame.event.get():
                if not self.handle_event(event):
                    running = False
            self.update(dt)
            self.draw()
        pygame.quit()
        self.save_all()


def main():
    try:
        Game().run()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f"Error: {exc}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()