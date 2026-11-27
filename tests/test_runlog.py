"""Run log: format, whole-text rule, wiring into IO/combat, crash capture."""
from __future__ import annotations

import json
import random
from pathlib import Path

import pytest

from dark_rpg import cli
from dark_rpg.config import load_config
from dark_rpg.io import GameIO, Prompt
from dark_rpg.runlog import NullRunLog, RunLog, open_run_log
from dark_rpg.testing import FakeIO, attack_policy, make_game


def _records(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_records_have_contiguous_seq_version_and_utc_ts(tmp_path):
    log = RunLog(tmp_path / "r.jsonl")
    log.event("a", x=1)
    log.event("b", y="é")
    log.close()
    recs = _records(tmp_path / "r.jsonl")
    assert [r["seq"] for r in recs] == [1, 2]
    assert all(r["v"] == 1 and r["ts"].endswith("+00:00") for r in recs)
    assert recs[1]["y"] == "é"  # not escaped away


def test_output_is_recorded_whole_even_when_long(tmp_path):
    long_text = "x" * 5000
    io = FakeIO()
    io.runlog = RunLog(tmp_path / "r.jsonl")
    io.out(long_text)
    io.slow_out("slow line")
    io.runlog.close()
    texts = [r["text"] for r in _records(tmp_path / "r.jsonl") if r["kind"] == "output"]
    assert texts == [long_text, "slow line"]


def test_input_records_prompt_state_and_answer(tmp_path):
    io = FakeIO(answers=["7"])
    io.runlog = RunLog(tmp_path / "r.jsonl")
    assert io.ask(Prompt("menu", "> ", {"hp": 3})) == "7"
    io.runlog.close()
    rec = [r for r in _records(tmp_path / "r.jsonl") if r["kind"] == "input"][0]
    assert (rec["prompt_kind"], rec["state"], rec["answer"]) == ("menu", {"hp": 3}, "7")


def test_io_without_runlog_is_unchanged():
    io = GameIO(print_fn=lambda *a, **k: None, input_fn=lambda p: "z")
    assert io.runlog is None
    assert io.ask(Prompt("x", "")) == "z"


def test_combat_events_are_logged(tmp_path):
    cfg = load_config("config.json")
    game = make_game(cfg, combat_mode="stamina", seed=1, respond=attack_policy)
    game.io.runlog = RunLog(tmp_path / "r.jsonl")
    template = cfg["enemies"][0]
    result = game.run_combat(game._new_player(), template, floor=1)
    game.io.runlog.close()
    recs = _records(tmp_path / "r.jsonl")
    kinds = [r["kind"] for r in recs]
    assert kinds.count("combat_start") == 1 and kinds.count("combat_end") == 1
    assert kinds.count("combat_turn") >= 1
    end = [r for r in recs if r["kind"] == "combat_end"][0]
    assert end["result"] == result
    turn = [r for r in recs if r["kind"] == "combat_turn"][0]
    assert {"player_action", "enemy_action", "before", "after", "messages"} <= set(turn)


def test_logging_does_not_change_the_game(tmp_path):
    """Same seed, same outcome with and without a run log (no RNG use)."""
    cfg = load_config("config.json")

    def play(with_log: bool) -> dict:
        game = make_game(cfg, combat_mode="stamina", seed=3, respond=attack_policy)
        if with_log:
            game.io.runlog = RunLog(tmp_path / "r.jsonl")
        return game.run().as_dict()

    assert play(False) == play(True)


def test_open_run_log_writes_meta_and_debug_file(tmp_path):
    log = open_run_log(tmp_path, seed=5, argv=["--x"])
    log.close()
    files = sorted(p.name for p in tmp_path.iterdir())
    assert len(files) == 2 and files[0].endswith(".jsonl") and files[1].endswith(".log")
    meta = _records(tmp_path / files[0])[0]
    assert meta["kind"] == "meta" and meta["seed"] == 5 and meta["argv"] == ["--x"]


def test_open_run_log_off_or_unwritable_degrades(tmp_path, monkeypatch):
    monkeypatch.setenv("DARK_RPG_LOG", "0")
    assert isinstance(open_run_log(tmp_path), NullRunLog)
    monkeypatch.delenv("DARK_RPG_LOG")
    blocker = tmp_path / "file"
    blocker.write_text("x")
    assert isinstance(open_run_log(blocker / "sub"), NullRunLog)  # cannot mkdir under a file


def test_crash_is_recorded_with_traceback_and_reraised(tmp_path, monkeypatch):
    monkeypatch.setenv("DARK_RPG_LOG_DIR", str(tmp_path))

    def boom(self):
        raise RuntimeError("kaboom")

    monkeypatch.setattr(cli.Game, "run", boom)
    with pytest.raises(RuntimeError):
        cli.main(["--save", "None", "--seed", "9"])
    path = next(tmp_path.glob("run_*.jsonl"))
    recs = _records(path)
    crash = [r for r in recs if r["kind"] == "crash"][0]
    assert crash["error"] == "RuntimeError" and "kaboom" in crash["traceback"]
    assert recs[0]["kind"] == "meta" and recs[0]["seed"] == 9


def test_unseeded_run_logs_a_replayable_seed(tmp_path, monkeypatch):
    monkeypatch.setenv("DARK_RPG_LOG_DIR", str(tmp_path))
    monkeypatch.setattr(cli.Game, "run", lambda self: type("R", (), {
        "outcome": "dead", "as_dict": lambda s: {}})())
    cli.main(["--save", "None"])
    meta = _records(next(tmp_path.glob("run_*.jsonl")))[0]
    assert isinstance(meta["seed"], int)
    assert random.Random(meta["seed"]).random() == random.Random(meta["seed"]).random()
