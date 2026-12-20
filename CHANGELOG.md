# Changelog

## 0.1.4

- Keep independent header schemas for multiple THEAD blocks separated by body data, while preserving adjacent multi-level THEAD blocks.
- Recognize structurally supported multi-row TH header transitions inside table bodies instead of interpreting lower header rows as records.
- Add four regression tests covering both transitions, adjacent headers, multiple sections, footnotes and Compact round-trip.

## 0.1.3

- Infer local column-header transitions without explicit scope when an inherited TH rowspan and aligned adjacent TD rows provide structural evidence.
- Preserve existing row context and conservative fallback for ambiguous TH data; add regression coverage for repeated local transitions and Compact round-trip.

## 0.1.2

- Refactor the monolithic core into private modules for DOM handling, span grids, header paths, schema inference, semantic context, records and serialization.
- Preserve existing algorithms, public APIs, CLI behavior, dependencies and serialization formats. Keep `h_rots._core` as a compatibility facade.
- Add compatibility regression tests and update developer documentation.

## 0.1.1

- Align architecture documentation with the actual priority-based structural inference, contextual integration, FullPath and Compact implementation.
- Update manuscript evaluation inventory to 722 conditions and 329,562 logical QA response records; link the research branch for detailed supplementary evidence and limitations.
- Document project contributor roles.
- Refresh installation instructions and release verification steps.
- Bump package version to 0.1.1. No changes to the research core, public API, CLI behavior (apart from the reported version), dependencies, or serialization formats.

## 0.1.0 (initial release)

- Package the frozen H-ROTS research core for Python 3.10+.
- Add record parsing, FullPath/Compact serialization, Compact decoding and CLI.
- Add regression tests, distribution build checks and PyPI Trusted Publishing workflow.
- No change to the underlying research algorithm.
