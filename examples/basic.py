from h_rots import parse, serialize, decode

html = """<table><thead><tr><th colspan="2">2026</th></tr>
<tr><th>Applications</th><th>Admissions</th></tr></thead>
<tbody><tr><td>120</td><td>40</td></tr></tbody></table>"""

records = parse(html)
print(serialize(records))
compact = serialize(records, mode="compact")
print(compact)
assert decode(compact) == records
