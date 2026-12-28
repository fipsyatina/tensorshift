# Third-party notices and source provenance

[Apache-2.0](LICENSE) is the license selected for original TensorShift contributions within the rights of their respective authors. It grants no rights to third-party marks or separately obtained software. Historical copies retain their original contents and notices.

## What travels with the source

| Material | Origin and boundary |
|---|---|
| Synthetic orders, tests and reports | [orders-gen-v1](src/tensorshift/evaluation/dataset.py) produces the [500 cases](datasets/orders-v1/manifest.json) with seed 13217. The [ten smoke outcomes](fixtures/smoke/expected.jsonl) form a separate fixture. The simulation traces, study summaries and receipts document project experiments. |
| Diagrams and recordings | [Figure sources](docs/figures/) use project data, SVG primitives and system font names. [The recorder](scripts/record-demo.py) writes asciicast v2 events and its own HTML viewer. No external player, font file or chart library is bundled. |
| Dashboard | [Operations layout and SQL](scripts/dashboard-design.py) generate the [operations dashboard](ops/grafana/dashboards/operations.json). The [overview](ops/grafana/dashboards/overview.json) is a separate Prometheus configuration. Only the [measurements](reports/operations/ui/evidence.json), configuration and textual references remain. P02 omits 14 branded screenshots and the entire rc1 source archive that embeds them. |
| Historical artifacts | [Evidence inventory](evidence/) covers the original 1.0.0rc1 sdist and wheel, plus R04 records. The checksums still name the withheld source archive. The [research snapshots](docs/provenance/README.md#archived-members) retain their original code, protocols and metadata. These are archival records. No separate package release or retroactive license assignment is implied. Check redistribution rights for each artifact independently. |

**Dashboard references.** Grafana and its logo are trademarks of Grafana Labs. The name identifies the software used with the dashboard definitions and in historical measurements. Technical identifiers preserve configuration paths and test behavior. The [software license](https://github.com/grafana/grafana/blob/v13.4.1/LICENSE) and [trademark policy](https://grafana.com/trademark-policy/) have different scopes. No permission, endorsement, sponsorship or affiliation is claimed. Interface images and the source archive containing them are excluded.

Other product names identify dependencies, tested versions or compatible interfaces. Their owners retain their respective rights. Review applicable permissions and attribution requirements before redistribution, including those for text references in immutable records.

## Software obtained separately

The [Python inventory](docs/provenance/python.csv) lists every registry entry in the two locks. The source archive includes dependency declarations. It contains no vendored Python distributions, database binaries, browser, monitoring server, Go toolchain, model weights or inference runtime. [Inventory notes](docs/provenance/README.md) identify sources, versions, obligations to revisit before bundling, and limits of the metadata.

The optional client connects to TensorShift over local HTTP. The R08 [renderer probe](integrations/multica_live/renderer.py) builds on code from [Multica](https://github.com/multica-ai/multica) supplied separately at probe time. Multica copyright 2025–2026 Index Labs (Hong Kong) Limited. Its [complete license](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/LICENSE) includes additional terms beyond Apache-2.0. Preserve the [upstream notices](https://github.com/multica-ai/multica/blob/dad07aea69281849c9e246d4369ef70f0bfc2236/NOTICE) and review all conditions before distributing any upstream code, derivative or compiled probe. None of those upstream files or builds are bundled here.

No inherited Apache NOTICE file was found in the included archives. This document records provenance without introducing a separate project NOTICE. Recheck that decision if the included materials change.
