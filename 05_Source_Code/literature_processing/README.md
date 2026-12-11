# Literature processing

`canonicalize_literature.py` implements the original grouping and year-correction procedure. Run `python canonicalize_literature.py --help` for its manifest, screening, batch, and correction inputs. This upstream procedure uses the original archive identifiers. For a licensed reconstruction, keep any generated source-path and author fields in the local working directory.

`validate_metadata.py` checks key uniqueness, DOI normalization, bibliographic provenance, year, and page counts on `02_Literature_and_Evidence_Data/paper_metadata.csv`. The released year and ID come from the frozen document graph. Repeated DOI values are reported for inspection and original corpus records remain distinct.

`build_bibliographic_locators.py` reads the source PDF metadata and first pages locally. Give it a private manifest with the columns `id,local_pdf,analysis_title,canonical_title` and, optionally, a local bibliographic catalog in Zotero SQLite format. The program accesses the catalog read-only and returns the paper ID plus title, DOI, journal, and field provenance. Originals, first-page text, manifest paths, catalog item IDs, accounts, authors, and notes do not appear in its output.

```console
python build_bibliographic_locators.py --manifest local_manifest.csv --catalog local_catalog.sqlite --output locators.csv
python validate_metadata.py ../../02_Literature_and_Evidence_Data/paper_metadata.csv
```

Publisher title fields must also occur on the source page and pass checks for bibliographic plausibility. An OCR candidate without a publisher title field additionally needs corroboration from the independent catalog title and a complete, prominently typeset title block. DOI assignment uses an explicit source identifier, a unique DOI in qualifying front matter, or a uniquely matching catalog entry. A separately recorded source identifies journal-field values and corroborated journal headers. Missing values are retained as blank. The title and page numbers correspond to the acquired document version. Using a different PDF edition or local catalog can change which locators are available.


The public locator builder reproduced all six published bibliographic values and provenance fields for every one of the 9,938 documents when supplied with the registered source versions and the local catalog used for release validation.
