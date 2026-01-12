"""Audio processing module using ffmpeg for transformations."""

import subprocess
import tempfile
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from .generator import SampleVariation


@dataclass
class ProcessingResult:
    """Result of processing a single variation."""

    variation: SampleVariation
    output_path: Path
    success: bool
    error: str | None = None
    processing_time: float = 0.0


class AudioProcessor:
    """Processes audio using ffmpeg for pitch, tempo, and reverse operations."""

    def __init__(
        self,
        output_dir: Path | str,
        output_format: str = "wav",
        sample_rate: int = 44100,
        bit_depth: int = 16,
    ):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.output_format = output_format
        self.sample_rate = sample_rate
        self.bit_depth = bit_depth

        # Verify ffmpeg is available
        self._check_ffmpeg()

    def _check_ffmpeg(self) -> None:
        """Verify ffmpeg is installed and accessible."""
        try:
            subprocess.run(["ffmpeg", "-version"], capture_output=True, check=True)
        except FileNotFoundError:
            raise RuntimeError("ffmpeg not found. Please install ffmpeg.")
        except subprocess.CalledProcessError as e:
            raise RuntimeError(f"ffmpeg error: {e}")

    def extract_segment(
        self, source_path: Path, start_time: float, end_time: float, output_path: Path
    ) -> bool:
        """Extract a segment from source audio file."""
        duration = end_time - start_time

        cmd = [
            "ffmpeg",
            "-y",
            "-ss",
            str(start_time),
            "-i",
            str(source_path),
            "-t",
            str(duration),
            "-acodec",
            "pcm_s16le",
            "-ar",
            str(self.sample_rate),
            str(output_path),
        ]

        result = subprocess.run(cmd, capture_output=True)
        return result.returncode == 0

    def process_variation(self, source_path: Path, variation: SampleVariation) -> ProcessingResult:
        """
        Process a single variation: extract segments, apply effects, export.

        Args:
            source_path: Path to source audio file
            variation: Variation specification

        Returns:
            ProcessingResult with output path and status
        """
        import time

        start_time = time.time()

        output_path = self.output_dir / f"{variation.output_name}.{self.output_format}"

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                tmpdir = Path(tmpdir)
                segment_files = []

                # Extract each segment
                for i, segment in enumerate(variation.segments):
                    seg_path = tmpdir / f"seg_{i}.wav"
                    success = self.extract_segment(
                        source_path, segment.start_time, segment.end_time, seg_path
                    )
                    if not success:
                        raise RuntimeError(f"Failed to extract segment {i}")
                    segment_files.append(seg_path)

                # Concatenate segments if multiple
                if len(segment_files) > 1:
                    concat_path = tmpdir / "concat.wav"
                    self._concatenate_files(segment_files, concat_path)
                else:
                    concat_path = segment_files[0]

                # Apply effects (pitch, tempo, reverse)
                processed_path = tmpdir / "processed.wav"
                self._apply_effects(
                    concat_path,
                    processed_path,
                    pitch_shift=variation.pitch_shift,
                    tempo_factor=variation.tempo_factor,
                    reverse=variation.reverse,
                )

                # Copy to final output
                subprocess.run(["cp", str(processed_path), str(output_path)], check=True)

            processing_time = time.time() - start_time

            return ProcessingResult(
                variation=variation,
                output_path=output_path,
                success=True,
                processing_time=processing_time,
            )

        except Exception as e:
            return ProcessingResult(
                variation=variation,
                output_path=output_path,
                success=False,
                error=str(e),
                processing_time=time.time() - start_time,
            )

    def _concatenate_files(self, files: list[Path], output: Path) -> None:
        """Concatenate multiple audio files."""
        # Create file list for ffmpeg
        list_path = output.parent / "filelist.txt"
        with open(list_path, "w") as f:
            for file in files:
                f.write(f"file '{file}'\n")

        cmd = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_path),
            "-acodec",
            "pcm_s16le",
            str(output),
        ]

        subprocess.run(cmd, capture_output=True, check=True)

    def _apply_effects(
        self,
        input_path: Path,
        output_path: Path,
        pitch_shift: float = 0,
        tempo_factor: float = 1.0,
        reverse: bool = False,
    ) -> None:
        """Apply pitch, tempo, and reverse effects using ffmpeg."""
        filters = []

        # Pitch shift using rubberband or asetrate+aresample
        if pitch_shift != 0:
            # Calculate frequency ratio for pitch shift
            # semitones to ratio: 2^(semitones/12)
            ratio = 2 ** (pitch_shift / 12)
            # Use asetrate to change pitch without changing tempo
            new_rate = int(self.sample_rate * ratio)
            filters.append(f"asetrate={new_rate}")
            filters.append(f"aresample={self.sample_rate}")

        # Tempo change using atempo
        if tempo_factor != 1.0:
            # atempo only accepts 0.5 to 2.0, so chain if needed
            remaining = tempo_factor
            while remaining < 0.5 or remaining > 2.0:
                if remaining < 0.5:
                    filters.append("atempo=0.5")
                    remaining /= 0.5
                elif remaining > 2.0:
                    filters.append("atempo=2.0")
                    remaining /= 2.0
            filters.append(f"atempo={remaining}")

        # Reverse
        if reverse:
            filters.append("areverse")

        # Build command
        cmd = ["ffmpeg", "-y", "-i", str(input_path)]

        if filters:
            cmd.extend(["-af", ",".join(filters)])

        cmd.extend(["-acodec", "pcm_s16le", "-ar", str(self.sample_rate), str(output_path)])

        subprocess.run(cmd, capture_output=True, check=True)

    def process_batch(
        self,
        source_path: Path,
        variations: list[SampleVariation],
        max_workers: int = 4,
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> list[ProcessingResult]:
        """
        Process multiple variations in parallel.

        Args:
            source_path: Path to source audio
            variations: List of variations to process
            max_workers: Maximum parallel processes
            progress_callback: Optional callback(completed, total)

        Returns:
            List of ProcessingResult objects
        """
        results = []
        total = len(variations)
        completed = 0

        with ProcessPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(self.process_variation, source_path, var): var for var in variations
            }

            for future in as_completed(futures):
                result = future.result()
                results.append(result)
                completed += 1

                if progress_callback:
                    progress_callback(completed, total)

        return results
