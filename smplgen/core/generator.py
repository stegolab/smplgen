"""Sample combination generator for creating multiple variations."""

import random
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import combinations, permutations

from .analyzer import Segment
from .music import MusicalKey, calculate_pitch_shift, calculate_tempo_factor


@dataclass
class SampleVariation:
    """Represents a generated sample variation."""

    segments: list[Segment]
    pitch_shift: float  # semitones
    tempo_factor: float  # multiplier (1.0 = original)
    reverse: bool  # whether to reverse
    output_name: str

    @property
    def id(self) -> str:
        """Generate unique ID for this variation."""
        seg_ids = "_".join(f"{s.start_time:.2f}" for s in self.segments)
        return f"{seg_ids}_p{self.pitch_shift:+.1f}_t{self.tempo_factor:.2f}_r{int(self.reverse)}"


@dataclass
class GeneratorConfig:
    """Configuration for sample generation."""

    # Pitch variations in semitones
    pitch_shifts: list[float] = field(default_factory=lambda: [-12, -7, -5, 0, 5, 7, 12])

    # Tempo factors (1.0 = original speed)
    tempo_factors: list[float] = field(default_factory=lambda: [0.5, 0.75, 1.0, 1.25, 1.5, 2.0])

    # Whether to include reversed versions
    include_reverse: bool = True

    # Maximum segments to combine
    max_segment_combination: int = 3

    # Minimum segments to combine
    min_segment_combination: int = 1

    # Maximum variations to generate (None = unlimited)
    max_variations: int | None = None

    # Random seed for reproducibility
    seed: int | None = None

    # Target BPM for smart generation (None = use preset tempo_factors)
    target_bpm: float | None = None

    # Target key for smart generation (None = use preset pitch_shifts)
    target_key: str | None = None

    # Minimum energy threshold (0.0-1.0) to filter low-energy segments
    min_energy: float = 0.0


class SampleGenerator:
    """Generates multiple sample variations from analyzed segments."""

    def __init__(self, config: GeneratorConfig | None = None):
        self.config = config or GeneratorConfig()
        self._rng = random.Random(self.config.seed)
        self._target_key: MusicalKey | None = None
        if self.config.target_key:
            self._target_key = MusicalKey.parse(self.config.target_key)

    def generate_variations(
        self, segments: list[Segment], source_name: str = "sample"
    ) -> Iterator[SampleVariation]:
        """
        Generate variations from given segments.

        If target_bpm or target_key is set, uses smart generation to
        automatically calculate pitch/tempo adjustments.

        If max_variations is set, randomly samples the specified number.

        Args:
            segments: List of analyzed audio segments
            source_name: Base name for output files

        Yields:
            SampleVariation objects
        """
        # Filter segments by energy if threshold is set
        filtered_segments = self._filter_segments(segments)

        if not filtered_segments:
            return

        # Use smart generation if target BPM or key is specified
        if self.config.target_bpm is not None or self.config.target_key is not None:
            yield from self._generate_smart_variations(filtered_segments, source_name)
        elif self.config.max_variations is None:
            yield from self._generate_all_variations(filtered_segments, source_name)
        else:
            yield from self._generate_sampled_variations(
                filtered_segments, source_name, self.config.max_variations
            )

    def _filter_segments(self, segments: list[Segment]) -> list[Segment]:
        """Filter segments by energy and usability criteria."""
        filtered = []
        for seg in segments:
            # Skip low-energy segments
            if seg.energy < self.config.min_energy:
                continue
            # Skip segments without detected tempo (if targeting BPM)
            if self.config.target_bpm and seg.tempo <= 0:
                continue
            filtered.append(seg)
        return filtered

    def _calculate_segment_adjustments(
        self, segment: Segment
    ) -> tuple[float, float] | None:
        """
        Calculate pitch and tempo adjustments for a segment to match targets.

        Returns:
            Tuple of (pitch_shift, tempo_factor) or None if not achievable
        """
        pitch_shift = 0.0
        tempo_factor = 1.0

        # Calculate tempo adjustment
        if self.config.target_bpm and segment.tempo > 0:
            factor = calculate_tempo_factor(segment.tempo, self.config.target_bpm)
            if factor is None:
                return None  # Can't reach target BPM
            tempo_factor = factor

        # Calculate pitch adjustment
        if self._target_key and segment.key:
            try:
                segment_key = MusicalKey.parse(segment.key_with_mode)
                pitch_shift = float(calculate_pitch_shift(segment_key, self._target_key))
            except ValueError:
                pass  # Keep pitch_shift at 0 if parsing fails

        return pitch_shift, tempo_factor

    def _generate_smart_variations(
        self, segments: list[Segment], source_name: str
    ) -> Iterator[SampleVariation]:
        """
        Generate variations with automatic pitch/tempo adjustment to match targets.

        Uses target_bpm and target_key to calculate optimal adjustments for each segment.
        """
        limit = self.config.max_variations

        # Pre-filter segments that can reach target BPM
        usable_segments = []
        for seg in segments:
            adjustments = self._calculate_segment_adjustments(seg)
            if adjustments is not None:
                usable_segments.append((seg, adjustments))

        if not usable_segments:
            return

        # If no limit, generate all valid combinations
        if limit is None:
            variation_count = 0
            for size in range(
                self.config.min_segment_combination,
                min(len(usable_segments), self.config.max_segment_combination) + 1,
            ):
                for combo in combinations(usable_segments, size):
                    segs = [s[0] for s in combo]
                    # Use average adjustment for combined segments
                    avg_pitch = sum(s[1][0] for s in combo) / len(combo)
                    avg_tempo = sum(s[1][1] for s in combo) / len(combo)

                    variation_count += 1
                    yield SampleVariation(
                        segments=segs,
                        pitch_shift=avg_pitch,
                        tempo_factor=avg_tempo,
                        reverse=False,
                        output_name=f"{source_name}_{variation_count:05d}",
                    )

                    if self.config.include_reverse:
                        variation_count += 1
                        yield SampleVariation(
                            segments=segs,
                            pitch_shift=avg_pitch,
                            tempo_factor=avg_tempo,
                            reverse=True,
                            output_name=f"{source_name}_{variation_count:05d}",
                        )
            return

        # Limited: random sampling with smart adjustments
        for i in range(limit):
            num_segs = self._rng.randint(
                self.config.min_segment_combination,
                min(len(usable_segments), self.config.max_segment_combination),
            )
            selected = self._rng.sample(usable_segments, num_segs)

            segs = [s[0] for s in selected]
            # Use average adjustment for combined segments
            avg_pitch = sum(s[1][0] for s in selected) / len(selected)
            avg_tempo = sum(s[1][1] for s in selected) / len(selected)

            reverse = self._rng.choice([False, True]) if self.config.include_reverse else False

            yield SampleVariation(
                segments=segs,
                pitch_shift=avg_pitch,
                tempo_factor=avg_tempo,
                reverse=reverse,
                output_name=f"{source_name}_{i + 1:05d}",
            )

    def _generate_all_variations(
        self, segments: list[Segment], source_name: str
    ) -> Iterator[SampleVariation]:
        """Generate all possible variations."""
        variation_count = 0

        for combo in self._segment_combinations(segments):
            for pitch in self.config.pitch_shifts:
                for tempo in self.config.tempo_factors:
                    variation_count += 1
                    yield SampleVariation(
                        segments=list(combo),
                        pitch_shift=pitch,
                        tempo_factor=tempo,
                        reverse=False,
                        output_name=f"{source_name}_{variation_count:05d}",
                    )

                    if self.config.include_reverse:
                        variation_count += 1
                        yield SampleVariation(
                            segments=list(combo),
                            pitch_shift=pitch,
                            tempo_factor=tempo,
                            reverse=True,
                            output_name=f"{source_name}_{variation_count:05d}",
                        )

    def _generate_sampled_variations(
        self, segments: list[Segment], source_name: str, limit: int
    ) -> Iterator[SampleVariation]:
        """
        Generate limited variations using direct random selection.

        Randomly selects segments, pitch, tempo, reverse independently
        for fast O(limit) generation instead of O(total).
        """
        # Pre-compute segment list for random access
        segment_list = list(segments)
        n_segments = len(segment_list)

        for i in range(limit):
            # Random segment selection (1 to max_segment_combination segments)
            num_segs = self._rng.randint(
                self.config.min_segment_combination,
                min(n_segments, self.config.max_segment_combination),
            )
            selected_segments = self._rng.sample(segment_list, num_segs)

            # Random pitch, tempo, reverse
            pitch = self._rng.choice(self.config.pitch_shifts)
            tempo = self._rng.choice(self.config.tempo_factors)
            reverse = self._rng.choice([False, True]) if self.config.include_reverse else False

            yield SampleVariation(
                segments=selected_segments,
                pitch_shift=pitch,
                tempo_factor=tempo,
                reverse=reverse,
                output_name=f"{source_name}_{i + 1:05d}",
            )

    def _segment_combinations(self, segments: list[Segment]) -> Iterator[tuple[Segment, ...]]:
        """Generate valid segment combinations."""
        for size in range(
            self.config.min_segment_combination,
            min(len(segments), self.config.max_segment_combination) + 1,
        ):
            # Use combinations to avoid duplicates
            yield from combinations(segments, size)

            # Also generate permutations for multi-segment combinations
            if size > 1:
                for perm in permutations(segments, size):
                    # Skip if it's just a reordering of a combination we've seen
                    if perm != tuple(sorted(perm, key=lambda s: s.start_time)):
                        yield perm

    def estimate_total_variations(self, num_segments: int) -> int:
        """Estimate total number of variations that will be generated."""
        combo_count = 0

        for size in range(
            self.config.min_segment_combination,
            min(num_segments, self.config.max_segment_combination) + 1,
        ):
            from math import comb, perm

            combo_count += comb(num_segments, size)
            if size > 1:
                # Add permutations minus the sorted one
                combo_count += perm(num_segments, size) - comb(num_segments, size)

        variations_per_combo = (
            len(self.config.pitch_shifts)
            * len(self.config.tempo_factors)
            * (2 if self.config.include_reverse else 1)
        )

        return combo_count * variations_per_combo

    def filter_by_duration(
        self,
        variations: Iterator[SampleVariation],
        min_duration: float = 0.5,
        max_duration: float = 30.0,
    ) -> Iterator[SampleVariation]:
        """Filter variations by estimated output duration."""
        for var in variations:
            total_duration = sum(s.duration for s in var.segments)
            adjusted_duration = total_duration / var.tempo_factor

            if min_duration <= adjusted_duration <= max_duration:
                yield var
