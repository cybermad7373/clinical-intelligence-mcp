# DERIVED.md - s02_literature

No derived (class D) tools are implemented.

The registered tools are `health`, a class P scaffold exception (M16), plus the
MCP-2.3 source tools `search_pubmed` (class C), `get_publication` (class P) and
`convert_ids` (class P). `get_fulltext` remains deferred to MCP-3.1 (M15).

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
