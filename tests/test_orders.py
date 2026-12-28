from tensorshift.orders import classify

SINGLE = "Order TS-101\nITEM 2 notebook USD 1.00\nTotal USD 2.00."


def test_grammar_boundary():
    assert classify(SINGLE) == "single"
    assert classify(SINGLE.replace("Total", "ITEM 1 pen USD 1.00\nTotal")) == "multi"
    for text in [
        SINGLE + "\nITEM",
        SINGLE + "\n" + SINGLE,
        SINGLE.replace("ITEM 2", "ITEM -1"),
        SINGLE.replace(" USD", " EUR", 1),
        SINGLE.replace("ITEM", "NOTE"),
        SINGLE.replace("ITEM 2", "ITEM"),
        SINGLE[:-1],
        "ITEM 2 notebook USD 1.00",
    ]:
        assert classify(text) is None
