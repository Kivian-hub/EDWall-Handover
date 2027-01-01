from csv import reader
from io import StringIO

from handover.epc_export import csv_bytes


def test_neutralize_formula_and_control_prefixes_without_changing_records():
    values = ["\tA", " \rB", "\nC", "   +1", " =1", "\ufeff @name", "-2+3"]
    data = [values + ["01-10-CW-P-101A"]]
    output = csv_bytes(data).decode("utf-8-sig")
    assert list(reader(StringIO(output, newline=""), delimiter=";")) == [
        ["'" + item for item in values] + ["01-10-CW-P-101A"]]
    assert data[0][0] == "\tA"
