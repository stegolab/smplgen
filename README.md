# smplgen

Automatic sample generator from audio sources. Analyze audio files, detect musical segments, and generate variations with intelligent pitch and tempo matching.

---

## How It Works

<p align="center">
  <img src="docs/sampling_image.png" alt="Sample Breakdown" width="600">
</p>

smplgen automates the classic sampling workflow used by producers like Daft Punk:

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                            SOURCE AUDIO                                      │
│  ████████████████████████████████████████████████████████████████████████   │
│                                                                              │
│     ↓ Analyze (onset detection, energy, tempo, key)                         │
│                                                                              │
│  ┌──────┐    ┌──────┐    ┌──────┐    ┌──────┐    ┌──────┐                   │
│  │ Seg1 │    │ Seg2 │    │ Seg3 │    │ Seg4 │    │ Seg5 │    ...            │
│  │ 2.4s │    │ 1.8s │    │ 3.2s │    │ 2.1s │    │ 1.5s │                   │
│  │128bpm│    │128bpm│    │130bpm│    │128bpm│    │126bpm│                   │
│  │ Cm   │    │ Cm   │    │ G#   │    │ Cm   │    │ Fm   │                   │
│  └──────┘    └──────┘    └──────┘    └──────┘    └──────┘                   │
└─────────────────────────────────────────────────────────────────────────────┘
                                    │
                                    ▼
┌─────────────────────────────────────────────────────────────────────────────┐
│                         VARIATION GENERATION                                 │
│                                                                              │
│   Select segments → Combine → Apply effects → Export                        │
│                                                                              │
│   ┌──────┐              ┌──────────────────┐         ┌──────────────────┐   │
│   │ Seg1 │──────────────│    Pitch Shift   │         │   output_001.wav │   │
│   └──────┘              │    +5 semitones  │────────▶│   (140 BPM, Cm)  │   │
│                         │                  │         └──────────────────┘   │
│   ┌──────┐ ┌──────┐     │   Tempo Adjust   │         ┌──────────────────┐   │
│   │ Seg2 ├─┤ Seg4 │─────│    1.09x speed   │────────▶│   output_002.wav │   │
│   └──────┘ └──────┘     │                  │         └──────────────────┘   │
│                         │     Reverse      │         ┌──────────────────┐   │
│   ┌──────┐              │    (optional)    │────────▶│   output_003.wav │   │
│   │ Seg3 │──────────────│                  │         │   (reversed)     │   │
│   └──────┘              └──────────────────┘         └──────────────────┘   │
│                                                                              │
└─────────────────────────────────────────────────────────────────────────────┘
```

### Pipeline Overview

```
┌───────────┐     ┌───────────┐     ┌───────────┐     ┌───────────┐
│   INPUT   │     │  ANALYZE  │     │  GENERATE │     │   OUTPUT  │
│           │     │           │     │           │     │           │
│  audio.wav│────▶│• Onset    │────▶│• Combine  │────▶│ Hundreds  │
│           │     │• Tempo    │     │• Pitch    │     │   of WAV  │
│           │     │• Key      │     │• Tempo    │     │  samples  │
│           │     │• Energy   │     │• Reverse  │     │           │
└───────────┘     └───────────┘     └───────────┘     └───────────┘
```

### Smart Generation (--bpm / --key)

```
Source: 98 BPM, G major          Target: 140 BPM, C minor
┌─────────────────────┐          ┌─────────────────────┐
│  ♩ = 98             │          │  ♩ = 140            │
│  Key: G             │   ───▶   │  Key: Cm            │
│                     │          │                     │
│  tempo × 1.43       │          │  pitch -7 semitones │
└─────────────────────┘          └─────────────────────┘
```

---

## Features

- **Audio Segment Detection**: Automatically detects musical segments based on onset strength and energy changes (similar to scene detection for video)
- **Musical Key Detection**: Uses Krumhansl-Schmuckler key-finding algorithm with chroma feature analysis
- **Tempo Detection**: Beat tracking and BPM estimation per segment
- **Smart Generation**: Automatically calculates pitch shifts and tempo adjustments to match target BPM and key
- **Splice Compatibility**: Checks amplitude, phase, and spectral compatibility between segments
- **Mass Variation Generation**: Creates multiple sample variations with pitch/tempo/reverse effects
- **Parallel Processing**: Efficient batch processing with ffmpeg backend

## Installation

```bash
# Create virtual environment and install
uv venv
source .venv/bin/activate
uv pip install -e ".[dev]"

# Verify installation
smplgen --version
```

### Requirements

- Python 3.10+
- ffmpeg (must be installed and accessible in PATH)
- librosa, numpy, scipy (installed automatically)

## Commands

### `analyze` - Analyze Audio Segments

Analyze an audio file and display detected segments with their musical properties.

```bash
smplgen analyze input.wav [OPTIONS]
```

**Options:**
| Option | Default | Description |
|--------|---------|-------------|
| `--min-duration` | `0.5` | Minimum segment duration in seconds |
| `--onset-threshold` | `0.3` | Onset detection sensitivity (0.0-1.0) |
| `-s, --start-time` | `None` | Start time in source audio (HH:MM:SS, MM:SS, or seconds) |
| `-e, --end-time` | `None` | End time in source audio (HH:MM:SS, MM:SS, or seconds) |

**Example Output:**
```
Analyzing: track.wav

Detected 12 segments:

    1. [00:00.00 - 00:02.45] duration=2.45s tempo=128.0bpm key=Cm
    2. [00:02.45 - 00:05.12] duration=2.67s tempo=128.0bpm key=Cm
    3. [00:05.12 - 00:08.90] duration=3.78s tempo=128.0bpm key=G#
```

---

### `generate` - Generate Sample Variations

Generate multiple sample variations from an audio file with various transformations.

```bash
smplgen generate input.wav [OPTIONS]
```

**Options:**
| Option | Default | Description |
|--------|---------|-------------|
| `-o, --output-dir` | `./output` | Output directory for generated samples |
| `--min-duration` | `0.5` | Minimum segment duration in seconds |
| `--max-segments` | `3` | Maximum segments to combine per sample |
| `--pitch-range` | `-12,-7,-5,0,5,7,12` | Comma-separated pitch shifts in semitones |
| `--tempo-range` | `0.5,0.75,1.0,1.25,1.5,2.0` | Comma-separated tempo factors |
| `--no-reverse` | `false` | Don't generate reversed versions |
| `--workers` | `4` | Number of parallel workers |
| `--dry-run` | `false` | Show what would be generated without processing |
| `--limit` | `None` | Maximum variations to generate (random sampling) |
| `--seed` | `None` | Random seed for reproducible sampling |
| `--bpm` | `None` | Target BPM - samples will be tempo-adjusted to match |
| `--key` | `None` | Target key - samples will be pitch-shifted to match |
| `--min-energy` | `0.0` | Minimum energy threshold (0.0-1.0) to filter quiet segments |
| `-s, --start-time` | `None` | Start time in source audio (HH:MM:SS, MM:SS, or seconds) |
| `-e, --end-time` | `None` | End time in source audio (HH:MM:SS, MM:SS, or seconds) |

---

### `check-splice` - Check Splice Compatibility

Check if two audio files can be spliced together smoothly.

```bash
smplgen check-splice file_a.wav file_b.wav [OPTIONS]
```

**Options:**
| Option | Default | Description |
|--------|---------|-------------|
| `--threshold` | `0.6` | Compatibility threshold (0.0-1.0) |

---

## Smart Generation Mode

When you specify `--bpm` and/or `--key`, smplgen enters **Smart Generation Mode**. Instead of applying preset pitch/tempo variations, it automatically calculates the exact adjustments needed to match your target.

### Target BPM Matching

```bash
smplgen generate track.wav --bpm 140 --limit 100
```

**How it works:**

1. **Tempo Detection**: Each segment's tempo is detected using librosa's beat tracking algorithm
2. **Factor Calculation**: The tempo factor is calculated as `target_bpm / source_bpm`
3. **Range Validation**: The factor must be within 0.5x to 2.0x (half-time to double-time)
4. **Half/Double Handling**: If the direct factor is out of range, smplgen tries:
   - Half-time interpretation: `(target_bpm * 2) / source_bpm`
   - Double-time interpretation: `(target_bpm / 2) / source_bpm`

**Example:**
- Source segment: 70 BPM
- Target: 140 BPM
- Direct factor: 140/70 = 2.0x (within range, uses 2x speed)

- Source segment: 170 BPM
- Target: 140 BPM
- Direct factor: 140/170 = 0.82x (within range, slows down to 82%)

- Source segment: 60 BPM
- Target: 140 BPM
- Direct factor: 140/60 = 2.33x (out of range!)
- Half-time factor: 280/60 = 4.67x (still out of range)
- This segment is **excluded** from generation

**Audio Processing:**
Tempo adjustment is performed using ffmpeg's `atempo` filter, which uses time-stretching to change speed without affecting pitch.

---

### Target Key Matching

```bash
smplgen generate track.wav --key Cm --limit 100
```

**How it works:**

1. **Key Detection**: Each segment's musical key is detected using:
   - Chroma feature extraction (CQT-based chromagram)
   - Correlation with Krumhansl-Schmuckler key profiles
   - Both major and minor modes are tested for best fit

2. **Semitone Mapping**: Keys are mapped to semitone values (0-11):
   ```
   C=0, C#/Db=1, D=2, D#/Eb=3, E=4, F=5,
   F#/Gb=6, G=7, G#/Ab=8, A=9, A#/Bb=10, B=11
   ```

3. **Pitch Shift Calculation**:
   ```
   shift = target_semitone - source_semitone
   ```
   The shift is normalized to the range -6 to +6 (choosing the shorter interval).

**Example:**
- Source segment: G major (semitone 7)
- Target: C minor (semitone 0)
- Raw shift: 0 - 7 = -7 semitones
- Normalized: -7 is already in range, so shift down 7 semitones (a perfect fifth)

- Source segment: A major (semitone 9)
- Target: C major (semitone 0)
- Raw shift: 0 - 9 = -9 semitones
- Normalized: -9 + 12 = +3 semitones (shift up a minor third instead of down a major sixth)

**Supported Key Formats:**
```
C, Cm, C#, C#m, Db, Dbm
C minor, C major, C# minor, F# major
Bb, Bb minor, Bbm
```

Note: Flat keys (Db, Eb, Gb, Ab, Bb) are internally normalized to their enharmonic sharp equivalents (C#, D#, F#, G#, A#) for consistent processing.

**Audio Processing:**
Pitch shifting is performed using ffmpeg's `asetrate` and `aresample` filters:
```
asetrate=44100*ratio,aresample=44100
```
Where `ratio = 2^(semitones/12)` (the equal temperament formula).

---

### Combined BPM + Key Matching

```bash
smplgen generate track.wav --bpm 140 --key Cm --limit 100
```

When both options are specified:

1. Each segment is analyzed for both tempo and key
2. Both adjustments are calculated independently
3. Segments that can't reach the target BPM (factor out of 0.5-2.0 range) are excluded
4. For multi-segment combinations, the average adjustment is used:
   ```
   avg_pitch = sum(segment_pitches) / num_segments
   avg_tempo = sum(segment_tempos) / num_segments
   ```

---

## Energy Filtering

```bash
smplgen generate track.wav --min-energy 0.1 --limit 100
```

**How it works:**

1. **RMS Energy Calculation**: Each segment's energy is measured using Root Mean Square amplitude
2. **Threshold Filtering**: Segments below the threshold are excluded from generation
3. **Range**: 0.0 (include all) to 1.0 (only loudest segments)

This is useful for:
- Filtering out silent or near-silent segments
- Focusing on the most impactful parts of the audio
- Reducing processing time by excluding quiet intros/outros

---

## Time Range Selection

```bash
# Analyze only from 00:10 to 01:30
smplgen analyze track.wav --start-time 00:00:10 --end-time 00:01:30

# Generate samples from a specific section
smplgen generate track.wav -s 01:00 -e 02:30 --bpm 140 --limit 100
```

**Supported Time Formats:**

| Format | Example | Seconds |
|--------|---------|---------|
| `HH:MM:SS` | `00:01:30` | 90 |
| `HH:MM:SS.ms` | `00:01:30.5` | 90.5 |
| `MM:SS` | `01:30` | 90 |
| `MM:SS.ms` | `01:30.5` | 90.5 |
| `SS` | `90` | 90 |
| `SS.ms` | `90.5` | 90.5 |

**How it works:**

1. **Audio Slicing**: Only the specified portion of the audio is loaded for analysis
2. **Time Offset**: All detected segment times are adjusted to reflect their position in the original audio
3. **Processing**: Generated samples are extracted from the original audio using the adjusted timestamps

**Use Cases:**

- **Focus on specific sections**: Analyze only the chorus or verse of a song
- **Skip intros/outros**: Avoid generating samples from silent or non-musical portions
- **Reduce variation count**: By limiting the source material, you reduce the total number of possible combinations
- **Iterative workflow**: First analyze the full track, then focus generation on promising sections

**Example Workflow:**
```bash
# Step 1: Analyze the full track to find interesting sections
smplgen analyze track.wav

# Output shows segments at 00:45-01:30 are in Cm at 128 BPM

# Step 2: Generate samples from just that section
smplgen generate track.wav \
    --start-time 00:45 \
    --end-time 01:30 \
    --bpm 128 \
    --key Cm \
    --limit 50
```

---

## Examples

### Basic Generation
```bash
# Generate all possible variations (can be millions!)
smplgen generate track.wav -o ./samples

# Generate 500 random variations
smplgen generate track.wav -o ./samples --limit 500 --seed 42

# Preview without generating
smplgen generate track.wav --dry-run
```

### Production-Ready Samples at 140 BPM in C minor
```bash
smplgen generate track.wav \
    --bpm 140 \
    --key Cm \
    --min-energy 0.05 \
    --limit 200 \
    --workers 8 \
    -o ./samples_140_Cm
```

### Quick Analysis
```bash
# Analyze with stricter segment detection
smplgen analyze track.wav --min-duration 1.0 --onset-threshold 0.5
```

### Batch Processing (with shell)
```bash
for file in *.wav; do
    smplgen generate "$file" --bpm 128 --key Am --limit 50 -o "./output/${file%.wav}"
done
```

---

## Technical Details

### Segment Detection Algorithm

1. **Onset Strength Envelope**: Computed using librosa's onset detection
2. **Onset Detection**: Frames with significant energy changes are marked
3. **Segment Building**: Consecutive frames between onsets form segments
4. **Minimum Duration Filter**: Segments shorter than threshold are merged

### Key Detection (Krumhansl-Schmuckler)

The algorithm uses psychoacoustically-derived key profiles:

**Major Profile:**
```python
[6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88]
#  C     C#    D     D#    E     F     F#    G     G#    A     A#    B
```

**Minor Profile:**
```python
[6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17]
#  C     C#    D     D#    E     F     F#    G     G#    A     A#    B
```

For each of the 12 possible keys:
1. Rotate the chroma vector to align with that key
2. Correlate with both major and minor profiles
3. The key with highest correlation wins

### Pitch Shifting Mathematics

Equal temperament tuning:
```
frequency_ratio = 2^(semitones/12)

Examples:
+12 semitones (octave up)   = 2^(12/12) = 2.0x frequency
+7 semitones (perfect fifth) = 2^(7/12)  ≈ 1.498x frequency
+5 semitones (perfect fourth)= 2^(5/12)  ≈ 1.335x frequency
-12 semitones (octave down)  = 2^(-12/12)= 0.5x frequency
```

### Tempo Adjustment

ffmpeg's `atempo` filter range is 0.5 to 2.0. For larger adjustments, multiple filters are chained:
```bash
# 4x speed (2.0 * 2.0)
-af "atempo=2.0,atempo=2.0"

# 0.25x speed (0.5 * 0.5)
-af "atempo=0.5,atempo=0.5"
```

smplgen limits to single `atempo` filter (0.5-2.0 range) for audio quality.

---

## License

MIT License

## Contributing

Contributions welcome! Please ensure:
- Code passes `ruff check` and `mypy`
- Tests pass with `pytest`
- New features include tests
