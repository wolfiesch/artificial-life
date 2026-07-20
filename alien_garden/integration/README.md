# Cross-project integration

This directory will own the future versioned boundary between Alien Garden and
the root metric-red-team/ALife Lab project.

No integration code exists yet. The first contract should describe, without
depending on either project's private modules:

- experiment and run identity;
- state shape, numeric type, and channel meanings;
- simulation time and saved-step mapping;
- world and creature parameters;
- state, event, and configuration hashes;
- source revision and backend provenance;
- optional scientific events with declared semantics;
- optional render hints that do not define the scientific state.

Alien Garden should write that artifact. ALife Lab and metric evaluators should
consume it through explicit adapters. Neither side should infer channel meaning
from a palette, filename, or array position that was not declared.
