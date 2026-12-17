"""Reconstruct a standard chess game from stable, oriented board snapshots."""

import re

import chess


def _placement(cells: str) -> str:
    if not isinstance(cells, str) or not re.fullmatch(r"[PNBRQKpnbrqk.]{64}", cells):
        raise ValueError("Could not read all 64 squares.")
    ranks = "/".join(cells[i : i + 8] for i in range(0, 64, 8))
    return re.sub(r"\.+", lambda match: str(len(match[0])), ranks)


def _follow(board: chess.Board, target: chess.Board, plies: int) -> bool:
    """Leave a matching move sequence on this private copy, or undo all trials."""
    if plies == 0:
        return board.occupied_co == target.occupied_co and board.board_fen() == target.board_fen()

    # Each side moves at most once. Its origin must lose that side's piece,
    # including when the opponent immediately captures the moving piece.
    origins = board.occupied_co[board.turn] & ~target.occupied_co[board.turn]
    for move in board.generate_legal_moves(from_mask=origins):
        board.push(move)
        if _follow(board, target, plies - 1):
            return True
        board.pop()
    return False


def _match(
    source: chess.Board, target: chess.Board, turn: bool | None
) -> chess.Board | None:
    same_turn = turn is None or turn == source.turn
    if same_turn and source.board_fen() == target.board_fen():
        return source
    trial = source.copy()
    if turn != source.turn and _follow(trial, target, 1):
        return trial
    if same_turn and _follow(trial, target, 2):
        return trial
    return None


class PositionTracker:
    """A failed update never changes the last verified position."""

    def __init__(self) -> None:
        self.board: chess.Board | None = None

    def reset(self) -> None:
        self.board = None

    def set_fen(self, fen: str) -> chess.Board:
        """Accept standard full FEN or omit both move counters."""
        if not isinstance(fen, str) or len(fen.split()) not in (4, 6):
            raise ValueError(
                "FEN requires piece placement, the side to move, castling rights "
                "and the en passant target square."
            )
        try:
            board = chess.Board(fen)
        except ValueError as exc:
            raise ValueError("Invalid FEN format. Check each field.") from exc
        if not board.is_valid():
            raise ValueError(
                "Invalid FEN position. Check the pieces, side to move and castling rights."
            )
        self.board = board
        return board

    def update(self, cells: str, turn: bool | None = None) -> chess.Board:
        """Read a8..h1. An explicit side permits resync after a gap in history."""
        if turn is not None and not isinstance(turn, bool):
            raise ValueError("Select White or Black as the side to move.")

        target = chess.Board(f"{_placement(cells)} w - - 0 1")
        if self.board is not None:
            match = _match(self.board, target, turn)
            if match is not None:
                self.board = match
                return match

        if self.board is None or turn is not None:
            # Recover early moves even when capture started after the first frame.
            opening = _match(chess.Board(), target, turn)
            if opening is not None:
                self.board = opening
                return opening

        valid_turns = []
        for color in (chess.WHITE, chess.BLACK):
            target.turn = color
            if target.is_valid():
                valid_turns.append(color)
        if not valid_turns:
            raise ValueError("Invalid position. Check the detected pieces and board orientation.")
        if turn is None:
            if self.board is not None:
                raise ValueError("Lost track of the moves. Check the board and select the side to move.")
            if len(valid_turns) != 1:
                raise ValueError("Select White or Black as the side to move.")
            turn = valid_turns[0]
        if turn not in valid_turns:
            raise ValueError("Wrong side to move. Select the side whose king is in check.")

        # A snapshot does not show whether a king or rook moved earlier, or
        # whether a pawn just advanced two squares. FEN can supply these rights.
        target.turn = turn
        if target.board_fen() == chess.STARTING_BOARD_FEN:
            target.castling_rights = chess.BB_CORNERS
        self.board = target
        return target
