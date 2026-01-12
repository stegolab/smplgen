"""Music theory utilities for key and tempo calculations."""

import re
from dataclasses import dataclass

# Semitone mapping for keys
KEY_TO_SEMITONE = {
    "C": 0,
    "C#": 1,
    "Db": 1,
    "D": 2,
    "D#": 3,
    "Eb": 3,
    "E": 4,
    "F": 5,
    "F#": 6,
    "Gb": 6,
    "G": 7,
    "G#": 8,
    "Ab": 8,
    "A": 9,
    "A#": 10,
    "Bb": 10,
    "B": 11,
}

SEMITONE_TO_KEY = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


@dataclass
class MusicalKey:
    """Represents a musical key with root note and mode."""

    root: str  # e.g., "C", "F#"
    mode: str  # "major" or "minor"

    @property
    def semitone(self) -> int:
        """Get semitone value (0-11) for this key."""
        return KEY_TO_SEMITONE.get(self.root, 0)

    def __str__(self) -> str:
        if self.mode == "minor":
            return f"{self.root}m"
        return self.root

    @classmethod
    def parse(cls, key_str: str) -> "MusicalKey":
        """
        Parse key string into MusicalKey object.

        Accepts formats like:
        - "C", "Cm", "C minor", "C major"
        - "F#", "F#m", "F# minor"
        - "Bb", "Bbm", "Bb minor"
        """
        key_str = key_str.strip()

        # Pattern: root note (with optional #/b) + optional mode indicator
        pattern = r"^([A-Ga-g][#b]?)\s*(m|min|minor|maj|major)?$"
        match = re.match(pattern, key_str, re.IGNORECASE)

        if not match:
            raise ValueError(f"Invalid key format: {key_str}")

        root = match.group(1)
        # Capitalize first letter, keep accidental as-is
        root = root[0].upper() + root[1:] if len(root) > 1 else root.upper()

        # Normalize flats to sharps for consistency
        if len(root) == 2 and root[1] == "b":
            base_note = root[0]
            semitone = (KEY_TO_SEMITONE.get(base_note, 0) - 1) % 12
            root = SEMITONE_TO_KEY[semitone]

        mode_str = match.group(2)
        if mode_str and mode_str.lower() in ("m", "min", "minor"):
            mode = "minor"
        else:
            mode = "major"

        return cls(root=root, mode=mode)


def calculate_pitch_shift(from_key: MusicalKey, to_key: MusicalKey) -> int:
    """
    Calculate pitch shift in semitones to transpose from one key to another.

    Args:
        from_key: Source key
        to_key: Target key

    Returns:
        Number of semitones to shift (-11 to +11)
    """
    diff = to_key.semitone - from_key.semitone

    # Prefer smaller shifts
    if diff > 6:
        diff -= 12
    elif diff < -6:
        diff += 12

    return diff


def calculate_tempo_factor(from_bpm: float, to_bpm: float) -> float | None:
    """
    Calculate tempo factor to change from one BPM to another.

    Args:
        from_bpm: Source BPM
        to_bpm: Target BPM

    Returns:
        Tempo factor (0.5-2.0 range), or None if out of range
    """
    if from_bpm <= 0:
        return None

    factor = to_bpm / from_bpm

    # Check if within reasonable range
    if 0.5 <= factor <= 2.0:
        return factor

    # Try halving or doubling the source tempo
    factor_half = (to_bpm * 2) / from_bpm
    if 0.5 <= factor_half <= 2.0:
        return factor_half

    factor_double = (to_bpm / 2) / from_bpm
    if 0.5 <= factor_double <= 2.0:
        return factor_double

    return None


def is_key_compatible(key1: MusicalKey, key2: MusicalKey) -> bool:
    """
    Check if two keys are musically compatible (same or related keys).

    Compatible keys:
    - Same key
    - Relative major/minor (e.g., C major <-> A minor)
    - Parallel major/minor (e.g., C major <-> C minor)
    - Circle of fifths neighbors (±1 step)
    """
    # Same key
    if key1.root == key2.root and key1.mode == key2.mode:
        return True

    # Parallel major/minor
    if key1.root == key2.root:
        return True

    # Relative major/minor
    # Minor is 3 semitones below its relative major
    if key1.mode == "major" and key2.mode == "minor":
        relative_minor = (key1.semitone - 3) % 12
        if key2.semitone == relative_minor:
            return True
    elif key1.mode == "minor" and key2.mode == "major":
        relative_major = (key1.semitone + 3) % 12
        if key2.semitone == relative_major:
            return True

    # Circle of fifths neighbors (±7 semitones)
    diff = abs(key1.semitone - key2.semitone)
    if diff == 7 or diff == 5:  # Perfect fifth up or down
        return True

    return False


def get_compatible_pitch_shifts(from_key: MusicalKey, to_key: MusicalKey) -> list[int]:
    """
    Get list of musically compatible pitch shifts to reach target key.

    Returns pitch shifts that would result in keys compatible with target.
    """
    base_shift = calculate_pitch_shift(from_key, to_key)

    # Include octave transpositions and compatible intervals
    shifts = [
        base_shift,  # Direct transposition
        base_shift + 12,  # Octave up
        base_shift - 12,  # Octave down
    ]

    # Filter to reasonable range
    return [s for s in shifts if -12 <= s <= 12]
