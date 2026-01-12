"""Command-line interface for smplgen."""

from pathlib import Path

import click

from . import __version__
from .core.analyzer import AudioAnalyzer
from .core.generator import GeneratorConfig, SampleGenerator
from .core.processor import AudioProcessor
from .core.splicer import Splicer


def parse_time(time_str: str) -> float:
    """
    Parse time string in various formats to seconds.

    Supported formats:
    - HH:MM:SS (e.g., "00:01:30" = 90 seconds)
    - MM:SS (e.g., "01:30" = 90 seconds)
    - SS (e.g., "90" = 90 seconds)
    - SS.ms (e.g., "90.5" = 90.5 seconds)
    """
    time_str = time_str.strip()

    # HH:MM:SS or MM:SS format
    if ":" in time_str:
        parts = time_str.split(":")
        if len(parts) == 3:
            # HH:MM:SS
            hours, minutes, seconds = parts
            return float(hours) * 3600 + float(minutes) * 60 + float(seconds)
        elif len(parts) == 2:
            # MM:SS
            minutes, seconds = parts
            return float(minutes) * 60 + float(seconds)
        else:
            raise click.BadParameter(f"Invalid time format: {time_str}")
    else:
        # Plain seconds
        return float(time_str)


def format_time(seconds: float) -> str:
    """Format seconds as HH:MM:SS.ms"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    if hours > 0:
        return f"{hours:02d}:{minutes:02d}:{secs:05.2f}"
    return f"{minutes:02d}:{secs:05.2f}"


@click.group()
@click.version_option(version=__version__)
def cli():
    """smplgen - Automatic sample generator from audio sources."""
    pass


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option("--min-duration", type=float, default=0.5, help="Minimum segment duration in seconds")
@click.option(
    "--onset-threshold", type=float, default=0.3, help="Onset detection sensitivity (0.0-1.0)"
)
@click.option(
    "--start-time",
    "-s",
    type=str,
    default=None,
    help="Start time in source audio (HH:MM:SS, MM:SS, or seconds)",
)
@click.option(
    "--end-time",
    "-e",
    type=str,
    default=None,
    help="End time in source audio (HH:MM:SS, MM:SS, or seconds)",
)
def analyze(
    input_file: Path,
    min_duration: float,
    onset_threshold: float,
    start_time: str | None,
    end_time: str | None,
):
    """Analyze audio file and detect segments."""
    click.echo(f"Analyzing: {input_file}")

    analyzer = AudioAnalyzer()
    y, sr = analyzer.load_audio(input_file)

    # Parse time range
    start_sec = parse_time(start_time) if start_time else 0.0
    end_sec = parse_time(end_time) if end_time else len(y) / sr

    # Validate time range
    audio_duration = len(y) / sr
    if start_sec < 0:
        start_sec = 0.0
    if end_sec > audio_duration:
        end_sec = audio_duration
    if start_sec >= end_sec:
        raise click.BadParameter(f"Start time ({start_sec}s) must be less than end time ({end_sec}s)")

    # Show time range if specified
    if start_time or end_time:
        click.echo(f"Time range: {format_time(start_sec)} - {format_time(end_sec)}")

    # Extract time range from audio
    y_slice = y[int(start_sec * sr) : int(end_sec * sr)]

    segments = analyzer.detect_segments(
        y_slice, min_segment_duration=min_duration, onset_threshold=onset_threshold
    )

    # Adjust segment times to reflect original audio position
    for seg in segments:
        seg.start_time += start_sec
        seg.end_time += start_sec

    click.echo(f"\nDetected {len(segments)} segments:\n")

    for i, seg in enumerate(segments, 1):
        key = analyzer.detect_key(y[int(seg.start_time * sr) : int(seg.end_time * sr)])
        click.echo(
            f"  {i:3d}. [{format_time(seg.start_time)} - {format_time(seg.end_time)}] "
            f"duration={seg.duration:.2f}s tempo={seg.tempo:.1f}bpm key={key}"
        )


@cli.command()
@click.argument("input_file", type=click.Path(exists=True, path_type=Path))
@click.option(
    "-o",
    "--output-dir",
    type=click.Path(path_type=Path),
    default=Path("./output"),
    help="Output directory for generated samples",
)
@click.option("--min-duration", type=float, default=0.5, help="Minimum segment duration in seconds")
@click.option("--max-segments", type=int, default=3, help="Maximum segments to combine")
@click.option(
    "--pitch-range",
    type=str,
    default="-12,-7,-5,0,5,7,12",
    help="Comma-separated pitch shifts in semitones",
)
@click.option(
    "--tempo-range",
    type=str,
    default="0.5,0.75,1.0,1.25,1.5,2.0",
    help="Comma-separated tempo factors",
)
@click.option("--no-reverse", is_flag=True, help="Don't generate reversed versions")
@click.option("--workers", type=int, default=4, help="Number of parallel workers")
@click.option("--dry-run", is_flag=True, help="Show what would be generated without processing")
@click.option(
    "--limit",
    type=int,
    default=None,
    help="Maximum number of variations to generate (random sampling)",
)
@click.option("--seed", type=int, default=None, help="Random seed for reproducible sampling")
@click.option(
    "--bpm",
    type=float,
    default=None,
    help="Target BPM - samples will be tempo-adjusted to match",
)
@click.option(
    "--key",
    type=str,
    default=None,
    help="Target key (e.g., 'Cm', 'F#', 'Bb minor') - samples will be pitch-shifted to match",
)
@click.option(
    "--min-energy",
    type=float,
    default=0.0,
    help="Minimum energy threshold (0.0-1.0) to filter quiet segments",
)
@click.option(
    "--start-time",
    "-s",
    type=str,
    default=None,
    help="Start time in source audio (HH:MM:SS, MM:SS, or seconds)",
)
@click.option(
    "--end-time",
    "-e",
    type=str,
    default=None,
    help="End time in source audio (HH:MM:SS, MM:SS, or seconds)",
)
def generate(
    input_file: Path,
    output_dir: Path,
    min_duration: float,
    max_segments: int,
    pitch_range: str,
    tempo_range: str,
    no_reverse: bool,
    workers: int,
    dry_run: bool,
    limit: int | None,
    seed: int | None,
    bpm: float | None,
    key: str | None,
    min_energy: float,
    start_time: str | None,
    end_time: str | None,
):
    """Generate sample variations from audio file."""
    click.echo(f"Source: {input_file}")
    click.echo(f"Output: {output_dir}\n")

    # Parse options
    pitch_shifts = [float(p) for p in pitch_range.split(",")]
    tempo_factors = [float(t) for t in tempo_range.split(",")]

    # Analyze
    click.echo("Analyzing audio...")
    analyzer = AudioAnalyzer()
    y, sr = analyzer.load_audio(input_file)

    # Parse time range
    start_sec = parse_time(start_time) if start_time else 0.0
    end_sec = parse_time(end_time) if end_time else len(y) / sr

    # Validate time range
    audio_duration = len(y) / sr
    if start_sec < 0:
        start_sec = 0.0
    if end_sec > audio_duration:
        end_sec = audio_duration
    if start_sec >= end_sec:
        raise click.BadParameter(f"Start time ({start_sec}s) must be less than end time ({end_sec}s)")

    # Show time range if specified
    if start_time or end_time:
        click.echo(f"Time range: {format_time(start_sec)} - {format_time(end_sec)}")

    # Extract time range from audio
    y_slice = y[int(start_sec * sr) : int(end_sec * sr)]

    segments = analyzer.detect_segments(y_slice, min_segment_duration=min_duration)

    # Adjust segment times to reflect original audio position
    for seg in segments:
        seg.start_time += start_sec
        seg.end_time += start_sec

    click.echo(f"Found {len(segments)} segments\n")

    # Configure generator
    config = GeneratorConfig(
        pitch_shifts=pitch_shifts,
        tempo_factors=tempo_factors,
        include_reverse=not no_reverse,
        max_segment_combination=max_segments,
        max_variations=limit,
        seed=seed,
        target_bpm=bpm,
        target_key=key,
        min_energy=min_energy,
    )

    generator = SampleGenerator(config)

    # Show target settings if using smart mode
    if bpm or key:
        click.echo("Smart generation mode:")
        if bpm:
            click.echo(f"  Target BPM: {bpm}")
        if key:
            click.echo(f"  Target key: {key}")
        click.echo()

    # Estimate variations
    total = generator.estimate_total_variations(len(segments))

    if not (bpm or key):
        click.echo(f"Total possible variations: {total:,}")
    if limit:
        click.echo(f"Generating {limit:,} variations (seed={seed})")

    if dry_run:
        click.echo("\n[Dry run - no files generated]")
        return

    if not click.confirm("\nProceed with generation?"):
        click.echo("Aborted.")
        return

    # Process
    click.echo("\nGenerating samples...")
    processor = AudioProcessor(output_dir)

    source_name = input_file.stem
    variations = list(generator.generate_variations(segments, source_name))

    with click.progressbar(length=len(variations), label="Processing") as bar:

        def progress_callback(completed: int, total: int):
            bar.update(1)

        results = processor.process_batch(
            input_file, variations, max_workers=workers, progress_callback=progress_callback
        )

    # Summary
    success = sum(1 for r in results if r.success)
    failed = sum(1 for r in results if not r.success)

    click.echo(f"\n✓ Generated {success} samples")
    if failed:
        click.echo(f"✗ Failed: {failed}")


@cli.command()
@click.argument("file_a", type=click.Path(exists=True, path_type=Path))
@click.argument("file_b", type=click.Path(exists=True, path_type=Path))
@click.option("--threshold", type=float, default=0.6, help="Compatibility threshold (0.0-1.0)")
def check_splice(file_a: Path, file_b: Path, threshold: float):
    """Check if two audio files can be spliced together."""
    import librosa

    click.echo("Checking splice compatibility...")
    click.echo(f"  A: {file_a}")
    click.echo(f"  B: {file_b}\n")

    # Load audio
    y_a, _ = librosa.load(str(file_a), sr=22050)
    y_b, _ = librosa.load(str(file_b), sr=22050)

    splicer = Splicer(compatibility_threshold=threshold)
    result = splicer.check_compatibility(y_a, y_b)

    click.echo("Results:")
    click.echo(f"  Amplitude match:     {result.amplitude_match:.2%}")
    click.echo(f"  Phase continuity:    {result.phase_continuity:.2%}")
    click.echo(f"  Spectral similarity: {result.spectral_similarity:.2%}")
    click.echo(f"  Overall score:       {result.overall_score:.2%}")
    click.echo(f"\n  {result.summary}")


def main():
    cli()


if __name__ == "__main__":
    main()
