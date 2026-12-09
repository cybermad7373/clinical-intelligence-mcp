# DERIVED.md - s02_literature

No derived (class D) tools are implemented in the MCP-0.2 scaffold.

The only registered tool is `health`, a class P scaffold exception (M16). The
PubMed tools (`search_pubmed`, `get_publication`, `get_fulltext`, `convert_ids`)
are primitive/composite source tools deferred to the functional phase (M15).

## Derived tools

None yet.

When a derived tool is added, add one section per tool covering:

- **Tool** - manifest name, class `D`, and purpose.
- **Method** - what is computed and why.
- **Inputs** - required fields and their sources.
- **Formula** - the exact formula or algorithm.
- **Assumptions** - clinical and statistical assumptions.
- **Limitations** - known limits and when the result must not be used.
- **Reference vectors** - expected inputs and outputs, with 100% concordance
  against R / SciPy / statsmodels (TRD AC-6).
- **Formula reference** - the anchor used by `derivation.formula_ref` so the UI
  Derived badge can link here.
