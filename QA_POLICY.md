# Quality Assurance Policy — GT Intel Studio

## 1. Adversarial QA Architecture

Agent 9 (Adversarial Quality Assurance) runs as an independent verification gate after master assembly and before a documentary can transition to `READY_FOR_REVIEW` or `APPROVED`. Agent 9 does not share prompt context with Agent 4 (Scriptwriter) or Agent 5 (Director).

> [!IMPORTANT]
> Automated QA verification provides structured, reproducible evidence checks against the local source database and FFmpeg/FFprobe media telemetry. **Automated QA does NOT guarantee complete factual accuracy**; final editorial and legal sign-off remains a mandatory human step (`APPROVED`) prior to any publication.

## 2. Automated Verification Checks

### A. Factual & Source Grounding Checks
- **Citation completeness (`FACT_MISSING_SOURCE`):** Every factual narration paragraph and technical graphic datum must link to at least one `fact_id` and `source_id`.
- **Specification accuracy (`SPEC_MISMATCH`):** Numeric values spoken or displayed (power PS/kW/bhp, torque Nm, displacement cc, bore/stroke mm, compression ratio, DIN/EU weight kg, 0–100 km/h, Vmax km/h, downforce %, UK OTR GBP) are cross-checked against `technical_facts`.
- **Unit & standard preservation (`UNIT_CONFUSION`):** Verify PS vs bhp vs kW and DIN vs EU unladen weight are never conflated.
- **Launch vs PDK separation (`TRANSMISSION_CONFLATION`):** For the 2019 982 718 Cayman GT4 pilot, verify manual launch specs (420 Nm, 0–100 km/h 4.4 s, 304 km/h, 1,420 kg DIN) are never silently replaced by or merged into 2020 PDK specs (430 Nm, 0–100 km/h 3.9 s, 302 km/h, 1,450 kg DIN) outside explicitly dated PDK comparison segments.
- **Model isolation (`MODEL_CONTAMINATION`):** Flag any asset or text snippet referencing 981 GT4, 718 Spyder, GT4 Clubsport, or GT4 RS without explicit comparative context.
- **Conflict resolution (`UNRESOLVED_CONFLICT`):** Block release if conflicting manufacturer figures (e.g., June 2019 >10s Nordschleife claim vs July 2019 12s Nordschleife press-kit refinement) lack an explicit resolution note.

### B. Visual & Media Checks
- **Attribution & permissions (`MISSING_ATTRIBUTION` / `UNVERIFIED_PERMISSION`):** All used assets must have verified permission status and credit lines in `credits.txt`.
- **Visual repetition (`EXCESSIVE_REPETITION`):** Flag consecutive scenes reusing the same original asset ID or total reuse exceeding configured threshold.
- **Image quality & aspect (`LOW_RES_ASSET` / `CROPPED_DRAWING`):** Flag source images below minimum threshold (`< 1200px` wide for 4K pan/zoom without vector fallback) or engineering drawings with edge clipping.
- **Media integrity (`BLACK_FRAMES` / `FROZEN_FRAMES` / `MISSING_OUTPUT`):** FFprobe + FFmpeg `blackdetect` and `freezedetect` across rendered outputs (4K, 1080p, 720p).

### C. Audio & Subtitle Checks
- **Loudness compliance (`AUDIO_LOUDNESS_OUT_OF_RANGE` / `AUDIO_CLIPPING`):** FFmpeg `ebur128` verification targeting `-14.0 LUFS` (±1.0 LU) integrated loudness and true peak `<= -1.0 dBTP`.
- **Audio coverage (`MISSING_AUDIO`):** Verify zero silent gaps exceeding chapter transition tolerances.
- **Subtitle alignment (`SUBTITLE_MISMATCH`):** Verify SRT and WebVTT timestamps fall strictly within scene/master duration, contain non-overlapping cues, and match narration text.
- **Chapter alignment (`CHAPTER_TIMING_ERROR`):** Verify `chapters.txt` and storyboard chapter boundaries align with rendered audio/video keyframes.

## 3. Severity & Bounded Correction Loop

- **CRITICAL:** Factual/spec error, unit or Manual/PDK conflation, wrong model asset, unverified permission, missing/corrupt output, audio clipping (`> -1.0 dBTP`), black/frozen frames, or missing narration. **Blocks `READY_FOR_REVIEW` transition.**
- **WARNING:** Minor pacing variance, image reuse near threshold, subtle loudness drift (> ±1.0 LU within ±2.0 LU), or optional metadata omission.
- Failed scenes are automatically routed back to the responsible worker (`CORRECTING_DEFECTS`) with a bounded retry limit (`max_defect_retries = 3`). If critical defects remain after retries, production transitions to `FAILED` with full evidence in `qa-report.html`.
