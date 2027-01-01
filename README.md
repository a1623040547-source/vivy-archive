# Archive

Open **Applications → Archive** in Vivy to read *How to Build a Cookbook*. No separate installation, account, or binding is needed. The first book is bundled for offline reading. Legacy standalone installations keep their own data. Do not remove them if you still need those notes.

**Offer this book to agents** defaults to off. When enabled, the Archive lookup action returns public references, never private practice notes. Turning access off leaves the reader available.

## Editions

Run `python3 edition.py` after reviewing the book and its sources. Commit the data bundle to this repository's dev branch. The host includes a fallback edition at its pinned commit. The `refresh_book` action checks the official data file over HTTPS on request. A later compatible edition replaces the cached copy atomically. The reader loads it on next open. No executable code or host update is involved.

## Offline preflight

Before evaluation, run `python3 preflight.py config.json` and keep its output as the run's `snapshot`. Specify immutable identifiers for `model`, `environment`, `tools`, `strategy`, `budget`, `family` and `benchmark`. Map opaque case IDs to expected chapter IDs in `cases`, using empty lists for negative controls. Keep prompts and personal data out of the report.

Keep the `budget` identifier and freeze total caps under `limits`, for example `{"input_tokens":12000,"elapsed_ms":90000}`. Both must be positive integers. Charge each case once for all evaluation work, including both arms, retrieval, workers, retries and apportioned setup. Count negative controls and unobserved cases too. The gate sums recorded costs across the batch. Equality is allowed. Unbound historical reports remain readable but cannot qualify. A used selection must report nonzero input tokens. This offline check does not meter a provider or interrupt a running evaluation.

For an optional smaller treatment, freeze `strategy` as `method-v1`. Run `python3 preflight.py config.json --method provenance` with the selected unit ID. Pass the exact stdout bytes as guidance. This view contains applicability, method and a reminder to rely on task evidence. It excludes examples, references, replay data and verification details. For each used selection record `method_refs` as the SHA-256 digests of the actual guidance bytes in `selected` order. The snapshot binds these digests. The check cannot independently verify what the model received. Treat this as a new evaluation strategy and keep earlier reports separate.

Run `python3 preflight.py config.json run.json` against the target checkout. The run contains the saved snapshot and a list of cases with costs, observations and optional paired artifact grades. If present, `used` must be a JSON boolean. A true value requires a valid, nonempty selection, even on negative controls. A verified loss on an observed, explicitly used but unbound selection still counts. For each used selection, store both outputs next to the run file under `artifacts/<sha256>`. Each `ref` must be the lowercase SHA-256 of a distinct, nonempty file. The check verifies content identity, while independent reviewers grade the outputs. See `tests/test_preflight.py` for the format. A changed profile, incomplete coverage, invalid selection or lack of paired gains yields `skip`. Only gains with at least one relevant selection count toward qualification. All losses count. Selection needs at least 80% precision and 50% recall with at most 10% negative errors. These are screening thresholds only. A passing run goes to independent review and never enables access.

## Development

Run `python3 -m unittest discover -s tests` and check the native module through the pinned Vivy build. The standalone Android scripts and probe are legacy fixtures only. Never replace the compiled application manifest with their output.

[MITNC-1.0](LICENSE) applies to original work. Linked publications remain subject to their respective terms.
