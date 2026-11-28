#!/usr/bin/env python3
"""
Claude-Pacman: Terminal Pac-Man clone with Claude Code icon and tokens.
Run with: python3 pacman.py
"""

import curses
import random
import time
import sys
from dataclasses import dataclass
from typing import List, Tuple, Optional
from enum import Enum


class Direction(Enum):
    UP = (-1, 0)
    DOWN = (1, 0)
    LEFT = (0, -1)
    RIGHT = (0, 1)
    NONE = (0, 0)


@dataclass
class Position:
    y: int
    x: int

    def __add__(self, other: Direction) -> 'Position':
        dy, dx = other.value
        return Position(self.y + dy, self.x + dx)

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, Position):
            return False
        return self.y == other.y and self.x == other.x

    def __hash__(self) -> int:
        return hash((self.y, self.x))


class GameObject:
    WALL = '█'
    TOKEN = '◆'
    POWER_TOKEN = '◇'
    EMPTY = ' '
    CLAUDE = 'C'
    GHOST = 'G'
    GHOST_FRIGHTENED = 'F'
    GHOST_EYES = 'E'


# Maze layout (1 = wall, 0 = path, 2 = token, 3 = power token)
MAZE = [
    "####################",
    "#◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆#",
    "#◇###◆###◆###◆###◇#",
    "#◆###◆###◆###◆###◆#",
    "#◆###◆###◆###◆###◆#",
    "#◆###◆###◆###◆###◆#",
    "#◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆#",
    "#◆###◆#####◆###◆###◆#",
    "#◆###◆#####◆###◆###◆#",
    "#◆◆◆◆◆###◆###◆◆◆◆◆#",
    "#####◆###◆###◆#####",
    "#####◆###◆###◆#####",
    "#####◆###◆###◆#####",
    "#####◆       ◆#####",
    "#####◆ ###-### ◆#####",
    "#####◆ ###-### ◆#####",
    "#####◆ ###-### ◆#####",
    "#####◆       ◆#####",
    "#####◆ ###-### ◆#####",
    "#####◆ ###-### ◆#####",
    "#####◆ ###-### ◆#####",
    "####################",
]

# Convert to mutable grid
MAZE_HEIGHT = len(MAZE)
MAZE_WIDTH = len(MAZE[0])

GHOST_START_POSITIONS = [
    Position(10, 9),
    Position(10, 10),
    Position(11, 9),
    Position(11, 10),
]

CLAUDE_START = Position(20, 10)


class Ghost:
    def __init__(self, pos: Position, color_pair: int, name: str):
        self.pos = pos
        self.start_pos = pos
        self.color_pair = color_pair
        self.name = name
        self.direction = Direction.NONE
        self.frightened = False
        self.frightened_timer = 0
        self.dead = False
        self.speed_counter = 0
        self.speed = 2  # Move every 2 frames

    def update(self, maze: List[List[str]], claude_pos: Position):
        self.speed_counter += 1
        if self.speed_counter < self.speed:
            return
        self.speed_counter = 0

        if self.frightened:
            self.frightened_timer -= 1
            if self.frightened_timer <= 0:
                self.frightened = False
                self.speed = 2

        if self.dead:
            # Return to ghost house
            if self.pos == self.start_pos:
                self.dead = False
                self.frightened = False
                self.speed = 2
            else:
                self.move_towards(maze, self.start_pos)
            return

        # Simple AI: sometimes chase, sometimes random
        if random.random() < 0.7:
            self.move_towards(maze, claude_pos)
        else:
            self.random_move(maze)

    def move_towards(self, maze: List[List[str]], target: Position):
        dy = target.y - self.pos.y
        dx = target.x - self.pos.x

        preferred = []
        if abs(dy) > abs(dx):
            preferred.append(Direction.DOWN if dy > 0 else Direction.UP)
            preferred.append(Direction.RIGHT if dx > 0 else Direction.LEFT)
        else:
            preferred.append(Direction.RIGHT if dx > 0 else Direction.LEFT)
            preferred.append(Direction.DOWN if dy > 0 else Direction.UP)

        for d in preferred:
            new_pos = self.pos + d
            if self.can_move(maze, new_pos):
                self.direction = d
                self.pos = new_pos
                return

        # Fallback: any valid move
        for d in Direction:
            if d == Direction.NONE:
                continue
            new_pos = self.pos + d
            if self.can_move(maze, new_pos):
                self.direction = d
                self.pos = new_pos
                return

    def random_move(self, maze: List[List[str]]):
        directions = [Direction.UP, Direction.DOWN, Direction.LEFT, Direction.RIGHT]
        random.shuffle(directions)
        for d in directions:
            new_pos = self.pos + d
            if self.can_move(maze, new_pos):
                self.direction = d
                self.pos = new_pos
                return

    def can_move(self, maze: List[List[str]], pos: Position) -> bool:
        if pos.y < 0 or pos.y >= len(maze) or pos.x < 0 or pos.x >= len(maze[0]):
            return False
        return maze[pos.y][pos.x] != GameObject.WALL

    def frighten(self):
        if not self.dead:
            self.frightened = True
            self.frightened_timer = 50
            self.speed = 3

    def kill(self):
        self.dead = True
        self.frightened = False
        self.speed = 4


class Game:
    def __init__(self, stdscr):
        self.stdscr = stdscr
        self.height, self.width = stdscr.getmaxyx()
        self.maze = [list(row) for row in MAZE]
        self.claude_pos = CLAUDE_START
        self.claude_direction = Direction.NONE
        self.next_direction = Direction.NONE
        self.score = 0
        self.lives = 3
        self.level = 1
        self.tokens_total = 0
        self.tokens_eaten = 0
        self.power_mode = False
        self.power_timer = 0
        self.game_over = False
        self.won = False
        self.paused = False

        self.ghosts = [
            Ghost(GHOST_START_POSITIONS[0], 1, "Blinky"),
            Ghost(GHOST_START_POSITIONS[1], 2, "Pinky"),
            Ghost(GHOST_START_POSITIONS[2], 3, "Inky"),
            Ghost(GHOST_START_POSITIONS[3], 4, "Clyde"),
        ]

        self.init_colors()
        self.count_tokens()
        self.setup_maze()

    def init_colors(self):
        curses.start_color()
        curses.use_default_colors()
        curses.init_pair(1, curses.COLOR_RED, -1)      # Blinky
        curses.init_pair(2, curses.COLOR_MAGENTA, -1)  # Pinky
        curses.init_pair(3, curses.COLOR_CYAN, -1)     # Inky
        curses.init_pair(4, curses.COLOR_YELLOW, -1)   # Clyde
        curses.init_pair(5, curses.COLOR_GREEN, -1)    # Claude
        curses.init_pair(6, curses.COLOR_BLUE, -1)     # Walls
        curses.init_pair(7, curses.COLOR_WHITE, -1)    # Tokens
        curses.init_pair(8, curses.COLOR_RED, -1)      # Frightened ghost
        curses.init_pair(9, curses.COLOR_WHITE, -1)    # Ghost eyes

    def count_tokens(self):
        self.tokens_total = sum(row.count(GameObject.TOKEN) + row.count(GameObject.POWER_TOKEN) for row in self.maze)
        self.tokens_eaten = 0

    def setup_maze(self):
        # Place Claude
        self.maze[self.claude_pos.y][self.claude_pos.x] = GameObject.EMPTY

        # Reset ghosts
        for i, ghost in enumerate(self.ghosts):
            ghost.pos = GHOST_START_POSITIONS[i]
            ghost.start_pos = GHOST_START_POSITIONS[i]
            ghost.dead = False
            ghost.frightened = False
            ghost.speed = 2

    def can_move(self, pos: Position) -> bool:
        if pos.y < 0 or pos.y >= MAZE_HEIGHT or pos.x < 0 or pos.x >= MAZE_WIDTH:
            return False
        return self.maze[pos.y][pos.x] != GameObject.WALL

    def handle_input(self, key: int):
        if key == curses.KEY_UP or key == ord('w') or key == ord('W'):
            self.next_direction = Direction.UP
        elif key == curses.KEY_DOWN or key == ord('s') or key == ord('S'):
            self.next_direction = Direction.DOWN
        elif key == curses.KEY_LEFT or key == ord('a') or key == ord('A'):
            self.next_direction = Direction.LEFT
        elif key == curses.KEY_RIGHT or key == ord('d') or key == ord('D'):
            self.next_direction = Direction.RIGHT
        elif key == ord('p') or key == ord('P'):
            self.paused = not self.paused
        elif key == ord('q') or key == ord('Q'):
            self.game_over = True

    def update_claude(self):
        # Try to change direction
        new_pos = self.claude_pos + self.next_direction
        if self.can_move(new_pos):
            self.claude_direction = self.next_direction
            self.next_direction = Direction.NONE

        # Move in current direction
        new_pos = self.claude_pos + self.claude_direction
        if self.can_move(new_pos):
            self.claude_pos = new_pos
            self.check_token()
        elif self.claude_direction != Direction.NONE:
            # Hit wall, stop
            self.claude_direction = Direction.NONE

        # Wrap around horizontally (tunnel)
        if self.claude_pos.x < 0:
            self.claude_pos.x = MAZE_WIDTH - 1
        elif self.claude_pos.x >= MAZE_WIDTH:
            self.claude_pos.x = 0

    def check_token(self):
        cell = self.maze[self.claude_pos.y][self.claude_pos.x]
        if cell == GameObject.TOKEN:
            self.maze[self.claude_pos.y][self.claude_pos.x] = GameObject.EMPTY
            self.score += 10
            self.tokens_eaten += 1
        elif cell == GameObject.POWER_TOKEN:
            self.maze[self.claude_pos.y][self.claude_pos.x] = GameObject.EMPTY
            self.score += 50
            self.tokens_eaten += 1
            self.activate_power_mode()

    def activate_power_mode(self):
        self.power_mode = True
        self.power_timer = 60
        for ghost in self.ghosts:
            ghost.frighten()

    def update_ghosts(self):
        for ghost in self.ghosts:
            ghost.update(self.maze, self.claude_pos)

            # Check collision with Claude
            if ghost.pos == self.claude_pos:
                if ghost.frightened:
                    ghost.kill()
                    self.score += 200
                elif not ghost.dead:
                    self.lose_life()

        if self.power_mode:
            self.power_timer -= 1
            if self.power_timer <= 0:
                self.power_mode = False
                for ghost in self.ghosts:
                    if not ghost.dead:
                        ghost.frightened = False
                        ghost.speed = 2

    def lose_life(self):
        self.lives -= 1
        if self.lives <= 0:
            self.game_over = True
        else:
            # Reset positions
            self.claude_pos = CLAUDE_START
            self.claude_direction = Direction.NONE
            self.next_direction = Direction.NONE
            for i, ghost in enumerate(self.ghosts):
                ghost.pos = GHOST_START_POSITIONS[i]
                ghost.dead = False
                ghost.frightened = False
                ghost.speed = 2

    def check_win(self):
        if self.tokens_eaten >= self.tokens_total:
            self.won = True
            self.game_over = True

    def draw(self):
        self.stdscr.clear()

        # Calculate offset to center maze
        offset_y = max(0, (self.height - MAZE_HEIGHT - 4) // 2)
        offset_x = max(0, (self.width - MAZE_WIDTH) // 2)

        # Draw UI
        ui_y = offset_y - 3
        if ui_y >= 0:
            self.stdscr.addstr(ui_y, offset_x, f"Score: {self.score}", curses.A_BOLD)
            self.stdscr.addstr(ui_y, offset_x + 20, f"Level: {self.level}", curses.A_BOLD)
            self.stdscr.addstr(ui_y, offset_x + 35, f"Lives: {'♥' * self.lives}", curses.A_BOLD)
            self.stdscr.addstr(ui_y, offset_x + 55, f"Tokens: {self.tokens_eaten}/{self.tokens_total}")

        # Draw maze
        for y, row in enumerate(self.maze):
            draw_y = offset_y + y
            if draw_y >= self.height:
                break
            for x, cell in enumerate(row):
                draw_x = offset_x + x
                if draw_x >= self.width:
                    break

                if cell == GameObject.WALL:
                    self.stdscr.addstr(draw_y, draw_x, cell, curses.color_pair(6))
                elif cell == GameObject.TOKEN:
                    self.stdscr.addstr(draw_y, draw_x, cell, curses.color_pair(7))
                elif cell == GameObject.POWER_TOKEN:
                    self.stdscr.addstr(draw_y, draw_x, cell, curses.color_pair(7) | curses.A_BOLD | curses.A_BLINK)

        # Draw ghosts
        for ghost in self.ghosts:
            draw_y = offset_y + ghost.pos.y
            draw_x = offset_x + ghost.pos.x
            if 0 <= draw_y < self.height and 0 <= draw_x < self.width:
                if ghost.dead:
                    char = GameObject.GHOST_EYES
                    attr = curses.color_pair(9)
                elif ghost.frightened:
                    char = GameObject.GHOST_FRIGHTENED
                    attr = curses.color_pair(8) | curses.A_BOLD
                else:
                    char = GameObject.GHOST
                    attr = curses.color_pair(ghost.color_pair)
                self.stdscr.addstr(draw_y, draw_x, char, attr)

        # Draw Claude
        draw_y = offset_y + self.claude_pos.y
        draw_x = offset_x + self.claude_pos.x
        if 0 <= draw_y < self.height and 0 <= draw_x < self.width:
            # Animate Claude (mouth open/closed)
            frame = int(time.time() * 4) % 2
            claude_char = '🅒' if frame == 0 else 'C'
            self.stdscr.addstr(draw_y, draw_x, claude_char, curses.color_pair(5) | curses.A_BOLD)

        # Draw status messages
        msg_y = offset_y + MAZE_HEIGHT + 1
        if self.paused:
            self.stdscr.addstr(msg_y, offset_x, "PAUSED - Press P to resume", curses.A_BOLD | curses.A_BLINK)
        elif self.power_mode:
            self.stdscr.addstr(msg_y, offset_x, f"POWER MODE! Time: {self.power_timer}", curses.color_pair(1) | curses.A_BOLD)
        else:
            self.stdscr.addstr(msg_y, offset_x, "WASD/Arrows to move | P to pause | Q to quit")

        if self.won:
            self.stdscr.addstr(msg_y + 1, offset_x, "YOU WIN! All tokens collected!", curses.color_pair(5) | curses.A_BOLD)
        elif self.game_over:
            self.stdscr.addstr(msg_y + 1, offset_x, "GAME OVER! Press Q to quit", curses.color_pair(1) | curses.A_BOLD)

        self.stdscr.refresh()

    def run(self):
        self.stdscr.nodelay(True)
        self.stdscr.keypad(True)
        curses.curs_set(0)

        last_time = time.time()
        frame_time = 1 / 15  # 15 FPS

        while not self.game_over:
            current_time = time.time()
            dt = current_time - last_time

            if dt >= frame_time:
                last_time = current_time

                # Handle input
                try:
                    key = self.stdscr.getch()
                    if key != -1:
                        self.handle_input(key)
                except:
                    pass

                if not self.paused:
                    self.update_claude()
                    self.update_ghosts()
                    self.check_win()

                self.draw()

        # Wait for quit
        self.stdscr.nodelay(False)
        while True:
            key = self.stdscr.getch()
            if key == ord('q') or key == ord('Q'):
                break


def main(stdscr):
    game = Game(stdscr)
    game.run()


if __name__ == "__main__":
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)