# Rebuilding the evidence tables

`source_page_rules.py` contains the original passage splitting, bilingual alias matching, seven action rules, candidate scoring, and document scan functions. The rule priority is limitation, validation, selection, definition, calculation, use, then mention. Each fragment receives one original label. The five countable action names are in `02_Literature_and_Evidence_Data/action_label_dictionary.csv`.

For a local UTF-8 file with one rights-cleared passage per line:

```console
python source_page_rules.py passages.txt
```

The command writes a line number and machine action. A real extraction also uses the original OCR page elements, indicator, method, and data lexicons, and the historical manifest. The function `scan_document` shows how a document is processed, including the reference heading, page locators, candidate scores, per-page limit, and per-document limit. The published action function was applied again to all 191,302 original retained fragments during release validation. All 191,302 stored fragment labels agreed. Agreement reproduces the rules and does not measure human accuracy.

`extract_frozen_claims.py` is the historical extraction engine with its upstream project directory supplied by the `TEIKG_UPSTREAM_ROOT` environment variable. `run_corpus_extraction.py` uses the same environment variable to locate the historical contract and partitions, and invokes the copy of the engine beside it. Use a separate local output directory for any full-text work. Their historical folder and filename conventions remain in the code. A full from-scratch run needs the licensed corpus, prepared page elements, candidate cache, corpus profile, original partition manifests, vocabulary tables, and stability configuration. These two scripts were inspected and their interfaces tested. Current access to an article does not guarantee that its pagination and OCR match those used for the frozen results.

The public graph and claim records start after full-text extraction. Paper, page, indicator, original machine action, and adjudication can be linked by ID. The 100 human judgments are in a separate table. Only 50 confirmed the machine action exactly.

