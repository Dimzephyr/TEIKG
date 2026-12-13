# Traceable Ecological Indicator Knowledge Graph (TEIKG)

TEIKG links ecological indicators to the source pages of 9,938 publications covering eight ecosystem types. The regional case compares indicator selection for grasslands, croplands and rivers in Ningxia, China.

Version **1.1.0** adds the [manuscript companion](paper/V43/README.md) for *Selecting ecological indicators across ecosystems with a knowledge graph of published evidence*. The original graph, scoring engine and v1.0.0 analysis scripts are unchanged.

## Reproduce the manuscript results

Use Python 3.10–3.12 for the integrity checks. From the [Zenodo data record for this version](https://doi.org/10.5281/zenodo.25154222), download both `TEIKG_Public_Release_v1.0.0.zip` and `TEIKG_Public_Release_v1.1.0.zip`. The first ZIP is the complete base archive. The second is a 19.74 MB incremental supplement. Keep the base ZIP intact and run these commands from the repository root with both ZIPs present.

~~~sh
python -m zipfile -e TEIKG_Public_Release_v1.1.0.zip V43_delta
python V43_delta/restore_v43.py TEIKG_Public_Release_v1.0.0.zip --out Supplementary_Data_V43
python -B paper/V43/stage_v43.py Supplementary_Data_V43 --out V43_work
~~~

If you already have the manuscript supplement, the following command replaces the three commands above.

~~~sh
python -B paper/V43/stage_v43.py Supplementary_Data_V43.zip --out V43_work
~~~

Use new output directories. The staging command verifies the 251 payloads against the manuscript manifest, checks the repository copies of the companion scripts and runs the short integrity checks. See [the companion guide](paper/V43/README.md) for Tables S1–S4 and Figures 2–8. The restored folder includes full replay instructions and dependency versions.

The companion covers six selection methods with matched quotas, a coded audit, tests of evidence classification and ecosystem assignment, regional diagnostics and retrospective matching to 34 reference measures. The GitHub source archive excludes publication PDFs, regional observation tables, private reviewer information and restricted imagery. Figure 1 requires separately authorized geographic products.

## Reproduce the original archive

For the original v1.0.0 analyses and Figures 2–7, extract the [base ZIP](https://doi.org/10.5281/zenodo.25088953) to a separate directory. From its top level with Python 3.12, run the original checker.

~~~sh
python -m pip install -r requirements.txt
python -B 05_Source_Code/verify_release.py --analyses --figures --output ../TEIKG_replay
~~~

For Neo4j restoration and CSV import, use the graph snapshot and instructions in the base ZIP. The [v1.0.0 code](https://github.com/Dimzephyr/TEIKG/tree/v1.0.0) remains available.

## Citation and reuse

Wang, B. and Kong, W. (2026). *Traceable Ecological Indicator Knowledge Graph (TEIKG): evidence, indicator selection, and regional data for Ningxia* (v1.1.0). Zenodo. [10.5281/zenodo.25154222](https://doi.org/10.5281/zenodo.25154222).

See [CITATION.cff](CITATION.cff) and the [source file checksums](GITHUB_CODE_CHECKSUMS.sha256). The [license notice](LICENSE) covers original code under MIT and original data and documentation under CC BY 4.0. Third-party materials retain their own terms, as documented in the [regional source ledger](04_Ningxia_Regional_Data/regional_data_sources.csv).
