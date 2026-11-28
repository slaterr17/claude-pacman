# Claude-Pacman 🎮

Terminal-based Pac-Man clone featuring **Claude Code** as the main character and **tokens** instead of pellets.

## Features

- 🎯 **Claude Code** (`🅒`) replaces Pac-Man
- 💎 **Tokens** (`◆` `◇`) replace pellets/power pellets
- 👻 **Ghosts** with unique colors and AI (Blinky, Pinky, Inky, Clyde)
- ⚡ **Power mode** - eat power tokens to chase ghosts
- 🎮 Classic Pac-Man gameplay in your terminal
- 🏆 Score tracking, lives, level progression

## Controls

| Key | Action |
|-----|--------|
| `W` / `↑` | Move Up |
| `S` / `↓` | Move Down |
| `A` / `←` | Move Left |
| `D` / `→` | Move Right |
| `P` | Pause/Resume |
| `Q` | Quit |

## Requirements

- Python 3.6+
- Terminal with curses support (Linux/macOS/WSL)

## Installation & Play

```bash
git clone https://github.com/yourusername/claude-pacman.git
cd claude-pacman
python3 pacman.py
```

## Gameplay

1. Navigate the maze collecting all tokens
2. Eat power tokens (`◇`) to enter **Power Mode** - ghosts turn frightened and can be eaten for bonus points
3. Avoid ghosts unless in Power Mode
4. Collect all tokens to win!
5. You have 3 lives - lose them all and it's game over

## Screenshots

```
Score: 1250    Level: 1    Lives: ♥♥♥    Tokens: 45/180

####################
#◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆#
#◇###◆###◆###◆###◇#
#◆###◆###◆###◆###◆#
#◆###◆###◆###◆###◆#
#◆###◆###◆###◆###◆#
#◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆◆#
#◆###◆#####◆###◆###◆#
#◆###◆#####◆###◆###◆#
#◆◆◆◆◆###◆###◆◆◆◆◆#
#####◆###◆###◆#####
#####◆###◆###◆#####
#####◆###◆###◆#####
#####◆       ◆#####
#####◆ ###-### ◆#####
#####◆ ###-### ◆#####
#####◆ ###-### ◆#####
#####◆       ◆#####
#####◆ ###-### ◆#####
#####◆ ###-### ◆#####
#####◆ ###-### ◆#####
####################

WASD/Arrows to move | P to pause | Q to quit
```

## Project Structure

```
claude-pacman/
├── pacman.py    # Main game file
├── README.md    # This file
└── LICENSE      # MIT License
```

## License

MIT License - feel free to modify and share!

---

Made with 💚 for terminal game enthusiasts