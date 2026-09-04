# LUNOTIC Core Features

This package separates LUNOTIC's two primary capabilities behind small, stable Python classes. It is a façade over the current prototype code, not a replacement for the research implementations.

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

## 2. Interactive Debate Graph

`InteractiveDebateGraphBuilder` deterministically converts speeches plus proposition extraction results into a visualization-friendly support/attack graph. Proposition extraction stays separate and can come from the existing LLM extractor, a rules engine, or manually prepared JSON.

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

`payload` contains `topic`, `nodes`, and `edges`, compatible with the shape already exported by `argument-graph/argument-graph/main.py`.

## Boundary Between the Features

```mermaid
flowchart LR
    SpeechInput[Debate utterances] --> LTP[LTPDiscourseAnalyzer]
    LTP --> Discourse[SDP roles / process types / complexity]

    SpeechInput --> Extractor[Proposition extractor]
    Extractor --> Builder[InteractiveDebateGraphBuilder]
    Builder --> Graph[Support/attack graph JSON]
    Graph --> Viewer[Interactive visualization]

    Discourse -. future enrichment .-> Extractor
    Discourse -. future edge evidence .-> Graph
```

- **LTP discourse analysis** answers: how is each utterance linguistically structured?
- **Interactive debate graph** answers: which speeches introduce, support, or attack debate propositions?
- They share speech input, but their models and execution remain separate.
- A later integration can use LTP roles/processes as graph evidence without coupling the two core APIs.

## Current Prototype Integration

- Existing LTP implementation: `unified_transitivity_pipeline.py`
- Existing argument graph implementation and renderer: `argument-graph/argument-graph/`
- New stable façade: `lunotic_features/`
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
