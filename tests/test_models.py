from decimal import Decimal

from fwatch.models import Listing


def make(**overrides):
    base = dict(
        source="warren", sheriff_no="26000999", docket_no="F-009999-26",
        block="45.01", lot="2", address="100 EXAMPLE ROAD",
        municipality="WASHINGTON TOWNSHIP", sale_date="2027-01-11",
        upset_amount=Decimal("250000.00"), plaintiff="Example Lending Corp",
    )
    base.update(overrides)
    return Listing(**base)


def test_key_combines_source_and_sheriff_no():
    assert make().key == ("warren", "26000999")


def test_defaults():
    listing = make()
    assert listing.status == ""
    assert listing.flags == []


def test_flags_are_not_shared_between_instances():
    a, b = make(), make()
    a.flags.append("stale_date")
    assert b.flags == []


def test_equality_compares_all_fields():
    assert make() == make()
    assert make(sale_date="2027-02-08") != make()


def test_as_dict_stores_amount_as_text():
    assert make().as_dict()["upset_amount"] == "250000.00"


def test_no_defendant_field_exists():
    assert "defendant" not in make().as_dict()