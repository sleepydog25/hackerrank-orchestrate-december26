# Phase 3 integrated draft report

Run: `20261212T175553.419507Z`. Output SHA-256: `30a0ccaba1955fb504d9163d8b167654f129eccfedae20e642d936d662cad8ce`. The draft lives in `code/evaluation/phase3_integrated/`; it is not the repository-root submission CSV.

## Verified results

- Explicit CPython 3.15.3: 85/85 tests pass. Sample API/evaluator: 37/37 core PASS, 270/270 worked candidate metrics checked. All 37 samples still require semantic review.
- Integrated scored draft: 500 parsed records, 500 unique and complete IDs, no execution fallback, 9,020 ordered factual trace events. CSV header, JSON arrays, finite numbers, budget equations and funded metric gates passed structural validation. Manifest output/trace hashes match actual bytes.
- 498 draft cases allocate some money. 172 have a proposed comparison; many are deliberately marked unpriced. 96 have at least one recorded completed comparison. These counts are coverage, not semantic quality scores.
- Dataset hashes match the Phase 2 baseline for all 131 supplied files. No dataset file was changed. No runtime LLM/API call occurred.

## Changes and evidence

- Phase 3B introduced `decision_policy.py`: narrowly parsed signed per-ad contribution terms, publication/effective date check for question terms, minimum confirmed outcome rule, and a single complete-block enumerator. It uses the currently visible signed ad limit and floor-projected whole outcomes; it does not spend a fraction of an indivisible quote. Representative scored cases 36/44/54/59/63/145/245 changed from baseline zero or split spending to one complete booking. These are draft diagnostics, not official answer assertions.
- Phase 3C introduced `reasoning.py`: funded-cohort historical counts/spend, one additional adverse event, percentage-point cushion, one reversed outcome value when supplied, and compatible same-ad cross-scope pooled counts/rates. A proposed test names two arms, one varied factor, fixed audience/placement/offer/CTA/spend and a settled primary-plus-secondary decision rule. Pricing and timing fields are emitted only when recognizable evidence is present; unknown details remain unpriced.
- Phase 3D inspected one actual CHAGEE still JPEG. It depicts a single branded iced milk tea in a tilted frame, an orange swatch and handwritten tiramisu/Da Hong Pao text. The first image of two differently named carousel sets has identical SHA-256 `951577ec4a09c80896815c7ecc31426eec6dad24ec2edc789a2f4c88dbdb4578`. `media_observations.json` caches only that verified byte-identical observation; tool retrieval checks the hash before citation.

## Material limitations for Phase 4 and further decision work

The draft does not yet establish complete question-specific semantics. The signed policy recognizes narrow wording and treats complete bookings as one-block alternatives; other discrete, priority, minimum and cross-candidate constraints remain unsupported. The generic greedy core is not a general integer optimizer. Some ad-specific economics may be in prose formats that the parser does not recognize. Financial terms selected from ad limits use both effective and publication cutoffs; quote precedence still needs independent adversarial review.

The proposed-test generator is conservative but generic. It does not reliably extract every price, sample-size constraint, fee, sequential arm schedule or result deadline from prose. Its `fits_deadline` is omitted unless both start and durations are identified. The completed comparison module reports both arms but does not fully evaluate causal validity, peer comparability or every cross-scope arm. Cross-scope pooling requires compatible selected review windows, but broader cohort comparability needs review.

No video decoder (ffmpeg/ffprobe, Pillow, cv2) was available on the checked PATH/interpreter. Video content and audio were not inspected; segment engagement alone cannot justify a visual timestamp claim. Other images/carousel frames and peer media were not inspected. No peer benchmark is asserted from incompatible campaign records. These are unresolved Phase 3D items, not fabricated observations.

The independent evaluator remains sample-only. A Phase 4 owner must independently verify all 500 scored cases, exact citations, current signed terms, discrete optimization, experiment cost/timing, media claims and question responses. `evaluation/evaluation.md` and `usage_report.md` remain placeholder status files until the final scored run. Do not package or submit this draft.
