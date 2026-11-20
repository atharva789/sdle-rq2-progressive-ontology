# Run notes
- 2026-11-19 11:13 PM – 11:42 PM ET: Fable design run, LOCAL Claude Code (not cloud; cloud mode is not available non-interactively).
  Command: `/home/box/.local/bin/claude -p --model claude-fable-5-2 --effort medium --allowedTools Read,Write,Edit,Glob,Grep,Bash --output-format json "$(cat FABLE_PROMPT.md)"`
  Session f6b28ed3-204e-4a1f-bd85-e273aadd9859, model reported claude-fable-5-2, 24 turns, ~29 min, list-price cost $10.20 (Max plan), 0 permission denials.
  Stderr warning `[claude-code:unrecognized_model]` for claude-fable-5-2 was harmless (the transcript shows model claude-fable-5-2).
- Independent checks by the executor afterwards: all 5 layer TTLs + xrdbl_full.ttl + 5 slices parse in rdflib 7.6.0; union(L0..L4) == xrdbl_full.ttl except per-layer owl:Ontology header triples (29 vs 4, expected);
  v5 slice ⊂ full (slices omit headers and :layer tags, by design); build_slices.py re-run reproduces identical SHA-256s; validate_cqs.py: ALL CHECKS PASSED.
- Token counts with Gemma 3's real tokenizer (tokenizer.json from huggingface.co/unsloth/gemma-3-4b-it, vocab 262,145) are in the final report / below.

| file | chars | chars/4 | cl100k | gemma3 |
|---|---:|---:|---:|---:|
| L0_vocabulary.ttl | 15395 | 3848 | 4277 | 4369 |
| L1_taxonomy.ttl | 4801 | 1200 | 1485 | 1550 |
| L2_properties.ttl | 9727 | 2431 | 2988 | 3179 |
| L3_axioms.ttl | 5902 | 1475 | 1719 | 1811 |
| L4_instances.ttl | 12099 | 3024 | 4467 | 5258 |
| v0_none.txt | 0 | 0 | 0 | 0 |
| v1_L0.ttl | 12635 | 3158 | 3379 | 3389 |
| v2_L0-L1.ttl | 16672 | 4168 | 4607 | 4652 |
| v3_L0-L2.ttl | 24066 | 6016 | 6783 | 6917 |
| v4_L0-L3.ttl | 28690 | 7172 | 8112 | 8277 |
| v5_L0-L4.ttl | 38347 | 9586 | 11639 | 12329 |
