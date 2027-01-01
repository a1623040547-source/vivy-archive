# Archive

Archive is an optional Android reader and reference provider for Vivy. The first edition, **How to Build a Cookbook**, follows a slow list from expert observation to a reproducible SQLite experiment. Each chapter links its sources, limits and related decisions.

The book ships with the app. Readers can add a private practice note per chapter. Notes retain the edition they concern and survive compatible updates. Removing the app deletes them. Archive does not import a personal model or send notes to agents.

## Read or query the book

Install the [signed reader](https://github.com/a1623040547-source/vivy-archive/releases/latest) from **Applications → Archive** or GitHub. Android 10 or later is required. Debug builds have a different signing identity. Preserve their notes before switching. Reading works offline. Links to sources open in a browser. **Offer this book to agents** is off by default. Turning it on exposes a public, read-only lookup service in an isolated Android process. Turning it off removes the endpoint for new requests.

To use the service in Vivy, verify the app identity, bind the app and save the following project Routine as `.routine/cookbook.json`. Review it in Skill Creator. The version number must match the installed build.

```json
{
  "description": "Find evidence and checks for authoring a professional Cookbook.",
  "prompt": "Pass a short query as stdin. Use a returned unit ID for its evidence and checks.",
  "jni": "archive@11/cookbook"
}
```

The provider accepts a phrase such as `recent notes slow to open` or an exact ID such as `experiment`. A phrase returns up to three lexical matches. A symptom can match across intervening words when its required concepts occur together. For example, slow access to a list requires a collection, a read operation and a delay. An ID returns one decision with limits, checks and citations. If a result includes a replay reference, pass it as the next input. For example, `experiment/replay` returns the SQLite fixture, controls and reference measurements. Reading a fixture never runs it. Check the inner status for `no_match`, `empty_query`, `query_too_long`, `over_budget` or `unavailable`. A transport receipt alone says nothing about relevance. No model or network request runs during lookup.

A substantial excerpt from a chapter title or card field can also find that chapter. This checks shared words within one field. It does not establish that the chapter applies to a new task.

## Offline preflight

Before evaluation, run `python3 preflight.py config.json` and keep its output as the run's `snapshot`. Specify immutable identifiers for `model`, `environment`, `tools`, `strategy`, `budget`, `family` and `benchmark`. Map opaque case IDs to expected chapter IDs in `cases`, using empty lists for negative controls. Keep prompts and personal data out of the report.

Keep the `budget` identifier and freeze total caps under `limits`, for example `{"input_tokens":12000,"elapsed_ms":90000}`. Both must be positive integers. Charge each case once for all evaluation work, including both arms, retrieval, workers, retries and apportioned setup. Count negative controls and unobserved cases too. The gate sums recorded costs across the batch. Equality is allowed. Unbound historical reports remain readable but cannot qualify. A used selection must report nonzero input tokens. This offline check does not meter a provider or interrupt a running evaluation.

For an optional smaller treatment, freeze `strategy` as `method-v1`. Run `python3 preflight.py config.json --method provenance` with the selected unit ID. Pass the exact stdout bytes as guidance. This view contains applicability, method and a reminder to rely on task evidence. It excludes examples, references, replay data and verification details. For each used selection record `method_refs` as the SHA-256 digests of the actual guidance bytes in `selected` order. The snapshot binds these digests. The check cannot independently verify what the model received. Treat this as a new evaluation strategy and keep earlier reports separate.

Run `python3 preflight.py config.json run.json` against the target checkout. The run contains the saved snapshot and a list of cases with costs, observations and optional paired artifact grades. If present, `used` must be a JSON boolean. A true value requires a valid, nonempty selection, even on negative controls. A verified loss on an observed, explicitly used but unbound selection still counts. For each used selection, store both outputs next to the run file under `artifacts/<sha256>`. Each `ref` must be the lowercase SHA-256 of a distinct, nonempty file. The check verifies content identity, while independent reviewers grade the outputs. See `tests/test_preflight.py` for the format. A changed profile, incomplete coverage, invalid selection or lack of paired gains yields `skip`. Only gains with at least one relevant selection count toward qualification. All losses count. Selection needs at least 80% precision and 50% recall with at most 10% negative errors. These are screening thresholds only. A passing run goes to independent review and never enables access.

### Check an installed package

Generate a selector with `python3 preflight.py config.json --selector` in the evaluated checkout. Give the caller only that query string, bound to the exact model, task family, budget, tools, benchmark and book build. Send it as Routine stdin after enabling the service. Only `status=reviewed` with `strategy=method-v1` indicates a reviewed option. Treat missing, stale or unrecognized replies as off. The caller must check its current configuration before reusing a selector. Archive cannot inspect the caller’s model.

No profiles are approved yet. Independent reviewers can pin a passing report’s `profile_key(report)` under `APPROVED` in preflight.py, keyed by a local directory containing config.json, run.json and artifacts. Packaging rechecks the run and ships only opaque selector keys and strategy names. A review does not turn on automatic retrieval.

For explicit reading, `provenance/method` returns the compact method. Use the decoded `payload` string as UTF-8 without reformatting and compare its SHA-256 against the frozen method reference. Reading a method is not evidence of approval.

## Development

The packer compares the published source bindings and SQLite claims against `books/cookbook.review.json`. Recheck the original publications and replay the reference fixture before updating this record. The offline check cannot detect changes on a publisher’s website.

Use JDK 17+, Python 3, Android SDK 36 with Build Tools 36.0.0, and the standard local Android debug keystore. Set `ANDROID_HOME` and select an isolated Android 10+ test device with `ANDROID_SERIAL`.

```sh
python3 -m unittest discover -s tests
./build.sh
adb install -r build/Archive-debug.apk
./build.sh probe
adb install -r build/Probe-debug.apk
adb shell am start -S -n dev.vivy.probe/.Probe
adb logcat -d -s ArchiveProbe:I
```

Expect `disabled` before enabling access, `PASS all` after enabling it, and `disabled` after revocation. The probe uses Android IPC directly. It does not measure agent judgment or validate Vivy approval. Debug builds are for local testing only.

[MITNC-1.0](LICENSE) applies to original work. Linked publications remain subject to their respective terms.

For a release, set `REVISION`, `ARCHIVE_KEYSTORE` and `ARCHIVE_STORE_PASS_FILE` outside the repository and run `./build.sh release`. Review the signed APK and copy `build/skill.json` to `application/skills/archive/skill.json` before tagging. Publish only the matching APK.
