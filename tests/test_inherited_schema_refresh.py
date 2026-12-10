"""Regression tests for local header changes under inherited rowspans."""

import unittest

from h_rots import parse, serialize, decode


def table(middle, tail="<tr><td>2 TB</td><td>10 Gbps</td></tr>",
          corner="Server", row_scope="", rowspan=3):
    return f"""<table>
      <thead><tr><th>{corner}</th><th>CPU</th><th>Memory</th></tr></thead>
      <tbody>
        <tr><th {row_scope} rowspan="{rowspan}">Server A</th>
            <td>16 cores</td><td>64 GB</td></tr>
        {middle}
        {tail}
      </tbody>
    </table>"""


class InheritedSchemaRefreshTests(unittest.TestCase):
    def test_unscoped_header_refresh_with_named_corner(self):
        records = parse(table("<tr><th>Storage</th><th>Network</th></tr>"))
        self.assertEqual(records, [
            {"Server": "Server A", "CPU": "16 cores", "Memory": "64 GB"},
            {"Server": "Server A", "Storage": "2 TB", "Network": "10 Gbps"},
        ])
        self.assertEqual(decode(serialize(records, mode="compact")), records)

    def test_unscoped_header_refresh_with_blank_corner(self):
        records = parse(table("<tr><th>Storage</th><th>Network</th></tr>",
                              corner=""))
        self.assertEqual(records, [
            {"Server A.CPU": "16 cores", "Server A.Memory": "64 GB"},
            {"Server A.Storage": "2 TB", "Server A.Network": "10 Gbps"},
        ])

    def test_explicit_column_scope_still_refreshes(self):
        records = parse(table(
            '<tr><th scope="col">Storage</th><th scope="col">Network</th></tr>',
            corner="", row_scope='scope="row"'))
        self.assertEqual(records, [
            {"Server A.CPU": "16 cores", "Server A.Memory": "64 GB"},
            {"Server A.Storage": "2 TB", "Server A.Network": "10 Gbps"},
        ])

    def test_numeric_th_data_are_not_consumed(self):
        records = parse(table("<tr><th>8</th><th>32</th></tr>"))
        self.assertEqual(len(records), 3)
        self.assertEqual(records[1], {"Server": "Server A", "CPU": "8", "Memory": "32"})

    def test_no_following_data_preserves_ambiguous_th_row(self):
        records = parse(table("<tr><th>Storage</th><th>Network</th></tr>",
                              tail="", rowspan=2))
        self.assertEqual(records[-1], {
            "Server": "Server A", "CPU": "Storage", "Memory": "Network",
        })

    def test_explicit_row_scope_is_not_column_refresh(self):
        records = parse(table('<tr><th scope="row">Storage</th><th>Network</th></tr>'))
        self.assertEqual(len(records), 3)

    def test_multiple_transitions_in_same_group(self):
        records = parse(table("<tr><th>Storage</th><th>Network</th></tr>",
                              tail="""<tr><td>2 TB</td><td>10 Gbps</td></tr>
                              <tr><th>OS</th><th>Uptime</th></tr>
                              <tr><td>Linux</td><td>30 days</td></tr>""",
                              rowspan=5))
        self.assertEqual(records, [
            {"Server": "Server A", "CPU": "16 cores", "Memory": "64 GB"},
            {"Server": "Server A", "Storage": "2 TB", "Network": "10 Gbps"},
            {"Server": "Server A", "OS": "Linux", "Uptime": "30 days"},
        ])


if __name__ == "__main__":
    unittest.main()
