import pytest

from handover.document_register import _checked_pdf_links


def test_checked_pdf_links():
    root = dict(id="review-pdf:p1", parent="", action="found", module="Hub")
    accept = dict(id="checked:review-pdf:p1#0", parent=root["id"], action="confirm", module="Audit")
    for entries in [[root], [root, dict(accept, action="reject")], [root, dict(accept, module="Hub")],
                    [root, accept, dict(accept, id="checked:review-pdf:p1#1")]]:
        with pytest.raises(ValueError):
            _checked_pdf_links(entries, 0)
    _checked_pdf_links([root, accept], 0)
    _checked_pdf_links([root, dict(root, id="manual:1")], 1)
