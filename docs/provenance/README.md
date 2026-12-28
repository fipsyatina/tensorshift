# Source and dependency inventory

This source snapshot preserves the P02 dependency audit of 2026-12-28. See the [scope and notices](../../THIRD_PARTY_NOTICES.md) before redistribution.

## Scope of the source license

The [English license file](../../LICENSE) matches the [ASF text](https://www.apache.org/licenses/LICENSE-2.0.txt) byte for byte, including its example appendix. SHA-256 is `cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30` for 11,358 bytes. The [license terms](https://www.apache.org/licenses/LICENSE-2.0) and [repository guidance](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/licensing-a-repository) describe the source license and its presentation on GitHub. The selection applies only to original contributions that the contributor has authority to license. A license file or automated detection cannot establish the provenance of individual files.

The [root metadata](../../pyproject.toml) and [bridge metadata](../../integrations/multica/pyproject.toml) remain frozen. Neither declares a distribution license. The archived [review](../../reports/release/review.md) describes the decision at rc1. A fresh wheel build may include current license files automatically. Keep it separate from historical evidence. A package license declaration requires an approved future change and a new freeze.

## Python dependency audit

[python.csv](python.csv) uses one row per registry package per lock. All are fetched separately. The two editable local projects are TensorShift 1.0.0rc1 and ts-multica 0.1.0.

| Lock | Runtime | Development only | Registry total | Local metadata | Other platforms |
|---|---:|---:|---:|---:|---:|
| [Root](../../uv.lock) | 32 | 23 | 55 | 52 | 3 |
| [Bridge](../../integrations/multica/uv.lock) | 30 | 12 | 42 | 40 | 2 |

There are 69 distinct name/version pairs. Runtime includes transitive dependencies reachable from the project, even through platform markers and selected extras. Development covers the remainder reachable from the dev group. Both locks provide exact artifact URLs and hashes. The CSV links each distribution to its versioned project page.

The root installation agreed with all 53 rows of the [historical inventory](../../reports/release/licenses.csv), including the local project. The [historical advisory response](../../reports/release/dependency-audit.json) recorded zero vulnerabilities and zero adverse statuses among 55 audited packages. It provides no current assurance or separate bridge audit.

Terms come from matching installed distribution metadata, with classifier spellings normalized. For uninstalled conditional entries, the published version metadata matched the locked wheel digests. These comprise [colorama 0.4.6](https://github.com/tartley/colorama/blob/0.4.6/LICENSE.txt) in both locks, [httpx2-jsfetch 1.0](https://pypi.org/pypi/httpx2-jsfetch/1.0/json) and [tzdata 2026.6](https://github.com/python/tzdata/blob/2026.6/LICENSE) in the root, and [pywin32 312](https://pypi.org/pypi/pywin32/312/json) in the bridge. The last reports PSF metadata while [Win32](https://github.com/mhammond/pywin32/blob/b312/win32/License.txt) and [COM](https://github.com/mhammond/pywin32/blob/b312/com/License.txt) include component terms. Review the exact Windows wheel before any bundling.

The CSV's final column is a review aid for a **future bundle**. Check upstream texts, transitive native libraries and notices in that exact build.

- **Retain** copyright, permission or conditions and disclaimers as applicable. Respect non-endorsement clauses. MIT-0 omits the MIT attribution condition.
- **PSF** review the license chain and modification summary requirements. **Apache** carry the license, applicable notices and change annotations under [section 4](https://www.apache.org/licenses/LICENSE-2.0). Apply both sides of `AND` and document the choice for `OR`.
- **MPL** review covered files, notices and source availability for certifi and pathspec under [MPL 2.0](https://www.mozilla.org/en-US/MPL/2.0/). **LGPL** review the psycopg family, license copies, source availability, replacement or relinking and binary dependencies under [LGPL 3.0](https://spdx.org/licenses/LGPL-3.0-only.html).

## Other separately obtained tools

| Purpose | Versions, provenance and terms |
|---|---|
| Build | [CPython 3.13.18](https://github.com/python/cpython/blob/v3.13.18/LICENSE) carries the PSF license chain. uv 0.14.0 offers [MIT](https://github.com/astral-sh/uv/blob/0.14.0/LICENSE-MIT) or [Apache-2.0](https://github.com/astral-sh/uv/blob/0.14.0/LICENSE-APACHE). The bridge pins [uv_build 0.14.0](https://pypi.org/project/uv-build/0.14.0/) with the same choice. The root allows `>=0.9,<0.15` outside its dependency lock. |
| Workflow | [checkout v7.0.1](https://github.com/actions/checkout/blob/3d3c42e5aac5ba805825da76410c181273ba90b1/LICENSE) and [setup-uv v10.4.2](https://github.com/astral-sh/setup-uv/blob/36300bab3f61b84e19f32b6bd26b7897f3c7e951/LICENSE) declare MIT. The [workflow](../../.github/workflows/check.yml) references specific commits. |
| Database and monitoring | [PostgreSQL 16.16](https://www.postgresql.org/about/licence/) uses the PostgreSQL License. [Prometheus 3.17.0](https://github.com/prometheus/prometheus/blob/v3.17.0/LICENSE) and [OpenTelemetry Collector 0.167.0](https://github.com/open-telemetry/opentelemetry-collector/blob/v0.167.0/LICENSE) use Apache-2.0. [Grafana OSS 13.4.1](https://github.com/grafana/grafana/blob/v13.4.1/LICENSE) uses AGPLv3. The [historical capture measurements](../../reports/operations/ui/evidence.json) used Chrome 159.0.8154.113 under [browser terms](https://www.google.com/chrome/terms/). Image layers and browser components are outside this review. |
| Optional inference | The [smoke record](../../reports/local-smoke/README.md) identifies Qwen2.5 0.5B Q4_K_M by full digest. The [publisher](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct) identifies Apache-2.0. [Ollama 0.40.26](https://github.com/ollama/ollama/blob/v0.40.26/LICENSE) and the [llama.cpp revision](https://github.com/ggml-org/llama.cpp/blob/868803eb5/LICENSE) declare MIT. Only the observations, configuration and probe code are here. |
| Optional integration | [R08](../../reports/r08/report.md) identifies [Codex 0.180.0-alpha.5.1](https://github.com/openai/codex/blob/rust-v0.180.0-alpha.5.1/LICENSE) under Apache-2.0, [Go 1.27.5](https://github.com/golang/go/blob/go1.27.5/LICENSE) under BSD-3-Clause and the [Multica revision](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/LICENSE) under custom terms on hosting, embedding, branding, attribution and redistribution. |

## Archived members

The [rc1 acceptance record](../../evidence/rc1/acceptance.json) identifies the release-era inputs. The wheel has 50 Python modules matching both the sdist and current source, plus four metadata files and twelve directory entries. The sdist has 53 regular files. The separate 264-file rc1 source archive and 14 original dashboard captures are withheld. Its digest remains in the historical checksums. The retained wheel and sdist carry project modules and packaging metadata. The presence of these archives as evidence does not establish a separate right to redistribute them or change the terms in effect when they were built. No locked third-party package is included as a library.

The four source ZIPs match their corresponding repository files. [R04](../../reports/predictive-v2/source.zip) has 63 files. [R05 allocation](../../reports/r05/allocation/source.zip) and [R05 spikes](../../reports/r05/spikes/source.zip) have 17 and 18 and each embeds R04. [R07](../../reports/r07/source.zip) has 15, including the spikes ZIP. These counts include a nested ZIP once per direct occurrence. [Restoration](../../evidence/README.md) also reuses historical synthetic JSON and compressed event records. Preserve the original digests.
