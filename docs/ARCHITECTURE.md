# Architecture

```mermaid
flowchart LR
  U[Arabic or English request] --> API[FastAPI service]
  API --> G[22 external guardians]
  G --> A[Absorption: index + graph]
  A --> F[(Unified SQLite fabric)]
  F --> P[A* planner]
  P --> C[Capability registry]
  C --> X[Sandboxed execution]
  API --> PL[Pipeline composition]
  PL --> C
  X --> V[Six-criterion validator]
  V --> R[Report / dashboard]
  F --> S[Self-model]
  F --> B[Cited brief]
  F --> M[Mastery]
  API --> GUARD[Key, rate limit, body cap, headers]
  API --> OPS[Metrics, readiness, diagnostics]
  API --> EX[External expert, optional]
  API --> FB[Feedback + self-repair]
  FB --> F
  API --> IM[Immune detector + quarantine]
  IM --> F
  IM --> CO[Anonymized collective lessons]
  CO --> F
  API --> AU[Autonomy gate + reward ledger]
  API --> PR[Result-first protocol]
  PR --> P
  PR --> V
  PR --> GP[Capability-demand ledger]
  GP --> F
  PR --> DM[Decision memory]
  DM --> F
  GUARD --> SEC[Security and openness audit]
  SEC --> D[Disclosure report + SBOM]
```

## Layers

1. **Guardianship**: adapters for arXiv, OpenAlex, Semantic Scholar, Crossref,
   DataCite, PubMed, Open Library, Wikidata, World Bank, GitLab, Wiktionary,
   Nominatim, DOAJ, GitHub, Hacker News, Hugging Face, PyPI, npm,
   Wikipedia, Stack Overflow, Zenodo, and a local corpus. A dead source degrades the result; it does not
   fail the run.
2. **Expert guardianship**: optional OpenAI-compatible experts return unverified
   text candidates; they are never executed and never receive the store.
3. **Fabric**: one SQLite store for knowledge units, the concept graph,
   capability versions, an append-only event log, a source cache, a failure memo,
   a capability-demand ledger fed by protocol escalations, decision memory, and an
   allowlisted runtime-settings table with an audit trail.
4. **Planning and synthesis**: reachability proof plus A* over capability types,
   bounded capability pipelines, a 24-blueprint self-extension library, enumerative program
   synthesis, a subprocess gate, a 71-function deterministic toolbox, hybrid
   vector/BM25/PPMI-semantic retrieval with write-invalidated index caches, nDCG@k/MRR,
   a trainable Naive Bayes intent fallback, feedback-weighted A* costs, an
   allowlisted settings kernel, a read-only context packet that joins knowledge,
   capabilities, events, graph, and settings, a functional selfhood layer
   (versioned definition, bounded initiative, honest reality bridge), a cosmic
   protocol layer (protocol generation, seeded Monte Carlo, backward closure),
   a self-directed meta-curriculum, a requirement-contract ledger, a probed external-media orchestration layer, a materialization
   planner with an explicit physical boundary, a ten-domain sovereignty
   fusion audit, an explicit demand ledger, a unified transformation trace, a verified embodiment bridge, a Lean/SP1/Aave transmutation control plane, and an in-process hyper kernel
   (HRR memory, direct state bus, observer, monotonic clock)
   evaluation, a fixed retrieval benchmark,
   and a result-first protocol with up to five bounded
   escalating routes.
5. **Execution and validation**: serial/thread/process execution with measured
   speedup, bounded media header readers, encodings, JSON/CSV/table transforms,
   math/date helpers, validation checks, and graph algorithms; six scores, a
   180-day recency window, and an overclaim detector.
6. **Introspection**: a self-model that plans its own claims, lexical claim
   support, randomized property checks, confidence intervals, outcome feedback,
   and a self-repair path for broken built-in entries.
7. **Immunity and collective memory**: an online statistical anomaly score with
   a bounded quarantine and in-memory learned path hashes, plus a strict
   anonymized lesson export/import format.
   The autonomy gate checks autonomy, continuity, safety, and collective
   contribution; the reward ledger is an inspectable event score, not RL.
8. **Openness and operations**: a static scanner, licence inventory, OSV lookup,
   CycloneDX SBOM, a public disclosure report, and a threat model. API guards add
   an optional key, a per-client rate limit, a body cap, security headers, and a
   short immune quarantine;
   `/metrics`, `/ready`, and `/diagnostics` expose process health without secrets.

## Data flow

A request is consulted, absorbed, planned, executed, validated, and recorded.
The self-model and mastery table read the same event log. The security audit
reads the source tree and the dependency metadata; it never reads user data.
