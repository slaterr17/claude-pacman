#!/usr/bin/env python3
"""
Claude-Pacman — detailed Pac-Man clone with pygame.
Main character: Claude Code icon (spiral drawn procedurally).
Dots: Tokens (•). Power tokens: ◇. Ghosts with distinct AI.
Features: title screen, high scores, stats, particles, procedural sounds,
difficulty levels, settings, animated Claude mouth, big maze.
"""

import json
import math
import os
import random
import sys
from dataclasses import dataclass, field
from typing import List, Tuple

import numpy as np
import pygame

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TITLE = "CLAUDE-PACMAN"
VERSION = "1.2.0"

TILE = 24
MAZE_W = 28
MAZE_H = 31
WIDTH = MAZE_W * TILE
HEIGHT = MAZE_H * TILE + 60  # extra space for UI
FPS = 60

# Colors (RGB)
C_BLACK = (0, 0, 0)
C_BLUE = (33, 150, 243)
C_DARK_BLUE = (13, 71, 161)
C_WHITE = (255, 255, 255)
C_YELLOW = (255, 235, 59)
C_RED = (244, 67, 54)
C_MAGENTA = (233, 30, 99)
C_CYAN = (3, 169, 244)
C_GREEN = (76, 175, 80)
C_ORANGE = (255, 152, 0)
C_GRAY = (158, 158, 158)
C_CLAUDE_SPIRAL = (0, 188, 212)  # Claude teal
C_CLAUDE_BODY = (240, 240, 240)

# Maze tiles
WALL = "#"
DOT = "•"
POWER = "◇"
EMPTY = " "
GHOST_DOOR = "-"

# Perfect 31x28 maze - all rows exactly 28 chars
MAZE_RAW = [
    "############################",  # 0
    "#••••••••••••##••••••••••••#",  # 1
    "#◇####•######•##•##########◇",  # 2
    "#••••••••••••••••••••••••••#",  # 3
    "#•####•##•######•##•####•##•",  # 4
    "#••••••••••••••••••••••••••#",  # 5
    "##•##•#########•##•##•#####•",  # 6
    "  #•##•••##••##••##•••##•#  ",  # 7 (added trailing space)
    "  #••##•••##••##••##•••##•  ",  # 8 (added trailing space)
    "######•••##••##••##•••######",  # 9
    "     #•••##••##••##•••#     ",  # 10
    "     #•••##────##•••#       ",  # 11 ghost house door (28)
    "######•••##====##•••######  ",  # 12 ghost house (added 2 spaces)
    "#••••••••••••••••••••••••••#",  # 13
    "#•####•##•######•##•####•##•",  # 14
    "#••••••••••••••••••••••••••#",  # 15
    "#◇####•######•##•##########◇",  # 16
    "#••••••••••••##••••••••••••#",  # 17
    "############################",  # 18
    "                            ",  # 19 empty padding
    "                            ",  # 20
    "                            ",  # 21
    "                            ",  # 22
    "                            ",  # 23
    "                            ",  # 24
    "                            ",  # 25
    "                            ",  # 26
    "                            ",  # 27
    "                            ",  # 28
    "                            ",  # 29
    "                            ",  # 30
]

# Verify maze dimensions
assert len(MAZE_RAW) == MAZE_H, f"Expected {MAZE_H} rows, got {len(MAZE_RAW)}"
for i, row in enumerate(MAZE_RAW):
    assert len(row) == MAZE_W, f"Row {i} has {len(row)} chars, expected {MAZE_W}"

MAZE: List[List[str]] = [list(row) for row in MAZE_RAW]

# Ghost house: interior at row 12, cols 13-14 (the '=' chars)
# Door at row 11, cols 13-14 (the '─' chars)
# Make door and interior passable
for c in [13, 14]:
    MAZE[11][c] = EMPTY  # door
    MAZE[12][c] = EMPTY  # interior

GHOST_HOME = (12, 13)  # center-left of ghost house interior
GHOST_SPAWNS = [
    (12, 13), (12, 14),  # inside house
    (12, 13), (12, 14),  # inside house (4 ghosts)
]

CLAUDE_START_POS = (17, 14)  # row 17, col 14
# Ensure claude start is on a dot
if MAZE[17][14] == WALL:
    MAZE[17][14] = DOT

GHOSTS = [
    {"name": "Blinky",   "color": C_RED,    "ai": "chase",   "home": GHOST_SPAWNS[0]},
    {"name": "Pinky",    "color": C_MAGENTA,"ai": "ambush",  "home": GHOST_SPAWNS[1]},
    {"name": "Inky",     "color": C_CYAN,   "ai": "complex", "home": GHOST_SPAWNS[2]},
    {"name": "Clyde",    "color": C_ORANGE, "ai": "shy",     "home": GHOST_SPAWNS[3]},
]

HIGHSCORE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "highscore.json")
STATS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "stats.json")


# ---------------------------------------------------------------------------
# Audio (procedural with numpy)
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
        stereo = np.column_stack([sig, sig])
        return stereo

    def _build_sounds(self):
        def make(freq, dur, vol=0.4, wave="square"):
            arr = self._tone(freq, dur, vol, wave)
            return pygame.sndarray.make_sound(arr)

        self.snd_eat = make(660, 0.05, 0.3, "square")
        self.snd_power = make(440, 0.3, 0.5, "sine")
        self.snd_eat_ghost = make(880, 0.15, 0.5, "square")
        self.snd_death = make(150, 0.8, 0.7, "saw")
        self.snd_level = [make(660, 0.12, 0.4), make(880, 0.12, 0.4), make(1100, 0.3, 0.5)]
        self.snd_extra = make(1200, 0.2, 0.5, "sine")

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
# Data classes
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

    def length_sq(self) -> float:
        return self.x * self.x + self.y * self.y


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


@dataclass
class Stats:
    games_played: int = 0
    total_score: int = 0
    best_score: int = 0
    dots_eaten: int = 0
    ghosts_eaten: int = 0
    power_tokens: int = 0
    levels_reached: int = 1
    play_time: float = 0.0

    def to_dict(self):
        return {k: getattr(self, k) for k in self.__dataclass_fields__}

    @classmethod
    def from_dict(cls, d):
        return cls(**{k: d.get(k, v) for k, v in cls.__dataclass_fields__.items() if k in d})


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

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
# Claude icon (spiral) drawing
# ---------------------------------------------------------------------------

def draw_claude_icon(surf: pygame.Surface, center: Tuple[int, int], size: int,
                     angle: float, open_mouth: bool = False):
    """Draw Claude Code spiral icon procedurally."""
    cx, cy = center
    # Outer circle body
    pygame.draw.circle(surf, C_CLAUDE_BODY, (cx, cy), size // 2, width=max(2, size // 10))
    pygame.draw.circle(surf, C_CLAUDE_SPIRAL, (cx, cy), size // 2, width=max(2, size // 12))

    # Spiral
    turns = 3
    points = []
    for i in range(turns * 60 + 1):
        t = i / (turns * 60) * turns * 2 * math.pi
        r = size * 0.32 * (i / (turns * 60))
        x = cx + r * math.cos(t + angle)
        y = cy + r * math.sin(t + angle)
        points.append((x, y))
    if len(points) > 1:
        pygame.draw.lines(surf, C_CLAUDE_SPIRAL, False, points, max(2, size // 14))

    # Dot at end
    if points:
        pygame.draw.circle(surf, C_CLAUDE_SPIRAL, (int(points[-1][0]), int(points[-1][1])), max(2, size // 10))

    # Mouth if open
    if open_mouth:
        mw = size // 3
        mh = size // 4
        pygame.draw.ellipse(surf, C_BLACK, (cx - mw // 2, cy - mh // 2, mw, mh))


# ---------------------------------------------------------------------------
# Entities
# ---------------------------------------------------------------------------

class Ghost:
    def __init__(self, name: str, color: Tuple[int, int, int], ai: str,
                 home: Tuple[int, int], start: Tuple[int, int]):
        self.name = name
        self.color = color
        self.ai = ai
        self.home = home
        self.start = start
        self.reset()

    def reset(self):
        self.pos = Vec(self.start[1] * TILE + TILE // 2, self.start[0] * TILE + TILE // 2)
        self.dir = Vec(0, 0)
        self.next_dir = Vec(0, 0)
        self.frightened = False
        self.fright_timer = 0
        self.eaten = False
        self.in_house = True
        self.house_timer = random.randint(60, 180)
        self.speed = 1.5
        self.frame = 0

    def tile(self) -> Tuple[int, int]:
        return (int(self.pos.y // TILE), int(self.pos.x // TILE))

    def can_move(self, maze, tx: int, ty: int) -> bool:
        if ty < 0 or ty >= len(maze) or tx < 0 or tx >= len(maze[0]):
            return False
        t = maze[ty][tx]
        return t != WALL

    def valid_dirs(self, maze) -> List[Vec]:
        cx, cy = int(self.pos.x), int(self.pos.y)
        out = []
        for d in [Vec(0, -1), Vec(0, 1), Vec(-1, 0), Vec(1, 0)]:
            nx = (cx + int(d.x * TILE)) // TILE
            ny = (cy + int(d.y * TILE)) // TILE
            if self.can_move(maze, nx, ny):
                out.append(d)
        return out

    def target(self, claude: Vec, claude_dir: Vec, ghosts: List["Ghost"], mode: str) -> Vec:
        if self.eaten:
            return Vec(GHOST_HOME[1] * TILE + TILE // 2, GHOST_HOME[0] * TILE + TILE // 2)
        if mode == "scatter":
            corners = {
                "Blinky": Vec(1 * TILE + TILE // 2, 1 * TILE + TILE // 2),
                "Pinky": Vec((MAZE_W - 2) * TILE + TILE // 2, 1 * TILE + TILE // 2),
                "Inky": Vec(1 * TILE + TILE // 2, (MAZE_H - 2) * TILE + TILE // 2),
                "Clyde": Vec((MAZE_W - 2) * TILE + TILE // 2, (MAZE_H - 2) * TILE + TILE // 2),
            }
            return corners.get(self.name, Vec(TILE + TILE // 2, TILE + TILE // 2))
        if mode == "chase":
            if self.ai == "chase":
                return Vec(claude.x, claude.y)
            if self.ai == "ambush":
                ahead = Vec(claude.x + claude_dir.x * 4 * TILE,
                            claude.y + claude_dir.y * 4 * TILE)
                return ahead
            if self.ai == "complex":
                ahead = Vec(claude.x + claude_dir.x * 2 * TILE,
                            claude.y + claude_dir.y * 2 * TILE)
                blinky = ghosts[0] if ghosts else None
                if blinky:
                    vec = Vec(ahead.x - blinky.pos.x, ahead.y - blinky.pos.y)
                    return Vec(ahead.x + vec.x, ahead.y + vec.y)
                return ahead
            if self.ai == "shy":
                if abs(claude.x - self.pos.x) + abs(claude.y - self.pos.y) > 8 * TILE:
                    return Vec(claude.x, claude.y)
                return Vec((MAZE_W - 2) * TILE + TILE // 2, (MAZE_H - 2) * TILE + TILE // 2)
        return Vec(claude.x, claude.y)

    def pick_move(self, maze, target: Vec, forbidden: Vec) -> Vec:
        valids = self.valid_dirs(maze)
        if not valids:
            return Vec(0, 0)
        if len(valids) > 1 and (forbidden.x != 0 or forbidden.y != 0):
            inv = Vec(-forbidden.x, -forbidden.y)
            valids = [d for d in valids if not (d.x == inv.x and d.y == inv.y)]
            if not valids:
                valids = self.valid_dirs(maze)
        best = valids[0]
        p0 = Vec(self.pos.x + best.x * TILE, self.pos.y + best.y * TILE)
        best_d = (p0 - target).length_sq()
        for d in valids[1:]:
            p = Vec(self.pos.x + d.x * TILE, self.pos.y + d.y * TILE)
            d2 = (p - target).length_sq()
            if d2 < best_d:
                best = d
                best_d = d2
        return best

    def update(self, maze, claude: Vec, claude_dir: Vec, ghosts: List["Ghost"],
               mode: str, power_mode: bool):
        self.frame = (self.frame + 1) % 20

        if self.frightened:
            self.fright_timer -= 1
            if self.fright_timer <= 0:
                self.frightened = False
                self.speed = 1.5

        if self.in_house:
            self.house_timer -= 1
            if self.house_timer <= 0:
                self.in_house = False
                self.dir = Vec(0, -1)
            else:
                self.dir = Vec(random.choice([-1, 0, 1]), random.choice([-1, 0, 1]))
            self._step(maze)
            return

        if self.eaten:
            target = Vec(GHOST_HOME[1] * TILE + TILE // 2, GHOST_HOME[0] * TILE + TILE // 2)
            self.dir = self.pick_move(maze, target, Vec(-self.dir.x, -self.dir.y))
            self._step(maze)
            tx, ty = self.tile()
            if (ty, tx) == GHOST_HOME:
                self.eaten = False
                self.in_house = True
                self.house_timer = 60
                self.frightened = False
                self.speed = 1.5
            return

        tgt = self.target(claude, claude_dir, ghosts, mode)
        self.dir = self.pick_move(maze, tgt, Vec(-self.dir.x, -self.dir.y))
        self._step(maze)

    def _step(self, maze):
        nx = self.pos.x + self.dir.x * self.speed
        ny = self.pos.y + self.dir.y * self.speed
        # tunnel wrap
        if nx < 0:
            nx = (MAZE_W - 1) * TILE + TILE // 2
        elif nx >= MAZE_W * TILE:
            nx = TILE // 2
        # wall check at tile level
        tx = int(nx // TILE)
        ty = int(ny // TILE)
        if self.can_move(maze, tx, ty):
            self.pos = Vec(nx, ny)
        else:
            self.dir = Vec(0, 0)

    def frighten(self, duration: int = 400):
        if not self.eaten and not self.in_house:
            self.frightened = True
            self.fright_timer = duration
            self.speed = 1.0

    def eat_ghost(self):
        self.eaten = True
        self.frightened = False
        self.speed = 3.0

    def draw(self, surf: pygame.Surface, offset_x: int, offset_y: int):
        cx = int(self.pos.x) + offset_x
        cy = int(self.pos.y) + offset_y
        r = TILE // 2 - 2
        if self.eaten:
            # eyes
            pygame.draw.circle(surf, C_WHITE, (cx, cy), r)
            pygame.draw.circle(surf, C_BLACK, (cx + 4, cy - 2), 3)
            pygame.draw.circle(surf, C_BLACK, (cx - 4, cy - 2), 3)
        elif self.frightened:
            col = C_BLUE if (self.frame // 10) % 2 == 0 else C_WHITE
            pygame.draw.circle(surf, col, (cx, cy), r)
            # scared eyes
            pygame.draw.circle(surf, C_WHITE, (cx + 4, cy - 2), 3)
            pygame.draw.circle(surf, C_WHITE, (cx - 4, cy - 2), 3)
            pygame.draw.circle(surf, C_BLACK, (cx + 5, cy - 2), 2)
            pygame.draw.circle(surf, C_BLACK, (cx - 5, cy - 2), 2)
        else:
            pygame.draw.circle(surf, self.color, (cx, cy), r)
            # eyes
            pygame.draw.circle(surf, C_WHITE, (cx + 4, cy - 3), 4)
            pygame.draw.circle(surf, C_WHITE, (cx - 4, cy - 3), 4)
            pygame.draw.circle(surf, C_BLACK, (cx + 5, cy - 3), 2)
            pygame.draw.circle(surf, C_BLACK, (cx - 5, cy - 3), 2)


class Claude:
    def __init__(self, start: Tuple[int, int]):
        self.start = start
        self.reset()

    def reset(self):
        self.pos = Vec(self.start[1] * TILE + TILE // 2, self.start[0] * TILE + TILE // 2)
        self.dir = Vec(0, 0)
        self.next_dir = Vec(0, 0)
        self.frame = 0
        self.radius = TILE // 2 - 2

    def tile(self) -> Tuple[int, int]:
        return (int(self.pos.y // TILE), int(self.pos.x // TILE))

    def can_move(self, maze, d: Vec) -> bool:
        tx = int((self.pos.x + d.x * TILE) // TILE)
        ty = int((self.pos.y + d.y * TILE) // TILE)
        if ty < 0 or ty >= len(maze) or tx < 0 or tx >= len(maze[0]):
            return False
        return maze[ty][tx] != WALL

    def update(self, maze):
        self.frame = (self.frame + 1) % 40
        # buffered turn
        if self.next_dir.x != 0 or self.next_dir.y != 0:
            if self.can_move(maze, self.next_dir):
                self.dir = self.next_dir
                self.next_dir = Vec(0, 0)

        if self.dir.x != 0 or self.dir.y != 0:
            nx = self.pos.x + self.dir.x * 2.2
            ny = self.pos.y + self.dir.y * 2.2
            # tunnel wrap
            if nx < 0:
                nx = (MAZE_W - 1) * TILE + TILE // 2
            elif nx >= MAZE_W * TILE:
                nx = TILE // 2
            tx = int(nx // TILE)
            ty = int(ny // TILE)
            if 0 <= ty < len(maze) and 0 <= tx < len(maze[0]) and maze[ty][tx] != WALL:
                self.pos = Vec(nx, ny)
            else:
                self.dir = Vec(0, 0)

    def draw(self, surf: pygame.Surface, offset_x: int, offset_y: int):
        cx = int(self.pos.x) + offset_x
        cy = int(self.pos.y) + offset_y
        open_mouth = (self.frame // 10) % 2 == 0
        draw_claude_icon(surf, (cx, cy), TILE - 4, self.frame * 0.15, open_mouth)


# ---------------------------------------------------------------------------
# Particles
# ---------------------------------------------------------------------------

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
        self.level_start_time = 0.0

    # -- persistence --------------------------------------------------------

    def save_all(self):
        save_json(HIGHSCORE_FILE, {"highscore": self.highscore})
        save_json(STATS_FILE, self.stats.to_dict())

    # -- game flow ----------------------------------------------------------

    def reset_game(self):
        self.score = 0
        self.lives = 3
        self.level = 1
        self.maze = [row[:] for row in MAZE]
        self.dots_total = self.count_dots()
        self.dots_eaten = 0
        self.claude = Claude(CLAUDE_START_POS)
        self.ghosts = [
            Ghost(g["name"], g["color"], g["ai"], g["home"], g["home"])
            for g in GHOSTS
        ]
        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0
        self.mode = "chase"
        self.mode_timer = 0
        self.particles = ParticleSystem()
        self.level_start_time = pygame.time.get_ticks() / 1000.0

    def count_dots(self) -> int:
        return sum(row.count(DOT) + row.count(POWER) for row in self.maze)

    def start_level(self):
        self.claude = Claude(CLAUDE_START_POS)
        for g in self.ghosts:
            g.reset()
        self.power_mode = False
        self.power_timer = 0
        self.ghosts_eaten_streak = 0
        self.mode = "chase"
        self.mode_timer = 0
        self.state = "PLAYING"
        self.level_start_time = pygame.time.get_ticks() / 1000.0

    def next_level(self):
        self.level += 1
        self.stats.levels_reached = max(self.stats.levels_reached, self.level)
        self.dots_total = self.count_dots()
        self.dots_eaten = 0
        self.maze = [row[:] for row in MAZE]
        self.start_level()
        self.state = "LEVELUP"
        self.message = f"LEVEL {self.level}"
        self.message_timer = 2.0
        if self.sound:
            self.audio.play_level_up()

    def lose_life(self):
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
            self.claude = Claude(CLAUDE_START_POS)
            for g in self.ghosts:
                g.reset()
            self.power_mode = False
            self.power_timer = 0
            self.state = "PLAYING"
            self.message = "LIFE LOST"
            self.message_timer = 2.0

    def check_win(self):
        if self.dots_eaten >= self.dots_total:
            if self.score > self.highscore:
                self.highscore = self.score
            self.stats.games_played += 1
            self.stats.total_score += self.score
            self.stats.best_score = max(self.stats.best_score, self.score)
            self.save_all()
            self.state = "WIN"

    # -- input --------------------------------------------------------------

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
                    self.claude.next_dir = Vec(0, -1)
                elif event.key in (pygame.K_s, pygame.K_DOWN):
                    self.claude.next_dir = Vec(0, 1)
                elif event.key in (pygame.K_a, pygame.K_LEFT):
                    self.claude.next_dir = Vec(-1, 0)
                elif event.key in (pygame.K_d, pygame.K_RIGHT):
                    self.claude.next_dir = Vec(1, 0)
                elif event.key == pygame.K_p:
                    self.state = "PAUSED"
                elif event.key == pygame.K_q:
                    self.state = "TITLE"
        return True

    # -- update -------------------------------------------------------------

    def update(self, dt: float):
        if self.state != "PLAYING":
            if self.message_timer > 0:
                self.message_timer -= dt
                if self.message_timer <= 0:
                    self.message = ""
            return

        speed_mod = {"easy": 0.9, "normal": 1.0, "hard": 1.15}[self.difficulty]

        self.claude.update(self.maze)

        # mode switching
        self.mode_timer += dt * 60
        if self.mode == "chase" and self.mode_timer >= 600 * speed_mod:
            self.mode = "scatter"
            self.mode_timer = 0
        elif self.mode == "scatter" and self.mode_timer >= 400 * speed_mod:
            self.mode = "chase"
            self.mode_timer = 0

        claude_dir = self.claude.dir
        if claude_dir.x == 0 and claude_dir.y == 0:
            claude_dir = Vec(0, -1)

        for g in self.ghosts:
            g.update(self.maze, self.claude.pos, claude_dir, self.ghosts,
                     self.mode, self.power_mode)

            # collision
            dist = math.hypot(self.claude.pos.x - g.pos.x, self.claude.pos.y - g.pos.y)
            if dist < TILE * 0.6:
                if g.eaten:
                    continue
                if self.power_mode and g.frightened:
                    g.eat_ghost()
                    self.ghosts_eaten_streak += 1
                    pts = 200 * (2 ** (self.ghosts_eaten_streak - 1))
                    self.score += pts
                    self.stats.ghosts_eaten += 1
                    self.particles.burst(g.pos, C_WHITE, 18)
                    if self.sound:
                        self.audio.play("eat_ghost")
                    self.message = f"+{pts} GHOST!"
                    self.message_timer = 1.0
                else:
                    self.lose_life()
                    return

        # dot eating
        ty, tx = self.claude.tile()
        if 0 <= ty < len(self.maze) and 0 <= tx < len(self.maze[0]):
            cell = self.maze[ty][tx]
            if cell == DOT:
                self.maze[ty][tx] = EMPTY
                self.score += 10
                self.dots_eaten += 1
                self.stats.dots_eaten += 1
                self.particles.burst(
                    Vec(self.claude.pos.x, self.claude.pos.y), C_YELLOW, 5)
                if self.sound:
                    self.audio.play("eat")
            elif cell == POWER:
                self.maze[ty][tx] = EMPTY
                self.score += 50
                self.dots_eaten += 1
                self.stats.power_tokens += 1
                self.power_mode = True
                self.power_timer = 7.0 * 60
                self.ghosts_eaten_streak = 0
                for g in self.ghosts:
                    if not g.in_house and not g.eaten:
                        g.frighten(400)
                self.particles.burst(
                    Vec(self.claude.pos.x, self.claude.pos.y), C_CYAN, 20)
                if self.sound:
                    self.audio.play("power")

        # power timer
        if self.power_mode:
            self.power_timer -= dt * 60
            if self.power_timer <= 0:
                self.power_mode = False
                for g in self.ghosts:
                    if not g.eaten and not g.in_house:
                        g.frightened = False
                        g.speed = 1.5

        self.particles.update(dt)
        self.check_win()

    # -- draw ---------------------------------------------------------------

    def draw_maze(self, offset_x: int, offset_y: int):
        for y, row in enumerate(self.maze):
            for x, cell in enumerate(row):
                px = x * TILE + offset_x
                py = y * TILE + offset_y
                if cell == WALL:
                    pygame.draw.rect(self.screen, C_BLUE,
                                     (px, py, TILE, TILE), border_radius=4)
                    pygame.draw.rect(self.screen, C_DARK_BLUE,
                                     (px, py, TILE, TILE), width=2, border_radius=4)
                elif cell == DOT:
                    pygame.draw.circle(self.screen, C_YELLOW,
                                       (px + TILE // 2, py + TILE // 2), 3)
                elif cell == POWER:
                    r = 6 + int(3 * math.sin(pygame.time.get_ticks() * 0.01))
                    pygame.draw.circle(self.screen, C_CYAN,
                                       (px + TILE // 2, py + TILE // 2), r)
                    pygame.draw.circle(self.screen, C_WHITE,
                                       (px + TILE // 2, py + TILE // 2), 2)
                elif cell == GHOST_DOOR:
                    pygame.draw.line(self.screen, C_WHITE, (px, py + TILE // 2),
                                     (px + TILE, py + TILE // 2), 2)

    def draw_ui(self):
        # top bar
        pygame.draw.rect(self.screen, C_BLACK, (0, 0, WIDTH, 40))
        score_s = self.font.render(f"SCORE: {self.score:06d}", True, C_WHITE)
        self.screen.blit(score_s, (10, 8))
        hi_s = self.font.render(f"HI: {self.highscore:06d}", True, C_YELLOW)
        self.screen.blit(hi_s, (WIDTH // 2 - hi_s.get_width() // 2, 8))
        lvl_s = self.font.render(f"LEVEL: {self.level}", True, C_CLAUDE_SPIRAL)
        self.screen.blit(lvl_s, (WIDTH - lvl_s.get_width() - 10, 8))

        # lives row
        ly = 42
        life_s = self.font.render("LIVES:", True, C_WHITE)
        self.screen.blit(life_s, (10, ly))
        for i in range(self.lives):
            draw_claude_icon(self.screen, (70 + i * 30, ly + 16), 20,
                             pygame.time.get_ticks() * 0.002, False)

        # tokens progress
        prog_s = self.font_small.render(
            f"Tokens: {self.dots_eaten}/{self.dots_total}", True, C_GRAY)
        self.screen.blit(prog_s, (WIDTH - prog_s.get_width() - 10, ly + 2))

        # power mode indicator
        if self.power_mode:
            pws = self.font.render("POWER MODE!", True, C_RED)
            self.screen.blit(pws, (10, 66))
            bar_w = int(200 * max(0, self.power_timer) / (7 * 60))
            pygame.draw.rect(self.screen, C_RED, (110, 70, bar_w, 8))

    def draw_message(self):
        if self.message and self.message_timer > 0:
            ms = self.font_big.render(self.message, True, C_YELLOW)
            r = ms.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 80))
            self.screen.blit(ms, r)

    def draw_title(self):
        self.screen.fill(C_BLACK)
        title = self.font_big.render(TITLE, True, C_CLAUDE_SPIRAL)
        self.screen.blit(title, title.get_rect(center=(WIDTH // 2, 120)))

        draw_claude_icon(self.screen, (WIDTH // 2, 210), 100,
                         pygame.time.get_ticks() * 0.002, True)

        menu = [
            "SPACE / ENTER  - START",
            "H              - HIGH SCORES",
            "S              - SETTINGS",
            "Q              - QUIT",
        ]
        for i, m in enumerate(menu):
            s = self.font.render(m, True, C_WHITE)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, 340 + i * 30)))

        hi = self.font.render(f"HIGH SCORE: {self.highscore:06d}", True, C_YELLOW)
        self.screen.blit(hi, hi.get_rect(center=(WIDTH // 2, 470)))

        sub = self.font_small.render("Claude Code icon • Tokens • Ghosts • Power Mode", True, C_GRAY)
        self.screen.blit(sub, sub.get_rect(center=(WIDTH // 2, 560)))

    def draw_pause(self):
        self.draw_ui_overlay()
        p = self.font_big.render("PAUSED", True, C_WHITE)
        self.screen.blit(p, p.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        h = self.font.render("P - resume   Q - menu", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 40)))

    def draw_ui_overlay(self):
        ov = pygame.Surface((WIDTH, HEIGHT))
        ov.set_alpha(120)
        ov.fill(C_BLACK)
        self.screen.blit(ov, (0, 0))

    def draw_game_over(self):
        self.draw_ui_overlay()
        lines = [
            ("GAME OVER", C_RED, 48),
            (f"Score: {self.score:06d}", C_WHITE, 28),
            (f"High Score: {self.highscore:06d}", C_YELLOW, 24),
            ("SPACE / ENTER - MENU", C_WHITE, 20),
            ("Q - QUIT", C_GRAY, 18),
        ]
        cy = HEIGHT // 2 - 80
        for text, col, size in lines:
            f = pygame.font.SysFont("monospace", size, bold=True)
            s = f.render(text, True, col)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, cy)))
            cy += size + 12

    def draw_win(self):
        self.draw_ui_overlay()
        lines = [
            ("YOU WIN!", C_CLAUDE_SPIRAL, 48),
            (f"Score: {self.score:06d}", C_WHITE, 28),
            (f"High Score: {self.highscore:06d}", C_YELLOW, 24),
            ("SPACE / ENTER - NEXT LEVEL", C_WHITE, 20),
            ("Q - QUIT", C_GRAY, 18),
        ]
        cy = HEIGHT // 2 - 80
        for text, col, size in lines:
            f = pygame.font.SysFont("monospace", size, bold=True)
            s = f.render(text, True, col)
            self.screen.blit(s, s.get_rect(center=(WIDTH // 2, cy)))
            cy += size + 12

    def draw_level_up(self):
        self.draw_ui_overlay()
        l = self.font_big.render(f"LEVEL {self.level}", True, C_CLAUDE_SPIRAL)
        self.screen.blit(l, l.get_rect(center=(WIDTH // 2, HEIGHT // 2 - 20)))
        h = self.font.render("SPACE / ENTER - CONTINUE", True, C_WHITE)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, HEIGHT // 2 + 30)))

    def draw_highscores(self):
        self.screen.fill(C_BLACK)
        t = self.font_big.render("HIGH SCORES", True, C_CLAUDE_SPIRAL)
        self.screen.blit(t, t.get_rect(center=(WIDTH // 2, 100)))
        rows = [
            ("Best Score", f"{self.stats.best_score:06d}"),
            ("Total Score", f"{self.stats.total_score:06d}"),
            ("Games Played", str(self.stats.games_played)),
            ("Dots Eaten", str(self.stats.dots_eaten)),
            ("Ghosts Eaten", str(self.stats.ghosts_eaten)),
            ("Power Tokens", str(self.stats.power_tokens)),
            ("Levels Reached", str(self.stats.levels_reached)),
        ]
        cy = 180
        for label, val in rows:
            ls = self.font.render(label, True, C_GRAY)
            vs = self.font.render(val, True, C_WHITE)
            self.screen.blit(ls, (WIDTH // 2 - 180, cy))
            self.screen.blit(vs, (WIDTH // 2 + 40, cy))
            cy += 35
        h = self.font_small.render("SPACE/ESC - BACK", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, 520)))

    def draw_settings(self):
        self.screen.fill(C_BLACK)
        t = self.font_big.render("SETTINGS", True, C_CLAUDE_SPIRAL)
        self.screen.blit(t, t.get_rect(center=(WIDTH // 2, 100)))

        diff = {"easy": "EASY", "normal": "NORMAL", "hard": "HARD"}[self.difficulty]
        rows = [
            ("DIFFICULTY", diff, "1 / 2 / 3"),
            ("SOUND", "ON" if self.sound else "OFF", "M - toggle"),
        ]
        cy = 200
        for label, val, hint in rows:
            ls = self.font.render(label, True, C_GRAY)
            vs = self.font.render(val, True, C_WHITE)
            hs = self.font_small.render(hint, True, C_GRAY)
            self.screen.blit(ls, (WIDTH // 2 - 220, cy))
            self.screen.blit(vs, (WIDTH // 2 - 20, cy))
            self.screen.blit(hs, (WIDTH // 2 + 120, cy))
            cy += 45

        h = self.font_small.render("ESC - BACK", True, C_GRAY)
        self.screen.blit(h, h.get_rect(center=(WIDTH // 2, 520)))

    def draw(self):
        self.screen.fill(C_BLACK)

        offset_x = 0
        offset_y = 50

        if self.state == "TITLE":
            self.draw_title()
        elif self.state == "HIGHSCORES":
            self.draw_highscores()
        elif self.state == "SETTINGS":
            self.draw_settings()
        else:
            self.draw_maze(offset_x, offset_y)
            self.claude.draw(self.screen, offset_x, offset_y)
            for g in self.ghosts:
                g.draw(self.screen, offset_x, offset_y)
            self.particles.draw(self.screen)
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

    # -- main loop ----------------------------------------------------------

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