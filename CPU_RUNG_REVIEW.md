# Read-only Video Studio rung review — 2026-12-16

Reviewed source files in F:\code\video-studio\app\studio and WORKFLOW_HANDOFF.md. No source writes or service actions were performed.

- cloudgen.py: provider-neutral image registry is empty (`PROVIDERS = {}`). It provides bounded provider attempts, fitting/cropping, and per-job accounting. The independent adapter here retains normalization and receipts, with stricter one-purchase/no-automatic-retry semantics.
- WORKFLOW_HANDOFF.md, cloud-stills rev. 2: Grok Automata was a proposed browser extension, explicitly not wired. No ImageBot or Koda adapter was found in app/studio Python source. An old USB/Phone Link problem is unrelated to this project.
- graphics.py: templates stat/quote/timeline/compare/route/chart/list/abstract and optional generated TSX. The standalone GUI already supplies basic charts/cards; these richer templates remain future work, not silently enabled. No executable LLM-generated code was copied.
- ladder.py: WanGP image/video generation and local vision vetting share a GPU. These remain excluded. CPU image camera motion is new and independent; it never falls back to WanGP.
- Archive/public-domain stock search and real-photo search exist in upstream. Not added in this change: network acquisition, provenance and fit review require their own isolated adapter/test.

Implemented here: local image, ImageBot/Grok export inbox, Koda export inbox, optional official Grok API image + CPU camera motion. The inboxes are read-only with respect to source files and make no agent requests. No working Koda fetch endpoint, ImageBot extension protocol or live Grok credential was assumed. To wire direct bot retrieval later, supply its documented endpoint/export directory and authorization; current import/upload works without either.

References: https://docs.grok.com/developers/model-capabilities/images/generation
