# Chess Overlay for Windows

Chess Overlay reads a 2D chessboard on your screen and uses Stockfish 19 to suggest up to three moves. Click through the arrows to move pieces yourself. Use the overlay for practice, game review, or games where engine assistance is allowed.

## Quick start

1. Double-click [Start.cmd](Start.cmd) in the project folder. The first launch requires an internet connection and 64-bit Python 3.12 with the `py` launcher. If Python Install Manager is available, the script can install Python 3.12 for you.
2. Click **Practice** to try the built-in board. Click a piece, then its destination. You can play both sides, use **Undo move** to take back a move, or click **Restart** to start over.
3. To analyze a board in another window, close the practice board and make sure all 64 squares are visible. Click **Find board**. The overlay searches all monitors and selects the largest board it finds.
4. To choose a different board, click **Select area** and drag from one corner of the playing area to the opposite corner. Leave out the frame and any labels outside the grid. Press **Esc** or right-click to cancel.

Repeat the search if you move or resize an external board. **Pause** stops screen capture and hides the arrows. Click **Resume** to continue.

## Check the board preview

Compare the preview with the board on your screen. For a new piece set, start with all 32 pieces on their original squares. The overlay will try to recognize the orientation and learn the pieces automatically.

If the preview is upside down, click **White at bottom** or **Black at bottom** to flip it. If the pieces still look wrong, return them to the starting position and click **Calibrate pieces**. The overlay saves one custom piece set and keeps the built-in set available.

For best results, use a flat, high-contrast board measuring at least 320 × 320 pixels. The minimum size is 128 × 128 pixels. Animations, covered squares, thick grid lines, and low contrast can interfere with recognition. The overlay hides suggestions when it cannot read the board reliably and waits for two matching frames before starting analysis.

## Set the side to move

From the starting position, the overlay tracks legal moves, including castling, pawn promotion, and en passant. It can recover up to two half-moves between frames.

If you start in the middle of a game or the overlay misses several moves, select **White** or **Black** under **To move**. The overlay then tracks turns automatically.

A single image usually cannot establish castling rights or an en passant target. When the history is unknown, the overlay assumes neither is available. Click **FEN** to enter the exact position using Forsyth–Edwards Notation. If a board is selected, the piece placement must match the preview. You can also use **FEN** before selecting a board to analyze a position in the panel alone.

## Read the suggestions

The green arrow shows Stockfish’s top move. Blue and yellow show the alternatives. Set **Arrows** to **Best only**, **Top 3**, or **Off**. The panel still lists moves when arrows are off. **Analysis** sets the time Stockfish spends on each position to 0.3, 1, or 3 seconds.

Scores are shown from the perspective of the side to move.

| Score | Meaning |
| --- | --- |
| `+0.40` | The side to move has a slight advantage. |
| `M+1` | The side to move can deliver checkmate in one move. |
| `M-2` | The opponent can force checkmate in two moves. |

## Privacy and local files

**Find board** scans entire monitors only when you request a search. After selection, the overlay captures just the board area about five times per second. It processes frames in memory without saving or uploading screenshots. If Windows cannot exclude the arrows from capture, the overlay displays suggestions in the panel only.

The installer creates a Python environment in `.venv` and verifies the SHA-256 checksum of the [Stockfish 19 archive for Windows x64](https://github.com/official-stockfish/Stockfish/releases/tag/sf_19). It can reuse a matching `stockfish-windows-x86-64-universal.zip` from your Downloads folder. The engine, its license, and the saved piece templates stay in `.local`. Git ignores both folders. Analysis works offline after setup.

## Run from PowerShell

From the project directory, run the installer once, then start the overlay.

```powershell
py -3.12 install.py
.\.venv\Scripts\python.exe -m chess_overlay
```

The standard tests run without capturing your desktop.

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
```

For the end-to-end test, leave the Windows desktop unlocked. The test opens the practice board, reads it from the screen, and plays a short game.

```powershell
.\.venv\Scripts\python.exe -m tests.live_overlay
```

The overlay uses [python-chess](https://github.com/niklasf/python-chess) for chess rules, UCI communication, and SVG pieces. PySide6 provides the interface. MSS, NumPy, and OpenCV handle screen capture and image processing.
