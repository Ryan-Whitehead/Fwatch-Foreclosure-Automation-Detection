from dataclasses import asdict, dataclass, field
from decimal import Decimal

@dataclass 
class Listing:
  source: str
  sheriff_no: str
  docket_no: str
  block: str
  lot: str
  address: str
  municipality: str
  sale_date: str              # ISO 8601, e.g. "2027-01-11"
  upset_amount: Decimal
  plaintiff: str
  attorney_name: str = ""
  attorney_phone: str = ""
  status: str = ""            # the page's unlabeled notes column
  flags: list[str] = field(default_factory=list)

  @property 
  def key(self) -> tuple[str, str]:
    return (self.source, self.sheriff_no)

  def as_dict(self) -> dict:
    d = asdict(self)
    d["upset_amount"] = str(self.upset_amount)
    return d