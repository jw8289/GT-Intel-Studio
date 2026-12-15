# Source Policy — GT Intel Studio

## 1. Purpose and Authority

GT Intel Studio produces engineering documentaries grounded exclusively in verified manufacturer documentation, technical specifications, official press archives, and corroborated UK launch pricing records. Every factual statement in a generated script, on-screen graphic, or technical fact sheet must map deterministically to a persisted source record in SQLite (`sources` and `technical_facts` tables).

## 2. Source Priority Hierarchy

1. **Porsche Cars Great Britain (Porsche UK) Official Press Releases** — UK specification, standard equipment, factory option codes, and On-The-Road (OTR) GBP pricing.
2. **Porsche Newsroom (`newsroom.porsche.com`)** — Global press kits, model sub-pages, engineering feature articles, high-resolution press photography, technical illustrations, and official B-roll.
3. **Original International Porsche Press Kits & Technical PDFs** — Factory specification sheets (`PAG_*.pdf`), driving event press kits (`Fahrveranstaltung`), and press bulletins (`PI*.pdf`).
4. **Original UK Brochures and Price Lists** — Factory option lists, paint/interior codes, and Clubsport specification details.
5. **Official Engineering Illustrations & Photography** — Extracted from press-kit ZIP packs and embedded high-resolution PDF streams without alteration.
6. **Subsequent Manufacturer Technical Updates** — Separately dated and tagged (e.g., September 2020 PDK introduction for the 982 718 Cayman GT4) and never merged retroactively into the original launch specification.

## 3. Model & Generation Isolation Rules

- **Never confuse generations or derivatives:**
  - `982-718-cayman-gt4` (2019–2023, 3,995 cc, 420 PS / 309 kW) MUST NEVER receive imagery, telemetry, or specifications from:
    - `981-cayman-gt4` (2015–2016, 3,800 cc, 385 PS)
    - `982-718-spyder` (roadster body style, distinct rear aerodynamics and top speed)
    - `718 Cayman GT4 Clubsport` (competition track-only race car)
    - `982-718-cayman-gt4-rs` (2022–2025, 500 PS, 9,000 rpm, PDK-only, side intakes)
    - `718 Cayman GT4 e-Performance` (all-electric concept)
- Every downloaded asset is classified by `model_slug`, `generation_code`, `model_year`, `transmission_variant`, and `technical_subject`. Rejected or ambiguous assets are quarantined (`permission_status = 'rejected_wrong_model'`).

## 4. Provenance, Permissions & Copyright

- The project owner confirms permission to use official Porsche press material for this non-official engineering documentary archive.
- GT Intel Studio MUST NOT imply that GT Intel is an official Porsche publication or endorsed by Dr. Ing. h.c. F. Porsche AG or Porsche Cars Great Britain Ltd.
- Every asset record stores: `asset_id`, `original_filename`, `source_url`, `publication_date`, `download_date`, `manufacturer`, `model_slug`, `generation_code`, `model_year`, `asset_type`, `technical_subject`, `dimensions_or_duration`, `copyright_attribution`, `permission_status`, `sha256`, `phash`, `duplicate_of_asset_id`, `relevant_chapters`, and `quality_score`.
- Original manufacturer files are preserved **unmodified** in `data/sources/` and `data/assets/originals/`. All production crops, scales, and colour-graded derivatives are stored separately in `data/assets/derived/`.

## 5. Untrusted Data & Security Controls

- All fetched HTML, PDFs, ZIPs, and JSON metadata are treated as untrusted external input.
- Embedded prompt-like directives inside downloaded documents are ignored by deterministic extractors and LLM sanitation layers.
- Downloads are restricted to an allowlisted domain register (`newsroom.porsche.com`, `christophorus.porsche.com`, `press.porsche.co.uk`, `media.porsche.com`).
- Archive extraction strictly enforces ZIP-slip path normalisation, uncompressed size caps, and file-type allowlists (`.jpg`, `.jpeg`, `.png`, `.tif`, `.tiff`, `.svg`, `.pdf`, `.mp4`, `.mov`, `.wav`).
