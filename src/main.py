import io
import math
import chess
import chess.pgn
import requests
from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView
from kivy.graphics import Color, Rectangle

PIECE_LABELS = {
    chess.PAWN: "P",
    chess.KNIGHT: "N",
    chess.BISHOP: "B",
    chess.ROOK: "R",
    chess.QUEEN: "Q",
    chess.KING: "K",
}

VALS = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 330,
    chess.ROOK: 500,
    chess.QUEEN: 900,
    chess.KING: 0,
}


def eval_board(board: chess.Board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn == chess.WHITE else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    score = 0
    for sq, piece in board.piece_map().items():
        v = VALS[piece.piece_type]
        score += v if piece.color == chess.WHITE else -v
    return score


def find_best_move(board: chess.Board):
    legals = list(board.legal_moves)
    if not legals:
        return None, eval_board(board)

    maximizing = board.turn == chess.WHITE
    best_move = legals[0]
    best_score = -10**9 if maximizing else 10**9

    # Order captures first for faster evaluation
    legals.sort(key=lambda m: 1 if board.is_capture(m) else 0, reverse=True)

    for move in legals:
        board.push(move)
        sc = eval_board(board)
        board.pop()
        if maximizing:
            if sc > best_score:
                best_score = sc
                best_move = move
        else:
            if sc < best_score:
                best_score = sc
                best_move = move

    return best_move, best_score


def cp_to_win_pct(cp: int) -> float:
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * cp)) - 1.0)


def classify_diff(win_before: float, win_after: float) -> str:
    loss = win_before - win_after
    if loss <= 1.5:
        return "★ Best"
    if loss <= 4.0:
        return "✓ Excellent"
    if loss <= 8.0:
        return "○ Good"
    if loss <= 15.0:
        return "?! Inaccuracy"
    if loss <= 28.0:
        return "? Mistake"
    return "?? Blunder"


class ColoredBox(BoxLayout):
    def __init__(self, rgba, **kwargs):
        super().__init__(**kwargs)
        with self.canvas.before:
            self._color = Color(*rgba)
            self._rect = Rectangle(pos=self.pos, size=self.size)
        self.bind(pos=self._sync, size=self._sync)

    def set_rgba(self, rgba):
        self._color.rgba = rgba

    def _sync(self, *_):
        self._rect.pos = self.pos
        self._rect.size = self.size


class ChessComStyleApp(App):
    def build(self):
        self.board = chess.Board()
        self.positions = [self.board.copy()]
        self.move_notes = ["Start position"]
        self.view_idx = 0
        self.selected_sq = None
        self.suggested_move = None
        self.flipped = False
        self.white_name = "White"
        self.black_name = "Black"

        root = ColoredBox((0.192, 0.180, 0.169, 1), orientation="vertical", padding=8, spacing=6)

        # Header
        header = ColoredBox((0.149, 0.141, 0.129, 1), size_hint_y=None, height=42, padding=[10, 4], spacing=8)
        title_lbl = Label(text="[b][color=81b64c]CHESS.COM[/color] REVIEW[/b]", markup=True, halign="left", valign="middle")
        title_lbl.bind(size=title_lbl.setter("text_size"))
        self.turn_lbl = Label(text="Turn: White", size_hint_x=0.38, halign="right", valign="middle")
        self.turn_lbl.bind(size=self.turn_lbl.setter("text_size"))
        header.add_widget(title_lbl)
        header.add_widget(self.turn_lbl)
        root.add_widget(header)

        # Chess.com fetch bar
        cc_bar = ColoredBox((0.149, 0.141, 0.129, 1), size_hint_y=None, height=42, padding=4, spacing=6)
        self.user_input = TextInput(
            hint_text="Chess.com username",
            multiline=False,
            background_color=(0.235, 0.224, 0.204, 1),
            foreground_color=(1, 1, 1, 1),
            hint_text_color=(0.7, 0.7, 0.7, 1),
        )
        fetch_btn = Button(
            text="Fetch",
            size_hint_x=0.28,
            background_normal="",
            background_color=(0.506, 0.714, 0.298, 1),
        )
        fetch_btn.bind(on_press=self.fetch_chesscom)
        cc_bar.add_widget(self.user_input)
        cc_bar.add_widget(fetch_btn)
        root.add_widget(cc_bar)

        # Top player bar
        self.top_bar = ColoredBox((0.149, 0.141, 0.129, 1), size_hint_y=None, height=30, padding=[8, 2])
        self.top_lbl = Label(text="Black", halign="left", valign="middle")
        self.top_lbl.bind(size=self.top_lbl.setter("text_size"))
        self.eval_lbl = Label(text="Eval: +0.00", size_hint_x=0.45, halign="right", valign="middle")
        self.eval_lbl.bind(size=self.eval_lbl.setter("text_size"))
        self.top_bar.add_widget(self.top_lbl)
        self.top_bar.add_widget(self.eval_lbl)
        root.add_widget(self.top_bar)

        # Board + Eval indicator
        board_row = BoxLayout(size_hint_y=None, height=336, spacing=6)
        self.eval_meter = ColoredBox((0.5, 0.5, 0.5, 1), size_hint_x=None, width=14)
        self.grid = GridLayout(cols=8, rows=8)
        self.squares = {}
        self.build_squares()
        board_row.add_widget(self.eval_meter)
        board_row.add_widget(self.grid)
        root.add_widget(board_row)

        # Bottom player bar
        self.bot_bar = ColoredBox((0.149, 0.141, 0.129, 1), size_hint_y=None, height=30, padding=[8, 2])
        self.bot_lbl = Label(text="White", halign="left", valign="middle")
        self.bot_lbl.bind(size=self.bot_lbl.setter("text_size"))
        self.status_lbl = Label(text="Instant Review Ready", size_hint_x=0.65, halign="right", valign="middle")
        self.status_lbl.bind(size=self.status_lbl.setter("text_size"))
        self.bot_bar.add_widget(self.bot_lbl)
        self.bot_bar.add_widget(self.status_lbl)
        root.add_widget(self.bot_bar)

        # Action buttons: Best Move, Flip, Reset
        act_row = BoxLayout(size_hint_y=None, height=40, spacing=6)
        best_btn = Button(
            text="Best Move",
            background_normal="",
            background_color=(0.506, 0.714, 0.298, 1),
        )
        best_btn.bind(on_press=self.play_best_move)

        flip_btn = Button(
            text="Flip",
            background_normal="",
            background_color=(0.235, 0.224, 0.204, 1),
        )
        flip_btn.bind(on_press=self.flip_board)

        reset_btn = Button(
            text="Reset",
            background_normal="",
            background_color=(0.235, 0.224, 0.204, 1),
        )
        reset_btn.bind(on_press=self.reset_game)

        act_row.add_widget(best_btn)
        act_row.add_widget(flip_btn)
        act_row.add_widget(reset_btn)
        root.add_widget(act_row)

        # Prev / Next navigation
        nav_row = BoxLayout(size_hint_y=None, height=38, spacing=6)
        prev_btn = Button(text="< Prev", background_normal="", background_color=(0.235, 0.224, 0.204, 1))
        prev_btn.bind(on_press=lambda _: self.step(-1))
        next_btn = Button(text="Next >", background_normal="", background_color=(0.235, 0.224, 0.204, 1))
        next_btn.bind(on_press=lambda _: self.step(1))
        nav_row.add_widget(prev_btn)
        nav_row.add_widget(next_btn)
        root.add_widget(nav_row)

        # Move analysis log
        log_box = ColoredBox((0.114, 0.106, 0.094, 1), padding=6)
        scroll = ScrollView()
        self.log_lbl = Label(
            text="Free board ready. Make moves or tap Best Move.",
            size_hint_y=None,
            halign="left",
            valign="top",
        )
        self.log_lbl.bind(texture_size=self.log_lbl.setter("size"))
        scroll.add_widget(self.log_lbl)
        log_box.add_widget(scroll)
        root.add_widget(log_box)

        self.refresh_ui()
        return root

    def build_squares(self):
        self.grid.clear_widgets()
        self.squares.clear()
        for r in range(8):
            for c in range(8):
                btn = Button(text="", background_normal="", font_size="20sp", bold=True)
                btn.bind(on_press=self.on_square_click)
                self.squares[(r, c)] = btn
                self.grid.add_widget(btn)

    def visual_to_chess_sq(self, r: int, c: int) -> int:
        if not self.flipped:
            return chess.square(c, 7 - r)
        return chess.square(7 - c, r)

    def on_square_click(self, btn):
        coords = next((k for k, v in self.squares.items() if v is btn), None)
        if coords is None:
            return
        sq = self.visual_to_chess_sq(*coords)
        cur = self.positions[self.view_idx].copy()

        if self.selected_sq is None:
            piece = cur.piece_at(sq)
            if piece and piece.color == cur.turn:
                self.selected_sq = sq
                self.refresh_ui()
            return

        if self.selected_sq == sq:
            self.selected_sq = None
            self.refresh_ui()
            return

        move = chess.Move(self.selected_sq, sq)
        promo = chess.Move(self.selected_sq, sq, promotion=chess.QUEEN)
        if promo in cur.legal_moves:
            move = promo

        if move in cur.legal_moves:
            self.push_analyzed_move(cur, move)
        self.selected_sq = None
        self.refresh_ui()

    def play_best_move(self, _):
        cur = self.positions[self.view_idx].copy()
        move, _ = find_best_move(cur)
        if move is None:
            self.status_lbl.text = "Game over"
            return
        self.suggested_move = move
        self.push_analyzed_move(cur, move, tag_override="★ Best Move")
        self.selected_sq = None
        self.refresh_ui()

    def push_analyzed_move(self, cur: chess.Board, move: chess.Move, tag_override=None):
        _, best_cp_before = find_best_move(cur)
        side_is_white = cur.turn == chess.WHITE
        win_before = cp_to_win_pct(best_cp_before if side_is_white else -best_cp_before)

        san = cur.san(move)
        cur.push(move)

        _, best_cp_after = find_best_move(cur)
        win_after = cp_to_win_pct(best_cp_after if side_is_white else -best_cp_after)
        verdict = tag_override or classify_diff(win_before, win_after)

        # Trim future if branched from earlier move
        self.positions = self.positions[: self.view_idx + 1]
        self.move_notes = self.move_notes[: self.view_idx + 1]

        self.positions.append(cur.copy())
        move_num = len(self.positions) - 1
        self.move_notes.append(f"{move_num}. {san} -> {verdict}")
        self.view_idx = len(self.positions) - 1
        self.status_lbl.text = f"{san}: {verdict}"

    def step(self, delta: int):
        new_idx = self.view_idx + delta
        if 0 <= new_idx < len(self.positions):
            self.view_idx = new_idx
            self.selected_sq = None
            self.refresh_ui()

    def flip_board(self, _):
        self.flipped = not self.flipped
        self.refresh_ui()

    def reset_game(self, _):
        self.board.reset()
        self.positions = [self.board.copy()]
        self.move_notes = ["Start position"]
        self.view_idx = 0
        self.selected_sq = None
        self.suggested_move = None
        self.white_name = "White"
        self.black_name = "Black"
        self.status_lbl.text = "Board reset"
        self.refresh_ui()

    def refresh_ui(self):
        cur = self.positions[self.view_idx]
        cp = eval_board(cur)
        win_w = cp_to_win_pct(cp)

        self.eval_lbl.text = f"Eval: {cp/100:+.2f}"
        self.eval_meter.set_rgba((0.96, 0.96, 0.94, 1) if win_w >= 50 else (0.14, 0.14, 0.13, 1))
        self.turn_lbl.text = "Turn: White" if cur.turn == chess.WHITE else "Turn: Black"
        self.top_lbl.text = self.white_name if self.flipped else self.black_name
        self.bot_lbl.text = self.black_name if self.flipped else self.white_name

        last_move = cur.move_stack[-1] if cur.move_stack else None

        for (r, c), btn in self.squares.items():
            sq = self.visual_to_chess_sq(r, c)
            piece = cur.piece_at(sq)
            is_light = (r + c) % 2 == 0

            if piece:
                sym = PIECE_LABELS[piece.piece_type]
                btn.text = sym if piece.color == chess.WHITE else f"({sym})"
                btn.color = (0.12, 0.12, 0.12, 1) if piece.color == chess.WHITE else (1, 1, 1, 1)
            else:
                btn.text = ""

            if self.selected_sq == sq:
                btn.background_color = (0.90, 0.42, 0.14, 1)
            elif last_move and sq in (last_move.from_square, last_move.to_square):
                btn.background_color = (0.96, 0.96, 0.51, 1) if is_light else (0.72, 0.79, 0.26, 1)
            else:
                btn.background_color = (0.92, 0.92, 0.82, 1) if is_light else (0.47, 0.58, 0.34, 1)

        if len(self.move_notes) <= 1:
            self.log_lbl.text = "Free board ready. Make moves or tap Best Move."
        else:
            self.log_lbl.text = "\n".join(reversed(self.move_notes[1:]))

    def fetch_chesscom(self, _):
        username = self.user_input.text.strip().lower()
        if not username:
            self.status_lbl.text = "Enter username first"
            return
        self.status_lbl.text = "Loading..."
        Clock.schedule_once(lambda _: self._do_fetch(username), 0.05)

    def _do_fetch(self, username: str):
        headers = {"User-Agent": "ChessComStyleReview/2.0"}
        try:
            r = requests.get(
                f"https://api.chess.com/pub/player/{username}/games/archives",
                headers=headers,
                timeout=10,
            )
            r.raise_for_status()
            archives = r.json().get("archives", [])
            if not archives:
                self.status_lbl.text = "No games found"
                return

            games = requests.get(archives[-1], headers=headers, timeout=10).json().get("games", [])
            if not games:
                self.status_lbl.text = "Latest month empty"
                return

            last_game = games[-1]
            pgn_text = last_game.get("pgn", "")
            if not pgn_text:
                self.status_lbl.text = "No PGN in game"
                return

            parsed = chess.pgn.read_game(io.StringIO(pgn_text))
            if not parsed:
                self.status_lbl.text = "Failed to parse PGN"
                return

            self.white_name = last_game.get("white", {}).get("username", "White")
            self.black_name = last_game.get("black", {}).get("username", "Black")

            temp_board = parsed.board()
            new_positions = [temp_board.copy()]
            new_notes = [f"{self.white_name} vs {self.black_name}"]

            for idx, mv in enumerate(parsed.mainline_moves(), start=1):
                _, cp_before = find_best_move(temp_board)
                side_w = temp_board.turn == chess.WHITE
                wb = cp_to_win_pct(cp_before if side_w else -cp_before)

                san = temp_board.san(mv)
                temp_board.push(mv)

                _, cp_after = find_best_move(temp_board)
                wa = cp_to_win_pct(cp_after if side_w else -cp_after)
                verdict = classify_diff(wb, wa)

                new_positions.append(temp_board.copy())
                new_notes.append(f"{idx}. {san} -> {verdict}")

            self.positions = new_positions
            self.move_notes = new_notes
            self.view_idx = len(self.positions) - 1
            self.selected_sq = None
            self.status_lbl.text = f"Analyzed {len(new_positions)-1} moves"
            self.refresh_ui()
        except Exception as exc:
            self.status_lbl.text = f"Error: {exc}"


if __name__ == "__main__":
    ChessComStyleApp().run()
