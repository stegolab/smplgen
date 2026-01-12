"""Audio analysis module for detecting key segments and transitions."""

import warnings
from dataclasses import dataclass
from pathlib import Path

import librosa
import numpy as np


@dataclass
class Segment:
    """Represents an audio segment with timing and characteristics."""

    start_time: float  # seconds
    end_time: float  # seconds
    onset_strength: float
    tempo: float
    key: str = ""  # Musical key (e.g., "C", "F#")
    mode: str = ""  # "major" or "minor"
    energy: float = 0.0  # RMS energy level

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time

    @property
    def key_with_mode(self) -> str:
        """Return key with mode, e.g., 'Cm' or 'G'."""
        if not self.key:
            return ""
        if self.mode == "minor":
            return f"{self.key}m"
        return self.key


class AudioAnalyzer:
    """Analyzes audio to detect key segments, like scene detection for video."""

    def __init__(self, sr: int = 22050, hop_length: int = 512):
        self.sr = sr
        self.hop_length = hop_length

    def load_audio(self, audio_path: Path | str) -> tuple[np.ndarray, int]:
        """Load audio file and return waveform with sample rate."""
        y, sr = librosa.load(str(audio_path), sr=self.sr)
        return y, sr

    def detect_segments(
        self, y: np.ndarray, min_segment_duration: float = 0.5, onset_threshold: float = 0.3
    ) -> list[Segment]:
        """
        Detect key segments in audio based on onset strength and energy changes.

        Args:
            y: Audio waveform
            min_segment_duration: Minimum segment length in seconds
            onset_threshold: Threshold for onset detection sensitivity

        Returns:
            List of detected Segment objects
        """
        # Compute onset strength envelope
        onset_env = librosa.onset.onset_strength(y=y, sr=self.sr, hop_length=self.hop_length)

        # Detect onset frames
        onset_frames = librosa.onset.onset_detect(
            onset_envelope=onset_env,
            sr=self.sr,
            hop_length=self.hop_length,
            backtrack=True,
            delta=onset_threshold,
        )

        # Convert frames to time
        onset_times = librosa.frames_to_time(onset_frames, sr=self.sr, hop_length=self.hop_length)

        # Get audio duration
        duration = librosa.get_duration(y=y, sr=self.sr)

        # Build segments from onset times
        segments = []
        prev_time = 0.0

        for onset_time in onset_times:
            if onset_time - prev_time >= min_segment_duration:
                # Estimate tempo for this segment
                segment_y = y[int(prev_time * self.sr) : int(onset_time * self.sr)]
                tempo = self._estimate_tempo(segment_y) if len(segment_y) > 0 else 0.0

                # Calculate onset strength for segment
                strength = (
                    float(
                        np.mean(
                            onset_env[
                                int(prev_time * self.sr / self.hop_length) : int(
                                    onset_time * self.sr / self.hop_length
                                )
                            ]
                        )
                    )
                    if len(onset_env) > 0
                    else 0.0
                )

                # Detect key and mode
                key, mode = self._detect_key_and_mode(segment_y)
                energy = self._calculate_energy(segment_y)

                segments.append(
                    Segment(
                        start_time=prev_time,
                        end_time=onset_time,
                        onset_strength=strength,
                        tempo=tempo,
                        key=key,
                        mode=mode,
                        energy=energy,
                    )
                )
                prev_time = onset_time

        # Add final segment
        if duration - prev_time >= min_segment_duration:
            segment_y = y[int(prev_time * self.sr) :]
            tempo = self._estimate_tempo(segment_y) if len(segment_y) > 0 else 0.0
            key, mode = self._detect_key_and_mode(segment_y)
            energy = self._calculate_energy(segment_y)

            segments.append(
                Segment(
                    start_time=prev_time,
                    end_time=duration,
                    onset_strength=0.0,
                    tempo=tempo,
                    key=key,
                    mode=mode,
                    energy=energy,
                )
            )

        return segments

    def _estimate_tempo(self, y: np.ndarray) -> float:
        """Estimate tempo (BPM) for an audio segment."""
        if len(y) < self.sr:  # Less than 1 second
            return 0.0
        try:
            # Suppress n_fft warning for short signals in beat tracking
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="n_fft=.*is too large")
                tempo, _ = librosa.beat.beat_track(y=y, sr=self.sr)
            return float(tempo)
        except Exception:
            return 0.0

    def _calculate_energy(self, y: np.ndarray) -> float:
        """Calculate RMS energy of audio segment."""
        if len(y) == 0:
            return 0.0
        rms = librosa.feature.rms(y=y)
        return float(np.mean(rms))

    def _detect_key_and_mode(self, y: np.ndarray) -> tuple[str, str]:
        """
        Detect musical key and mode (major/minor) of audio segment.

        Returns:
            Tuple of (key, mode) e.g., ("C", "minor") or ("G", "major")
        """
        # Need at least 1 second for reliable key detection
        # This also avoids librosa's n_fft warning for short signals
        if len(y) < self.sr:
            return "", ""

        try:
            # Suppress n_fft warning for edge cases in CQT internal processing
            with warnings.catch_warnings():
                warnings.filterwarnings("ignore", message="n_fft=.*is too large")
                chroma = librosa.feature.chroma_cqt(y=y, sr=self.sr)
            chroma_mean = np.mean(chroma, axis=1)

            keys = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

            # Major and minor profiles (Krumhansl-Schmuckler)
            major_profile = [6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
            minor_profile = [6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]

            # Correlate with profiles for each key
            best_corr = -1
            best_key = "C"
            best_mode = "major"

            for i in range(12):
                # Rotate chroma to test each key
                rotated = np.roll(chroma_mean, -i)

                major_corr = np.corrcoef(rotated, major_profile)[0, 1]
                minor_corr = np.corrcoef(rotated, minor_profile)[0, 1]

                if major_corr > best_corr:
                    best_corr = major_corr
                    best_key = keys[i]
                    best_mode = "major"

                if minor_corr > best_corr:
                    best_corr = minor_corr
                    best_key = keys[i]
                    best_mode = "minor"

            return best_key, best_mode
        except Exception:
            return "", ""

    def detect_key(self, y: np.ndarray) -> str:
        """Detect musical key of audio segment using chroma features."""
        key, mode = self._detect_key_and_mode(y)
        if mode == "minor":
            return f"{key}m"
        return key
