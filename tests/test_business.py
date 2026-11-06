from backend.data_sources import business

PARA = (
    "The Company designs and sells widgets to manufacturers around the world, and earns most of its revenue from " * 2
)


def test_skips_table_of_contents_and_stops_at_item_1a():
    doc = (
        "<?xml version='1.0' encoding='utf-8'?><html><body>"
        "<p>Item 1.</p><div>Item 1. Business</div><div>Item 1A. Risk Factors</div>"  # table of contents
        f"<div>Item 1. Business</div><p>{PARA}</p><p>short line</p><p>{PARA}</p>"
        f"<div>Item 1A. Risk Factors</div><p>{PARA}</p>"
        "</body></html>"
    ).encode()
    paras = business.item1_paragraphs(business.lines_of(doc))
    assert len(paras) == 2 and paras[0].startswith("The Company designs")


def test_combined_items_heading():
    assert business.ITEM_1.match("ITEMS 1 AND 2. BUSINESS AND PROPERTIES")
    assert business.ITEM_1.match("Item 1. Business Description")
    assert not business.ITEM_1.match("Item 1A. Risk Factors")
