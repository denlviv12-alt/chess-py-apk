import chess
import requests
from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.gridlayout import GridLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.textinput import TextInput
from kivy.uix.scrollview import ScrollView

PIECE_GLYPHS = {
    "P": "P", "N": "N", "B": "B", "R": "R", "Q": "Q", "K": "K",
    "p": "p", "n": "n", "b": "b", "r": "r", "q": "q", "k": "k",
}
VALS = {
    chess.PAWN: 100, chess.KNIGHT: 320, chess.BISHOP: 330,
    chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0
}


def eval_board(board: chess.Board) -> int:
    if board.is_checkmate():
        return -99999 if board.turn else 99999
    if board.is_stalemate() or board.is_insufficient_material():
        return 0
    score = 0
    for sq, piece in board.piece_map().items():
        v = VALS[piece.piece_type]
        score += v if piece.color == chess.WHITE else -v
    return score


class ChessPyApp(App):
    def build(self):
        self.board = chess.Board()
        self.selected = None
        self.moves_log = []

        root = BoxLayout(orientation="vertical", padding=8, spacing=6)

        top_bar = BoxLayout(size_hint_y=None, height=40, spacing=6)
        self.user_input = TextInput(hint_text="Chess.com username", multiline=False)
        fetch_btn = Button(text="Fetch Games", size_hint_x=0.35)
        fetch_btn.bind(on_press=self.fetch_chesscom)
        top_bar.add_widget(self.user_input)
        top_bar.add_widget(fetch_btn)
        root.add_widget(top_bar)

        self.status_lbl = Label(text="Ready. Tap a piece to move.", size_hint_y=None, height=28)
        root.add_widget(self.status_lbl)

        self.grid = GridLayout(cols=8, rows=8, size_hint_y=None, height=340)
        self.squares = {}
        self.rebuild_grid()
        root.add_widget(self.grid)

        ctrl = BoxLayout(size_hint_y=None, height=40, spacing=6)
        undo_btn = Button(text="Undo")
        undo_btn.bind(on_press=self.undo_move)
        reset_btn = Button(text="Reset")
        reset_btn.bind(on_press=self.reset_board)
        ctrl.add_widget(undo_btn)
        ctrl.add_widget(reset_btn)
        root.add_widget(ctrl)

        scroll = ScrollView()
        self.log_lbl = Label(text="Moves will appear here.", size_hint_y=None, halign="left", valign="top")
        self.log_lbl.bind(texture_size=self.log_lbl.setter("size"))
        scroll.add_widget(self.log_lbl)
        root.add_widget(scroll)

        return root

    def rebuild_grid(self):
        self.grid.clear_widgets()
        self.squares.clear()
        for r in range(8):
            for c in range(8):
                sq = chess.square(c, 7 - r)
                is_light = (r + c) % 2 == 0
                btn = Button(
                    text="",
                    background_normal="",
                    background_color=(0.92, 0.92, 0.82, 1) if is_light else (0.47, 0.58, 0.34, 1),
                    color=(0.1, 0.1, 0.1, 1)
                )
                btn.bind(on_press=lambda _, s=sq: self.on_sq_press(s))
                self.squares[sq] = btn
                self.grid.add_widget(btn)
        self.refresh_board()

    def refresh_board(self):
        for sq, btn in self.squares.items():
            piece = self.board.piece_at(sq)
            label = piece.symbol() if piece else ""
            if piece and piece.color == chess.BLACK:
                label = f"[{label}]"
            btn.text = label
            if self.selected == sq:
                btn.background_color = (0.9, 0.5, 0.15, 1)
            else:
                r = 7 - chess.square_rank(sq)
                c = chess.square_file(sq)
                is_light = (r + c) % 2 == 0
                btn.background_color = (0.92, 0.92, 0.82, 1) if is_light else (0.47, 0.58, 0.34, 1)

    def on_sq_press(self, sq):
        if self.selected is None:
            piece = self.board.piece_at(sq)
            if piece and piece.color == self.board.turn:
                self.selected = sq
                self.refresh_board()
            return

        if self.selected == sq:
            self.selected = None
            self.refresh_board()
            return

        move = chess.Move(self.selected, sq)
        if chess.Move(self.selected, sq, promotion=chess.QUEEN) in self.board.legal_moves:
            move = chess.Move(self.selected, sq, promotion=chess.QUEEN)

        if move in self.board.legal_moves:
            before_cp = eval_board(self.board)
            san = self.board.san(move)
            self.board.push(move)
            after_cp = eval_board(self.board)
            diff = abs(after_cp - before_cp)
            tag = "Best/Good" if diff <= 120 else ("Inaccuracy" if diff <= 300 else "Mistake/Blunder")
            self.moves_log.append(f"{len(self.moves_log)+1}. {san} ({tag}, cp: {after_cp/100:+.2f})")
            self.log_lbl.text = "\n".join(reversed(self.moves_log))
            self.status_lbl.text = f"Turn: {'White' if self.board.turn else 'Black'}"
        self.selected = None
        self.refresh_board()

    def undo_move(self, _):
        if self.board.move_stack:
            self.board.pop()
            if self.moves_log:
                self.moves_log.pop()
            self.log_lbl.text = "\n".join(reversed(self.moves_log)) or "Moves will appear here."
            self.selected = None
            self.refresh_board()

    def reset_board(self, _):
        self.board.reset()
        self.moves_log.clear()
        self.log_lbl.text = "Moves will appear here."
        self.selected = None
        self.status_lbl.text = "Turn: White"
        self.refresh_board()

    def fetch_chesscom(self, _):
        username = self.user_input.text.strip().lower()
        if not username:
            self.status_lbl.text = "Enter a Chess.com username first."
            return
        headers = {"User-Agent": "ChessReviewPythonApp/1.0"}
        try:
            r = requests.get(f"https://api.chess.com/pub/player/{username}/games/archives", headers=headers, timeout=10)
            archives = r.json().get("archives", [])
            if not archives:
                self.status_lbl.text = "No archives found."
                return
            games_resp = requests.get(archives[-1], headers=headers, timeout=10).json()
            games = games_resp.get("games", [])
            if not games:
                self.status_lbl.text = "No games in latest archive."
                return
            last_game = games[-1]
            self.status_lbl.text = f"Loaded: {last_game['white']['username']} vs {last_game['black']['username']}"
        except Exception as e:
            self.status_lbl.text = f"Error: {e}"


if __name__ == "__main__":
    ChessPyApp().run()
