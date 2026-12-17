#!/usr/bin/env python3
"""Generate deterministic original WAV audio assets and their manifests.

All audio is synthesized locally from sine/harmonic/noise envelopes. No
external recordings or copyrighted material are used.
"""

from __future__ import annotations

import hashlib
import json
import math
import random
import struct
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "game/godot/assets/audio"
SAMPLE_RATE = 22050
OUT_DIR.mkdir(parents=True, exist_ok=True)


def _buffer(duration: float) -> list[float]:
    return [0.0] * int(round(duration * SAMPLE_RATE))


def _add_tone(
    buf: list[float],
    start: float,
    duration: float,
    freq_a: float,
    freq_b: float | None = None,
    amp: float = 0.4,
    decay: float = 4.0,
    attack: float = 0.006,
    release: float = 0.04,
    harmonic: float = 0.0,
    shape: str = "sine",
) -> None:
    start_i = max(0, int(round(start * SAMPLE_RATE)))
    n = int(round(duration * SAMPLE_RATE))
    phase = 0.0
    end_freq = freq_a if freq_b is None else freq_b
    for i in range(n):
        idx = start_i + i
        if idx >= len(buf):
            break
        t = i / SAMPLE_RATE
        u = i / max(1, n - 1)
        freq = freq_a + (end_freq - freq_a) * u
        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        if shape == "square":
            value = math.tanh(3.0 * math.sin(phase))
        elif shape == "triangle":
            value = 2.0 / math.pi * math.asin(math.sin(phase))
        else:
            value = math.sin(phase)
        if harmonic:
            value += harmonic * math.sin(phase * 2.0)
        env = 1.0
        if t < attack:
            env = t / max(attack, 1e-6)
        if t > duration - release:
            env *= max(0.0, (duration - t) / max(release, 1e-6))
        env *= math.exp(-decay * u)
        buf[idx] += value * env * amp


def _add_noise(
    buf: list[float],
    start: float,
    duration: float,
    seed: int,
    amp: float = 0.25,
    decay: float = 5.0,
    smoothing: float = 0.2,
    attack: float = 0.002,
    release: float = 0.04,
) -> None:
    rng = random.Random(seed)
    start_i = max(0, int(round(start * SAMPLE_RATE)))
    n = int(round(duration * SAMPLE_RATE))
    state = 0.0
    for i in range(n):
        idx = start_i + i
        if idx >= len(buf):
            break
        raw = rng.uniform(-1.0, 1.0)
        state += smoothing * (raw - state)
        t = i / SAMPLE_RATE
        u = i / max(1, n - 1)
        env = 1.0
        if t < attack:
            env = t / max(attack, 1e-6)
        if t > duration - release:
            env *= max(0.0, (duration - t) / max(release, 1e-6))
        env *= math.exp(-decay * u)
        buf[idx] += state * env * amp


def _normalize(buf: list[float], target_peak: float) -> list[float]:
    peak = max((abs(v) for v in buf), default=0.0)
    if peak <= 1e-9:
        return buf
    scale = target_peak / peak
    return [max(-1.0, min(1.0, v * scale)) for v in buf]


def _metrics(buf: list[float]) -> tuple[float, float]:
    peak = max((abs(v) for v in buf), default=0.0)
    rms = math.sqrt(sum(v * v for v in buf) / max(1, len(buf)))
    peak_db = 20.0 * math.log10(max(peak, 1e-9))
    rms_db = 20.0 * math.log10(max(rms, 1e-9))
    return round(peak_db, 2), round(rms_db, 2)


def _write_wav(path: Path, buf: list[float]) -> None:
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(SAMPLE_RATE)
        frames = b"".join(struct.pack("<h", int(max(-1.0, min(1.0, v)) * 32767.0)) for v in buf)
        handle.writeframes(frames)


def _chime(freqs: list[float], step: float, duration: float, peak: float, decay: float = 3.0) -> list[float]:
    buf = _buffer(duration)
    for i, freq in enumerate(freqs):
        _add_tone(buf, i * step, min(0.45, duration - i * step), freq, amp=0.35, decay=decay, harmonic=0.25, release=0.12)
    return _normalize(buf, peak)


def _thump(duration: float, freq: float, seed: int, peak: float, noise_amp: float = 0.2) -> list[float]:
    buf = _buffer(duration)
    _add_tone(buf, 0.0, duration * 0.75, freq, freq * 0.55, amp=0.8, decay=6.0, shape="sine")
    _add_noise(buf, 0.0, duration * 0.45, seed, amp=noise_amp, decay=8.0, smoothing=0.35)
    return _normalize(buf, peak)


def build_assets() -> dict[str, list[float]]:
    assets: dict[str, list[float]] = {}

    buf = _buffer(0.09)
    _add_noise(buf, 0.0, 0.03, 11, amp=0.18, decay=9.0, smoothing=0.8, release=0.015)
    _add_tone(buf, 0.0, 0.08, 760.0, 520.0, amp=0.55, decay=8.0, release=0.025)
    assets["ui_click"] = _normalize(buf, 0.48)

    assets["ui_confirm"] = _chime([523.25, 783.99], 0.075, 0.24, 0.5, 4.2)
    buf = _buffer(0.20)
    _add_tone(buf, 0.0, 0.19, 620.0, 330.0, amp=0.55, decay=4.0, release=0.06)
    _add_tone(buf, 0.02, 0.12, 310.0, 165.0, amp=0.18, decay=5.0, release=0.05)
    assets["ui_cancel"] = _normalize(buf, 0.42)

    buf = _buffer(0.26)
    _add_tone(buf, 0.0, 0.25, 185.0, 170.0, amp=0.55, decay=2.5, harmonic=0.4, shape="square", release=0.05)
    _add_tone(buf, 0.0, 0.25, 205.0, 190.0, amp=0.22, decay=3.0, release=0.05)
    assets["ui_error"] = _normalize(buf, 0.48)

    assets["ui_ready"] = _chime([392.0, 523.25, 659.25], 0.055, 0.30, 0.52, 3.4)
    assets["ui_toast"] = _chime([880.0, 1174.66], 0.055, 0.18, 0.34, 5.0)

    buf = _buffer(0.12)
    _add_noise(buf, 0.0, 0.11, 21, amp=0.22, decay=7.0, smoothing=0.55)
    _add_tone(buf, 0.0, 0.11, 380.0, 560.0, amp=0.35, decay=4.0, release=0.04)
    assets["command_move"] = _normalize(buf, 0.40)

    buf = _buffer(0.16)
    _add_noise(buf, 0.0, 0.11, 22, amp=0.34, decay=10.0, smoothing=0.92)
    _add_tone(buf, 0.0, 0.15, 190.0, 85.0, amp=0.6, decay=7.0)
    assets["command_attack"] = _normalize(buf, 0.50)

    buf = _buffer(0.18)
    _add_tone(buf, 0.0, 0.10, 440.0, 660.0, amp=0.46, decay=4.0, release=0.04)
    _add_tone(buf, 0.07, 0.10, 554.37, 880.0, amp=0.36, decay=5.0, release=0.04)
    _add_noise(buf, 0.0, 0.15, 23, amp=0.12, decay=6.0, smoothing=0.5)
    assets["command_attack_move"] = _normalize(buf, 0.45)

    buf = _buffer(0.14)
    _add_tone(buf, 0.0, 0.07, 320.0, 180.0, amp=0.5, decay=6.0, release=0.02)
    _add_tone(buf, 0.055, 0.07, 260.0, 150.0, amp=0.38, decay=7.0, release=0.02)
    assets["command_stop"] = _normalize(buf, 0.42)

    buf = _buffer(0.22)
    _add_tone(buf, 0.0, 0.09, 250.0, 190.0, amp=0.45, decay=2.0, shape="square", release=0.02)
    _add_tone(buf, 0.105, 0.09, 205.0, 145.0, amp=0.38, decay=2.5, shape="square", release=0.02)
    assets["command_rejected"] = _normalize(buf, 0.42)

    buf = _buffer(0.10)
    _add_tone(buf, 0.0, 0.09, 920.0, 1180.0, amp=0.55, decay=5.0, harmonic=0.2, release=0.03)
    assets["unit_select"] = _normalize(buf, 0.42)

    assets["unit_produced"] = _chime([440.0, 554.37, 659.25], 0.07, 0.34, 0.48, 4.0)

    buf = _buffer(0.28)
    _add_tone(buf, 0.0, 0.25, 94.0, 58.0, amp=0.75, decay=5.0, release=0.08)
    _add_noise(buf, 0.0, 0.10, 31, amp=0.26, decay=9.0, smoothing=0.7)
    _add_tone(buf, 0.08, 0.16, 330.0, 392.0, amp=0.22, decay=4.0, release=0.06)
    assets["building_placed"] = _normalize(buf, 0.52)

    assets["building_completed"] = _chime([261.63, 329.63, 392.0, 523.25], 0.055, 0.43, 0.48, 3.0)

    buf = _buffer(0.22)
    _add_tone(buf, 0.0, 0.20, 170.0, 95.0, amp=0.55, decay=6.0)
    _add_noise(buf, 0.0, 0.14, 32, amp=0.32, decay=8.0, smoothing=0.85)
    assets["building_damaged"] = _normalize(buf, 0.48)

    buf = _buffer(0.60)
    _add_tone(buf, 0.0, 0.58, 76.0, 42.0, amp=0.75, decay=3.5, harmonic=0.2, release=0.12)
    _add_noise(buf, 0.0, 0.42, 33, amp=0.38, decay=5.0, smoothing=0.94, release=0.16)
    assets["building_destroyed"] = _normalize(buf, 0.56)

    buf = _buffer(0.12)
    _add_noise(buf, 0.0, 0.11, 34, amp=0.34, decay=9.0, smoothing=0.88)
    _add_tone(buf, 0.0, 0.10, 740.0, 420.0, amp=0.26, decay=7.0, release=0.03)
    assets["unit_attack"] = _normalize(buf, 0.44)

    assets["unit_hit"] = _thump(0.13, 145.0, 35, 0.52, noise_amp=0.26)
    buf = _buffer(0.34)
    _add_tone(buf, 0.0, 0.32, 230.0, 92.0, amp=0.55, decay=4.0, release=0.09)
    _add_noise(buf, 0.0, 0.22, 36, amp=0.18, decay=6.0, smoothing=0.65)
    assets["unit_died"] = _normalize(buf, 0.46)

    assets["research_started"] = _chime([329.63, 440.0, 554.37], 0.065, 0.30, 0.42, 3.8)
    assets["research_completed"] = _chime([392.0, 493.88, 587.33], 0.06, 0.46, 0.46, 3.1)
    assets["age_advanced"] = _chime([261.63, 329.63, 392.0, 523.25], 0.08, 0.72, 0.52, 2.4)

    assets["match_victory"] = _chime([392.0, 493.88, 587.33, 783.99], 0.09, 0.95, 0.55, 2.0)
    buf = _buffer(0.95)
    for i, freq in enumerate([329.63, 261.63, 220.0, 164.81]):
        _add_tone(buf, i * 0.12, 0.48, freq, freq * 0.94, amp=0.38, decay=2.6, harmonic=0.12, release=0.15)
    assets["match_defeat"] = _normalize(buf, 0.48)
    assets["match_draw"] = _chime([440.0, 440.0, 659.25], 0.13, 0.66, 0.42, 2.6)

    # Seamless 16-second lobby loop: pentatonic plucks + quiet sustained drone.
    buf = _buffer(16.0)
    melody = [
        261.63, 293.66, 329.63, 392.0, 440.0, 392.0, 329.63, 293.66,
        261.63, 329.63, 392.0, 440.0, 523.25, 440.0, 392.0, 329.63,
        293.66, 329.63, 392.0, 493.88, 440.0, 392.0, 329.63, 293.66,
        261.63, 293.66, 329.63, 392.0, 440.0, 392.0, 329.63, 261.63,
    ]
    for i, freq in enumerate(melody):
        _add_tone(buf, i * 0.5, 0.46, freq, amp=0.16, decay=3.2, attack=0.03, release=0.11, harmonic=0.16)
        _add_tone(buf, i * 0.5 + 0.02, 0.42, freq * 0.5, amp=0.055, decay=2.7, attack=0.04, release=0.12)
        if i % 8 == 0:
            _add_tone(buf, i * 0.5, 0.90, freq * 0.25, amp=0.045, decay=1.6, attack=0.08, release=0.22, harmonic=0.1)
    for i in range(len(buf)):
        t = i / SAMPLE_RATE
        drone = 0.055 * math.sin(2.0 * math.pi * 130.5 * t) + 0.032 * math.sin(2.0 * math.pi * 196.0 * t)
        swell = 0.55 + 0.25 * math.sin(2.0 * math.pi * 0.125 * t)
        buf[i] += drone * swell
    assets["lobby_music"] = _normalize(buf, 0.20)

    # Seamless 16-second battle ambience: low wind partials and sparse distant drums.
    buf = _buffer(16.0)
    for freq, amp in [(37.0, 0.16), (55.0, 0.11), (73.0, 0.07), (109.0, 0.04)]:
        for i in range(len(buf)):
            t = i / SAMPLE_RATE
            lfo = 0.55 + 0.35 * math.sin(2.0 * math.pi * 0.125 * t + freq * 0.02)
            buf[i] += amp * lfo * math.sin(2.0 * math.pi * freq * t)
    for hit in range(16):
        _add_tone(buf, hit * 1.0 + 0.06, 0.28, 68.0, 44.0, amp=0.26, decay=6.0, attack=0.005, release=0.08)
    _add_noise(buf, 0.0, 16.0, 44, amp=0.11, decay=0.05, smoothing=0.985, attack=0.06, release=0.08)
    assets["battle_ambient"] = _normalize(buf, 0.20)

    return assets


ASSET_META = {
    "ui_click": ("SFX", False, ["audio.ui.click"], 0.05, 4, "Short brass/wood UI click"),
    "ui_confirm": ("SFX", False, ["audio.ui.confirm"], 0.05, 4, "Two-note positive confirmation"),
    "ui_cancel": ("SFX", False, ["audio.ui.cancel"], 0.05, 4, "Soft falling cancel cue"),
    "ui_error": ("SFX", False, ["audio.ui.error"], 0.06, 3, "Low error buzz"),
    "ui_ready": ("SFX", False, ["audio.ui.ready", "audio.ui.match_found"], 0.06, 3, "Rising ready/match chime"),
    "ui_toast": ("SFX", False, ["audio.ui.toast"], 0.06, 3, "Light toast ping"),
    "command_move": ("SFX", False, ["audio.command.move"], 0.05, 4, "Airy move order cue"),
    "command_attack": ("SFX", False, ["audio.command.attack"], 0.05, 4, "Percussive attack order cue"),
    "command_attack_move": ("SFX", False, ["audio.command.attack_move"], 0.05, 4, "Rising attack-move cue"),
    "command_stop": ("SFX", False, ["audio.command.stop"], 0.05, 4, "Double stop tap"),
    "command_rejected": ("SFX", False, ["audio.command.rejected"], 0.08, 3, "Descending rejection cue"),
    "unit_select": ("SFX", False, ["audio.unit.select"], 0.04, 5, "Bright selection blip"),
    "unit_produced": ("SFX", False, ["audio.unit.produced"], 0.08, 3, "Unit production completion chime"),
    "building_placed": ("SFX", False, ["audio.building.placed"], 0.08, 3, "Construction placement thud"),
    "building_completed": ("SFX", False, ["audio.building.completed"], 0.08, 3, "Building completion chord"),
    "building_damaged": ("SFX", False, ["audio.building.damaged"], 0.12, 3, "Building damage crack"),
    "building_destroyed": ("SFX", False, ["audio.building.destroyed"], 0.12, 2, "Deep building collapse"),
    "unit_attack": ("SFX", False, ["audio.unit.attack"], 0.06, 4, "Short melee/ranged attack cue"),
    "unit_hit": ("SFX", False, ["audio.unit.hit"], 0.06, 4, "Short hit impact"),
    "unit_died": ("SFX", False, ["audio.unit.died"], 0.08, 3, "Falling unit death cue"),
    "research_started": ("SFX", False, ["audio.research.started"], 0.08, 3, "Rising research start cue"),
    "research_completed": ("SFX", False, ["audio.research.completed"], 0.10, 3, "Research completion chime"),
    "age_advanced": ("SFX", False, ["audio.age.advanced"], 0.12, 2, "Age advancement fanfare"),
    "match_victory": ("SFX", False, ["audio.match.victory"], 0.20, 1, "Victory chord sequence"),
    "match_defeat": ("SFX", False, ["audio.match.defeat"], 0.20, 1, "Defeat descending phrase"),
    "match_draw": ("SFX", False, ["audio.match.draw"], 0.20, 1, "Neutral draw phrase"),
    "lobby_music": ("Music", True, ["audio.music.lobby"], 0.0, 1, "Original seamless 16-second lobby music loop"),
    "battle_ambient": ("Ambient", True, ["audio.ambient.battle"], 0.0, 1, "Original seamless 16-second battle ambience loop"),
}


VARIATION_GROUPS = {
    "ui_click": [
        {"pitch_scale": 0.96, "gain_db": -0.4},
        {"pitch_scale": 1.02, "gain_db": 0.0},
    ],
    "command_move": [
        {"pitch_scale": 0.97, "gain_db": -0.3},
        {"pitch_scale": 1.03, "gain_db": 0.0},
    ],
    "unit_select": [
        {"pitch_scale": 0.98, "gain_db": 0.0},
        {"pitch_scale": 1.04, "gain_db": -0.3},
    ],
    "unit_attack": [
        {"pitch_scale": 0.94, "gain_db": -0.4},
        {"pitch_scale": 1.00, "gain_db": 0.0},
        {"pitch_scale": 1.05, "gain_db": -0.8},
    ],
    "unit_hit": [
        {"pitch_scale": 0.95, "gain_db": -0.3},
        {"pitch_scale": 1.00, "gain_db": 0.0},
        {"pitch_scale": 1.06, "gain_db": -0.7},
    ],
    "building_damaged": [
        {"pitch_scale": 0.95, "gain_db": -0.2},
        {"pitch_scale": 1.00, "gain_db": 0.0},
    ],
}


def _mix_role(bus: str, loop: bool) -> str:
    if loop:
        return "music_loop" if bus == "Music" else "ambient_loop"
    return "sfx_short"


def main() -> int:
    audio = build_assets()
    asset_records = []
    event_map = {}
    license_assets = []
    for asset_id, buf in audio.items():
        path = OUT_DIR / f"{asset_id}.wav"
        _write_wav(path, buf)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        peak_db, rms_db = _metrics(buf)
        bus, loop, event_ids, cooldown, max_concurrent, description = ASSET_META[asset_id]
        for event_id in event_ids:
            event_map[event_id] = asset_id
        variation_steps = VARIATION_GROUPS.get(asset_id, [])
        asset_records.append({
            "audio_asset_id": asset_id,
            "file": f"res://assets/audio/{path.name}",
            "bus": bus,
            "loop": loop,
            "event_ids": event_ids,
            "duration_seconds": round(len(buf) / SAMPLE_RATE, 3),
            "sample_rate_hz": SAMPLE_RATE,
            "channels": 1,
            "format": "WAV/16-bit PCM mono",
            "peak_dbfs": peak_db,
            "rms_dbfs": rms_db,
            "mix_role": _mix_role(bus, loop),
            "peak_headroom_to_minus_one_db": round(-1.0 - peak_db, 2),
            "variation_steps": variation_steps,
            "default_volume_db": 0.0,
            "cooldown_seconds": cooldown,
            "max_concurrent": max_concurrent,
            "sha256": digest,
            "source_type": "project_original_procedural_synthesis",
            "author": "Age of Warfire project",
            "license_id": "project_original_procedural_synthesis",
            "description": description,
        })
        license_assets.append({
            "audio_asset_id": asset_id,
            "file": f"res://assets/audio/{path.name}",
            "sha256": digest,
            "license_id": "project_original_procedural_synthesis",
        })

    all_event_ids = sorted(event_map)
    manifest = {
        "schema_version": 1,
        "source_type": "project_original_procedural_synthesis",
        "note": "Original procedurally synthesized UI/combat SFX, deterministic runtime variation profiles and 16-second seamless loops; no external or placeholder audio files.",
        "mix_profile": "warfire_audio_mix_v2",
        "mix_targets": {
            "ceiling_dbfs": -1.0,
            "max_rms_dbfs": -8.0,
            "sfx_peak_min_dbfs": -10.0,
            "sfx_peak_max_dbfs": -4.0,
            "loop_min_duration_seconds": 16.0,
            "loop_peak_max_dbfs": -12.0,
            "loop_rms_max_dbfs": -16.0,
        },
        "variation_groups": VARIATION_GROUPS,
        "buses": ["Master", "Music", "SFX", "Ambient"],
        "event_ids": all_event_ids,
        "event_map": {key: event_map[key] for key in all_event_ids},
        "assets": asset_records,
        "license_manifest": "res://assets/audio/AUDIO_LICENSES.json",
        "generator": "tools/generate_ui_audio_assets.py",
    }
    (OUT_DIR / "AUDIO_MANIFEST.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    licenses = {
        "schema_version": 1,
        "licenses": [{
            "license_id": "project_original_procedural_synthesis",
            "source_type": "project_original",
            "author": "Age of Warfire project",
            "commercial_use_allowed": True,
            "attribution_required": False,
            "modification_allowed": True,
            "generator": "tools/generate_ui_audio_assets.py",
            "description": "Locally synthesized original audio waveforms; no external samples or third-party recordings.",
        }],
        "assets": license_assets,
    }
    (OUT_DIR / "AUDIO_LICENSES.json").write_text(json.dumps(licenses, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"generated_audio_assets={len(asset_records)} events={len(all_event_ids)} out={OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
