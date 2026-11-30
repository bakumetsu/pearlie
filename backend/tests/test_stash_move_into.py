from __future__ import annotations

import os
import shutil
from pathlib import Path

import pytest

from app.targets import stash
from app.targets.stash import move_into


def _cross_device(monkeypatch: pytest.MonkeyPatch) -> None:
    real = os.replace

    def fake(src: str | Path, dst: str | Path) -> None:
        if not str(src).endswith(".part"):
            raise OSError(18, "cross-device")
        real(src, dst)

    monkeypatch.setattr(stash.os, "replace", fake)


def test_move_into_same_device(tmp_path: Path) -> None:
    temp = tmp_path / "t.bin"
    temp.write_bytes(b"abc")
    target = tmp_path / "out.bin"
    move_into(temp, target)
    assert target.read_bytes() == b"abc"
    assert not temp.exists()


def test_move_into_cross_device_uses_part_then_renames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temp = tmp_path / "t.bin"
    temp.write_bytes(b"abc")
    target = tmp_path / "out.bin"
    _cross_device(monkeypatch)
    move_into(temp, target)
    assert target.read_bytes() == b"abc"
    assert not temp.exists()
    assert not (tmp_path / "out.bin.part").exists()


def test_move_into_failed_copy_leaves_no_partial_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    temp = tmp_path / "t.bin"
    temp.write_bytes(b"abc")
    target = tmp_path / "out.bin"
    _cross_device(monkeypatch)

    def bad_copy(src: str | Path, dst: str | Path) -> None:
        Path(dst).write_bytes(b"a")
        raise OSError(28, "disk full")

    monkeypatch.setattr(shutil, "copyfile", bad_copy)
    with pytest.raises(OSError):
        move_into(temp, target)
    assert not target.exists()
    assert not (tmp_path / "out.bin.part").exists()
    assert temp.read_bytes() == b"abc"
