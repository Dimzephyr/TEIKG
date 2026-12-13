# TEIKG manuscript companion · V43

This directory adds code for *Selecting ecological indicators across ecosystems with a knowledge graph of published evidence*. The original v1.0.0 release and its DOI https://doi.org/10.5281/zenodo.25088953 identify the frozen graph, scoring engine and base data. The present directory is a companion to that release. It does not change its defaults.

## Verify the companion

Obtain Supplementary_Data_V43.zip accompanying the paper or restore it with both files from the [v1.1.0 Zenodo record](https://doi.org/10.5281/zenodo.25154222). Keep TEIKG_Public_Release_v1.0.0.zip intact and extract the incremental supplement TEIKG_Public_Release_v1.1.0.zip. Follow the [restoration instructions](../../README.md#reproduce-the-manuscript-results). Do not run the individual modules inside src/ without the data. In this directory, use a new destination outside the source and data folders.

    python stage_v43.py /path/to/Supplementary_Data_V43.zip --out ../V43_work

The source argument may also be the root of the restored folder. Python 3.10–3.12 and its standard library suffice. The command verifies the companion manifest, checks the local sources against their distributed counterparts, stages the full project, and runs its short integrity and table checks without rerunning selection.

## Entry points in the staged folder

- Read README.md and analysis/README.md for data provenance, dependencies and full replay.
- Run python paper_tables.py --out new_tables to reconstruct Tables S1–S4 from archived records.
- Run python analysis/make_fig04_08_v33.py --out new_figures for Figs. 4–8 after installing analysis/requirements.txt. The historical filename is retained intentionally.
- Run python analysis/figures_02_03.py --output-dir new_diagrams on Windows with PyMuPDF and Times New Roman for Figs. 2–3.
- The archived scoring engine is identical to the base release file 05_Source_Code/indicator_selection/public_scoring.py. The staged project reads it as code/stage37.py. It is not a new implementation.
- Each full replay needs local access to the specific data archive identified above. A GitHub checkout alone is insufficient.

The src/ folder contains 24 companion Python files and the analysis environment pins. It excludes the observation tables, audit logs, publications and all GIS layers. These scripts and the staging helper use the MIT License. Documentation is under CC BY 4.0. The original terms apply to third-party inputs.
