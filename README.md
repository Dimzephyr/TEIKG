# Traceable Ecological Indicator Knowledge Graph (TEIKG)

This is the source distribution for version **1.0.0**. It includes the project’s Python, Cypher and Earth Engine programs, the machine-readable schema and OWL ontology, reproduction environments, and source and rights information. The full release of the same version holds the graph snapshot, import CSVs, scientific tables, documentation and rendered previews.

## Run against the research archive

1. Extract the matching full TEIKG research archive into a new directory. Check the download digests distributed with the archive.
2. Work in its top level. The code shipped there is identical to the code in this source distribution.
3. In a Python 3.12 environment install the requirements, then run the checker. Output goes into a separate directory.

~~~sh
python -m pip install -r requirements.txt
python -B 05_Source_Code/verify_release.py --analyses --figures --output ../TEIKG_replay
~~~

The command checks claim lineage, reconstructs the two methods’ lists, evaluates regional measurability and spatial and temporal diagnostics, and renders Figures 2–7. For Figure 1, supply the separately authorized geographic products described in the full reproduction guide. For independent graph import or restoration use the compatible Neo4j and Java versions in this repository. The included schema and controlled vocabulary distinguish machine extraction and human adjudication.

## Archiving and citation

Wang, B. and Kong, W. (2026). *Traceable Ecological Indicator Knowledge Graph (TEIKG): evidence, indicator selection, and regional data for Ningxia* (v1.0.0). Zenodo. [https://doi.org/10.5281/zenodo.25088953](https://doi.org/10.5281/zenodo.25088953). Cite the release using [CITATION.cff](CITATION.cff). Project code is MIT licensed. The schema, ontology, original documentation and project-authored data use CC BY 4.0. Source-provider material retains its own terms. See the [license notice](LICENSE) and [regional source ledger](04_Ningxia_Regional_Data/regional_data_sources.csv).

Ancillary guides and scripts use paths relative to the full research archive. Run them in the extracted full archive whenever they refer to scientific data or previews.
