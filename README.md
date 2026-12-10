# H-ROTS

**Semantic table preprocessing for retrieval-augmented generation (RAG)**

H-ROTS transforms complex HTML tables into semantic records and retrieval-ready text. It resolves hierarchical headers, merged cells, row labels and supported contextual transitions before indexing. No LLM calls, model training, GPU or embedding service are needed.

- **FullPath**: explicit hierarchical semantic paths.
- **Compact**: shared-prefix serialization with reconstruction of supported intermediate records.
- Python API and command-line interface; CPU-only preprocessing.

This `main` branch contains the installable Python library and command-line interface.

## Architecture

H-ROTS converts HTML tables into ordered intermediate semantic records before serialization. FullPath and Compact are two representations of these same records.

```mermaid
flowchart TD
    A[Complex HTML Table]

    subgraph H[H-ROTS]
        B[DOM Parsing and Cell-Origin Preservation]
        C[Adaptive Structural Inference]
        D[Stateful Semantic Context Inference]
        E[Ordered Semantic Records]
        F[FullPath Serialization]
        G[Compact Serialization]
        I[Compact Decoder]

        B --> C
        C --> D
        D --> E
        E --> F
        E --> G
        G --> I
    end

    A --> B
    F --> R[Downstream RAG]
    G --> R
    I --> J[Reconstructed Semantic Records]
```

H-ROTS runs on the CPU without LLM calls or model training. Retrieval and answer generation are outside the library's scope. Compact decoding reconstructs supported intermediate records, not the original HTML or visual layout.

The implementation is split into private modules under `src/h_rots/_internal/`; public imports from `h_rots` remain unchanged. See [API documentation](docs/api.md) for the module layout.

## Installation

Requires Python 3.10 or newer.

Install or upgrade from [PyPI](https://pypi.org/project/h-rots/) when the package is available:

```bash
python -m pip install --upgrade h-rots
```

To install this exact version after it has been published to PyPI:

```bash
python -m pip install h-rots==0.1.3
```

For the current development checkout, install directly from GitHub:

```bash
python -m pip install "h-rots @ git+https://github.com/hallymgitoslab/H-ROTS.git@main"
```

Check the installed version:

```bash
h-rots --version
```

See the [release history](https://github.com/hallymgitoslab/H-ROTS/releases) and [changelog](CHANGELOG.md).

## Quick start

```python
from h_rots import parse, serialize, decode, convert

html = """
<table>
  <thead>
    <tr><th rowspan="2">Department</th><th colspan="2">2026</th></tr>
    <tr><th>Applications</th><th>Admissions</th></tr>
  </thead>
  <tbody>
    <tr><th>Computer Science</th><td>120</td><td>40</td></tr>
    <tr><th>Mathematics</th><td>90</td><td>30</td></tr>
  </tbody>
</table>
"""

records = parse(html)
print(serialize(records, mode="fullpath"))
compact = serialize(records, mode="compact")
print(compact)
assert decode(compact) == records

# Direct HTML-to-text conversion (also retains supported captions).
text = convert(html, mode="compact")
```

## Complex table examples

Five examples based on regression fixtures demonstrate how H-ROTS interprets different HTML layouts, not just how it reformats text. The tables below use the HTML shown in each expandable source block. Examples 4 and 5 adapt Korean-language fixtures into English while retaining their table structures. Examples use small, illustrative test data, not benchmark claims. The expected FullPath and Compact text is derived from the regression records and serializer implementation, with corresponding English labels and values for the adapted examples.

For any source below, run:

```python
from h_rots import parse, serialize, decode

records = parse(html)  # Paste the HTML source into this variable.
fullpath = serialize(records, mode="fullpath")
compact = serialize(records, mode="compact")
print(fullpath)
print(compact)
assert decode(compact) == records
```

Blank lines separate records. Compact factors adjacent shared prefixes within a record and uses `@list` / `@dict` markers for real nested containers. Decoding restores supported semantic records, not the original DOM layout.

### 1. Multi-level headers and repeated header rows

A merged group header defines hierarchical column paths. A repeated header inside the body is recognized as schema context rather than emitted as a data record.

**Input table**

<table>
<thead>
<tr><th colspan="2">G</th><th>H</th>
</tr>
<tr><th>A</th><th>B</th><th>C</th>
</tr>
</thead>
<tbody>
<tr><td>1</td><td>2</td><td>3</td>
</tr>
<tr><th>A</th><th>B</th><th>C</th>
</tr>
<tr><td>4</td><td>5</td><td>6</td>
</tr>
</tbody>
</table>

<details>
<summary>Copy HTML source</summary>

```html
<table>
<thead>
<tr><th colspan="2">G</th><th>H</th>
</tr>
<tr><th>A</th><th>B</th><th>C</th>
</tr>
</thead>
<tbody>
<tr><td>1</td><td>2</td><td>3</td>
</tr>
<tr><th>A</th><th>B</th><th>C</th>
</tr>
<tr><td>4</td><td>5</td><td>6</td>
</tr>
</tbody>
</table>
```

</details>

**FullPath**

```text
G.A: 1
G.B: 2
H.C: 3

G.A: 4
G.B: 5
H.C: 6
```

**Compact**

```text
G:
    A: 1
    B: 2
H.C: 3

G:
    A: 4
    B: 5
H.C: 6
```

<details>
<summary>Expected intermediate records (JSON)</summary>

```json
[
  {
    "G.A": "1",
    "G.B": "2",
    "H.C": "3"
  },
  {
    "G.A": "4",
    "G.B": "5",
    "H.C": "6"
  }
]
```

</details>

Regression fixture: [`F10`](tests/test_parser_audit_v3.py).

---

### 2. Rowspan with a local header transition

The row label R spans three body rows. When the column headers change from A/B to C/D, the inherited row context is retained while only the active column paths change.

**Input table**

<table>
<thead>
<tr><th></th><th>A</th><th>B</th>
</tr>
</thead>
<tbody>
<tr><th scope="row" rowspan="3">R</th><td>1</td><td>2</td>
</tr>
<tr><th scope="col">C</th><th scope="col">D</th>
</tr>
<tr><td>3</td><td>4</td>
</tr>
</tbody>
</table>

<details>
<summary>Copy HTML source</summary>

```html
<table>
<thead>
<tr><th></th><th>A</th><th>B</th>
</tr>
</thead>
<tbody>
<tr><th scope="row" rowspan="3">R</th><td>1</td><td>2</td>
</tr>
<tr><th scope="col">C</th><th scope="col">D</th>
</tr>
<tr><td>3</td><td>4</td>
</tr>
</tbody>
</table>
```

</details>

**FullPath**

```text
R.A: 1
R.B: 2

R.C: 3
R.D: 4
```

**Compact**

```text
R:
    A: 1
    B: 2

R:
    C: 3
    D: 4
```

<details>
<summary>Expected intermediate records (JSON)</summary>

```json
[
  {
    "R.A": "1",
    "R.B": "2"
  },
  {
    "R.C": "3",
    "R.D": "4"
  }
]
```

</details>

Regression fixture: [`F20`](tests/test_parser_audit_v3.py).

---

### 3. TD-only grouped matrix with multiline values

No TH tags are present. The parser distinguishes the two parallel groups, infers their header paths and keeps the line break in the first value. Compact quotes the newline rather than discarding it.

**Input table**

<table>
<tbody>
<tr><td colspan="3">G</td><td colspan="3">H</td>
</tr>
<tr><td></td><td>A</td><td>B</td><td></td><td>A</td><td>B</td>
</tr>
<tr><td>R</td><td>5<br>6</td><td>2</td><td>R</td><td>3</td><td>4</td>
</tr>
</tbody>
</table>

<details>
<summary>Copy HTML source</summary>

```html
<table>
<tbody>
<tr><td colspan="3">G</td><td colspan="3">H</td>
</tr>
<tr><td></td><td>A</td><td>B</td><td></td><td>A</td><td>B</td>
</tr>
<tr><td>R</td><td>5<br>6</td><td>2</td><td>R</td><td>3</td><td>4</td>
</tr>
</tbody>
</table>
```

</details>

**FullPath**

```text
G.R.A:
    5
    6
G.R.B: 2

H.R.A: 3
H.R.B: 4
```

**Compact**

```text
G.R:
    A: "5\n6"
    B: 2

H.R:
    A: 3
    B: 4
```

<details>
<summary>Expected intermediate records (JSON)</summary>

```json
[
  {
    "G.R.A": "5\n6",
    "G.R.B": "2"
  },
  {
    "H.R.A": "3",
    "H.R.B": "4"
  }
]
```

</details>

Regression fixture: [`F02`](tests/test_parser_audit_v3.py).

---

### 4. Multiple body groups, nested cells and a table footnote

Both TBODY groups are processed. The inner table remains a nested value rather than becoming an unrelated outer row, and the footer is represented separately from body data.

**Input table**

<table>
  <thead><tr><th>Item</th><th>Value</th></tr></thead>
  <tbody>
    <tr><td>User</td><td>
      <table><tbody><tr><td>Name</td><td>Alice</td></tr></tbody></table>
    </td></tr>
  </tbody>
  <tbody><tr><td>Status</td><td>Complete</td></tr></tbody>
  <tfoot><tr><td colspan="2">Note</td></tr></tfoot>
</table>

<details>
<summary>Copy HTML source</summary>

```html
<table>
  <thead><tr><th>Item</th><th>Value</th></tr></thead>
  <tbody>
    <tr><td>User</td><td>
      <table><tbody><tr><td>Name</td><td>Alice</td></tr></tbody></table>
    </td></tr>
  </tbody>
  <tbody><tr><td>Status</td><td>Complete</td></tr></tbody>
  <tfoot><tr><td colspan="2">Note</td></tr></tfoot>
</table>
```

</details>

**FullPath**

```text
Item: User
Value:
    Value.Name: Alice

Item: Status
Value: Complete

Table.Footnote: Note
```

**Compact**

```text
Item: User
Value: @list
    - @dict
        Name: Alice

Item: Status
Value: Complete

Table.Footnote: Note
```

<details>
<summary>Expected intermediate records (JSON)</summary>

```json
[
  {
    "Item": "User",
    "Value": [
      {
        "Name": "Alice"
      }
    ]
  },
  {
    "Item": "Status",
    "Value": "Complete"
  },
  {
    "Table.Footnote": "Note"
  }
]
```

</details>

Adapted from regression fixture: [`test_nested_tbody_rows_stay_nested_and_tfoot_is_not_data`](tests/test_multiple_tbodies.py).

---

### 5. Three-level nested key-value tables

Recursive parsing preserves the outer student-information context, the grades context and the innermost subject. FullPath exposes the complete semantic path, while Compact keeps the actual list/dictionary boundaries for decoding.

**Input table**

<table><tr><th>Student Information</th><td>
  <table><tr><th>Grades</th><td>
    <table><tr><td>Subject</td><td>AI</td></tr></table>
  </td></tr></table>
</td></tr></table>

<details>
<summary>Copy HTML source</summary>

```html
<table><tr><th>Student Information</th><td>
  <table><tr><th>Grades</th><td>
    <table><tr><td>Subject</td><td>AI</td></tr></table>
  </td></tr></table>
</td></tr></table>
```

</details>

**FullPath**

```text
Student Information:
    Student Information.Grades:
        Student Information.Grades.Subject: AI
```

**Compact**

```text
Student Information: @list
    - @dict
        Grades: @list
            - @dict
                Subject: AI
```

<details>
<summary>Expected intermediate records (JSON)</summary>

```json
[
  {
    "Student Information": [
      {
        "Grades": [
          {
            "Subject": "AI"
          }
        ]
      }
    ]
  }
]
```

</details>

Adapted from regression fixture: [`test_three_level_nested_table_preserves_full_key_path`](tests/test_nested_tables.py).

## CLI

```bash
h-rots table.html --mode fullpath
h-rots table.html --mode compact -o table.compact.txt
h-rots table.compact.txt --mode decode -o records.json
h-rots table.html --mode json
python -m h_rots table.html --mode fullpath
```

Use `-` or omit the input path to read UTF-8 from stdin. The CLI's Compact mode serializes intermediate records without a caption so it can be decoded directly.

## API

| Function | Purpose |
| --- | --- |
| `parse(html)` | Parse the first table to ordered semantic records. |
| `serialize(records, mode="fullpath")` | Serialize records as FullPath or Compact. |
| `decode(text)` | Reconstruct supported intermediate records from Compact. |
| `convert(html, mode="fullpath")` | Convert the first table to text, including supported captions. |
| `html_tables_to_markdown_text(html)` | Render multiple top-level tables with the research FullPath convenience function. |

Original research entry points are also exported from `h_rots` for migration. See [API documentation](docs/api.md) and [examples](examples/basic.py).

## Design and scope

The library does not implement retrieval, answer generation or general table reasoning. Heuristic inference can be ambiguous; Compact reconstructs supported intermediate records, not original HTML or visual layout. Token savings depend on the input. Process untrusted HTML with appropriate input size and resource limits in your application.

## Research and citation

A research manuscript accompanying H-ROTS is in preparation for publication. The manuscript, formal citation, and detailed research findings will be announced after acceptance, when disclosure is appropriate. No acceptance or publication status is claimed at this time.

## Development and release

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
python -m pip install build twine
python -m build
python -m twine check dist/*
```

See [release guide](docs/releasing.md) for PyPI Trusted Publishing. Research-only experiment scripts are not included in the installable package.

## Project contributors

| GitHub | Role |
| --- | --- |
| [@hallymgitoslab](https://github.com/hallymgitoslab) | Lead Developer |
| [@hero707](https://github.com/hero707) | Project Support |
| [@Iamjunseok](https://github.com/Iamjunseok) | Development Support |
| [@waitinghm-creator](https://github.com/waitinghm-creator) | Development Support |

These are project contribution roles, not a declaration of manuscript authorship or author contributions.

## Acknowledgments
This research was supported by the ANCHOR program(Glocal University30) through the Gangwon ANCHOR Center, funded by the Ministry of Education(MOE) and the Gangwon State(G.S.),Republic of Korea.(2026-ANCHOR-10-009)

The authors also acknowledge Hallym University for its support.

## License

Original H-ROTS software and documentation are licensed under [Apache-2.0](LICENSE). Third-party dependencies and datasets retain their respective licenses. Research data is not distributed in this package.
