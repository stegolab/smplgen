"""Splice validation module for checking audio segment compatibility."""

from dataclasses import dataclass

import numpy as np


@dataclass
class SpliceCompatibility:
    """Result of splice compatibility check between two segments."""

    is_compatible: bool
    amplitude_match: float  # 0.0 - 1.0
    phase_continuity: float  # 0.0 - 1.0
    spectral_similarity: float  # 0.0 - 1.0
    overall_score: float  # weighted average

    @property
    def summary(self) -> str:
        status = "✓ Compatible" if self.is_compatible else "✗ Incompatible"
        return f"{status} (score: {self.overall_score:.2f})"


class Splicer:
    """Validates if audio segments can be spliced together smoothly."""

    def __init__(
        self, sr: int = 22050, analysis_window_ms: int = 50, compatibility_threshold: float = 0.6
    ):
        self.sr = sr
        self.analysis_samples = int(sr * analysis_window_ms / 1000)
        self.threshold = compatibility_threshold

    def check_compatibility(
        self,
        segment_a: np.ndarray,
        segment_b: np.ndarray,
        weights: tuple[float, float, float] = (0.3, 0.3, 0.4),
    ) -> SpliceCompatibility:
        """
        Check if segment A's end can splice smoothly into segment B's start.

        Args:
            segment_a: First audio segment (waveform)
            segment_b: Second audio segment (waveform)
            weights: Weights for (amplitude, phase, spectral) scores

        Returns:
            SpliceCompatibility result
        """
        # Get analysis windows
        end_a = (
            segment_a[-self.analysis_samples :]
            if len(segment_a) >= self.analysis_samples
            else segment_a
        )
        start_b = (
            segment_b[: self.analysis_samples]
            if len(segment_b) >= self.analysis_samples
            else segment_b
        )

        # Calculate match scores
        amp_score = self._amplitude_match(end_a, start_b)
        phase_score = self._phase_continuity(end_a, start_b)
        spectral_score = self._spectral_similarity(end_a, start_b)

        # Weighted overall score
        overall = weights[0] * amp_score + weights[1] * phase_score + weights[2] * spectral_score

        return SpliceCompatibility(
            is_compatible=overall >= self.threshold,
            amplitude_match=amp_score,
            phase_continuity=phase_score,
            spectral_similarity=spectral_score,
            overall_score=overall,
        )

    def _amplitude_match(self, end_a: np.ndarray, start_b: np.ndarray) -> float:
        """Check if amplitude levels match at splice point."""
        if len(end_a) == 0 or len(start_b) == 0:
            return 0.0

        rms_a = np.sqrt(np.mean(end_a**2))
        rms_b = np.sqrt(np.mean(start_b**2))

        if rms_a == 0 and rms_b == 0:
            return 1.0
        if rms_a == 0 or rms_b == 0:
            return 0.0

        ratio = min(rms_a, rms_b) / max(rms_a, rms_b)
        return float(ratio)

    def _phase_continuity(self, end_a: np.ndarray, start_b: np.ndarray) -> float:
        """Check phase continuity at splice point using zero-crossing analysis."""
        if len(end_a) < 2 or len(start_b) < 2:
            return 0.0

        # Check zero-crossing direction at splice point
        end_slope = end_a[-1] - end_a[-2]
        start_slope = start_b[1] - start_b[0]

        # Value continuity
        value_diff = abs(end_a[-1] - start_b[0])
        max_val = max(abs(end_a[-1]), abs(start_b[0]), 0.001)
        value_score = 1.0 - min(value_diff / max_val, 1.0)

        # Slope continuity (same direction is good)
        if (end_slope >= 0 and start_slope >= 0) or (end_slope < 0 and start_slope < 0):
            slope_score = 1.0
        else:
            slope_score = 0.5

        return float((value_score + slope_score) / 2)

    def _spectral_similarity(self, end_a: np.ndarray, start_b: np.ndarray) -> float:
        """Check spectral similarity using correlation of frequency content."""
        if len(end_a) < 64 or len(start_b) < 64:
            return 0.5  # Not enough data for spectral analysis

        # Compute FFT magnitudes
        fft_a = np.abs(np.fft.rfft(end_a))
        fft_b = np.abs(np.fft.rfft(start_b))

        # Normalize
        fft_a = fft_a / (np.max(fft_a) + 1e-10)
        fft_b = fft_b / (np.max(fft_b) + 1e-10)

        # Resize to same length
        min_len = min(len(fft_a), len(fft_b))
        fft_a = fft_a[:min_len]
        fft_b = fft_b[:min_len]

        # Correlation
        correlation = np.corrcoef(fft_a, fft_b)[0, 1]

        # Handle NaN
        if np.isnan(correlation):
            return 0.5

        # Convert to 0-1 range
        return float((correlation + 1) / 2)

    def find_best_splice_point(
        self, segment_a: np.ndarray, segment_b: np.ndarray, search_range_ms: int = 100
    ) -> tuple[int, SpliceCompatibility]:
        """
        Find the best splice point by searching within a range.

        Returns:
            Tuple of (offset in samples, compatibility result)
        """
        search_samples = int(self.sr * search_range_ms / 1000)
        best_offset = 0
        best_result = self.check_compatibility(segment_a, segment_b)

        # Search for better splice points
        for offset in range(-search_samples, search_samples + 1, self.sr // 100):
            if offset < 0:
                # Trim end of A
                trim_a = segment_a[:offset] if abs(offset) < len(segment_a) else segment_a
                test_b = segment_b
            else:
                # Trim start of B
                trim_a = segment_a
                test_b = segment_b[offset:] if offset < len(segment_b) else segment_b

            if len(trim_a) == 0 or len(test_b) == 0:
                continue

            result = self.check_compatibility(trim_a, test_b)

            if result.overall_score > best_result.overall_score:
                best_offset = offset
                best_result = result

        return best_offset, best_result
