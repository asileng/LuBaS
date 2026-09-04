# LUNOTIC Core Features

This package separates LUNOTIC's two primary capabilities behind small, stable Python classes. It is a façade over the current prototype code, not a replacement for the research implementations.

The repository contains two parallel, intentionally isolated debate-graph products:

- The existing LuBaS twelve-step JSON/argument-mining graph is for **short-term debate-competition clash analysis** and remains under `argument-mining/` with its existing schema.
- The new `InteractiveDebateGraphBuilder` graph is for **long-form debate interactive statistics** and uses its own `propositions`/`relations`/`opposite_pairs` input and `support`/`attack` output.

These products must not mix schemas or overwrite one another's artifacts. Any future connection must use an explicit boundary or conversion layer.

## 1. LTP Discourse Analysis

`LTPDiscourseAnalyzer` accepts speaker utterances and returns sentence-level semantic dependency and transitivity results. By default it delegates to `unified_transitivity_pipeline.analyze_transitivity`, preserving the current LTP implementation.

```python
from lunotic_features import LTPDiscourseAnalyzer, Utterance

analyzer = LTPDiscourseAnalyzer(custom_words=["LUNOTIC"])
results = analyzer.analyze([
    Utterance(speaker="Affirmative", text="人工智能可以提高学习效率。"),
    Utterance(speaker="Negative", text="但它也可能削弱独立思考。"),
])
```

Typical output fields include `sentence_length`, `complexity`, `process_types`, `roles`, and `sdp_graph`.

The LTP dependency is lazy-loaded. Graph-only consumers do not need to import the heavyweight NLP stack.

## 2. Interactive Debate Graph (Long-form Debate Statistics)

`InteractiveDebateGraphBuilder` deterministically converts speeches plus proposition extraction results into the **long-form debate interactive-statistics graph**. Proposition extraction stays separate and can come from an LLM extractor, a rules engine, or manually prepared JSON. This is a separate product from the existing LuBaS short-term debate-competition twelve-step graph.

```python
from lunotic_features import InteractiveDebateGraphBuilder, Speech

speeches = [
    Speech(id="S1", speaker="Affirmative", content="AI improves learning."),
    Speech(id="S2", speaker="Negative", content="AI harms independent thought."),
]
extraction = {
    "propositions": [
        {"id": "P1", "text": "AI improves learning"},
        {"id": "P2", "text": "AI does not improve learning"},
    ],
    "relations": [
        {"speech_id": "S1", "proposition_id": "P1"},
        {"speech_id": "S2", "proposition_id": "P2"},
    ],
    "opposite_pairs": [["P1", "P2"]],
}

graph = InteractiveDebateGraphBuilder().build(speeches, extraction)
payload = graph.to_dict()
```

`payload` contains `topic`, `nodes`, and `edges` for this long-form graph. It intentionally does not claim compatibility with the existing LuBaS twelve-step argument-mining artifacts.

## Boundary Between the Features

```mermaid
flowchart LR
    SpeechInput[Debate utterances] --> LTP[LTPDiscourseAnalyzer]
    LTP --> Discourse[SDP roles / process types / complexity]

    SpeechInput --> ShortGraph[LuBaS twelve-step graph]
    ShortGraph --> ShortArtifacts[Short-term competition clash analysis]

    SpeechInput --> Extractor[Proposition extractor]
    Extractor --> Builder[InteractiveDebateGraphBuilder]
    Builder --> LongGraph[Long-form interactive statistics graph]

    ShortGraph -. existing schema boundary .- LongGraph
    Discourse -. explicit future conversion only .-> LongGraph
```

- **LTP discourse analysis** answers: how is each utterance linguistically structured?
- **LuBaS existing twelve-step graph** answers: how do speakers clash in a short-term debate competition?
- **New interactive debate graph** answers: how do propositions and support/attack relations accumulate across a long-form debate for interactive statistics?
- The two graph products are parallel and isolated: schemas, artifacts, and renderers must remain distinct.
- A future integration, if needed, must use an explicit boundary/conversion layer; it must not mix schemas or overwrite outputs.

## Current Prototype Integration

- Existing LTP implementation: `unified_transitivity_pipeline.py`
- Existing LuBaS short-term competition graph and artifacts: `argument-mining/` (twelve-step JSON and current visualizations)
- New long-form interactive-statistics façade: `lunotic_features/`
- The two graph products are intentionally parallel and isolated; this PR does not merge their schemas or replace either artifact set.
- Runtime assumption: local-first prototype on one developer machine
- External LLM/ASR keys remain private internal configuration, but must be treated as exposed-risk credentials and rotated/replaced before repository publication

## Repository Publication

Do not publish the repository until secrets and generated/private artifacts have been reviewed. At minimum:

1. Rotate any hardcoded API keys before upload.
2. Keep real values in ignored environment files; commit only `.env.example` placeholders.
3. Review `backend/.env`, `LLMconfig.txt`, generated uploads, PDFs, databases, and model outputs.
4. Confirm the destination repository URL and visibility.
5. Run tests and inspect the staged diff before pushing.

A repository uploader agent should be created only after the destination URL and credentials/permissions are available. The requested `gpt-5.6-luna` uploader is not currently present in the executable-agent registry, so it must not be assumed available until the model/agent identifier is confirmed.
