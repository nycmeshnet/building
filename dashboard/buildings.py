"""
Every building the dashboard knows about. Add or change a building here, not in the views.
"""
import re
from dataclasses import dataclass

def layout(*rows):
    """
    The apartments on each floor, from (floors, units) rows. units is a string of one-letter
    units ("ABCD") or a list when a unit has a longer name (["A", "B", "RR"]).
    """
    return tuple((floor, tuple(units)) for floors, units in rows for floor in floors)

def letters(first, last, skip=""):
    """The letters from first to last, leaving out any in skip (buildings often skip I and O)."""
    return [chr(c) for c in range(ord(first), ord(last) + 1) if chr(c) not in skip]

@dataclass(frozen=True)
class Building:
    network_number: int     # MeshDB node the building's installs are under
    number: int             # Building number used in apartment names ("410-14B") and Ninja client names
    group: str              # Dashboard the building appears on (a key of GROUPS)
    layout: tuple           # The apartments on each floor; see layout()
    uisp_parent_id: str     # UISP device (OLT) whose ONUs serve the building
    name: str = ""          # Heading on the dashboard, if not "Building <number>"
    billable: bool = False  # Included on the GSG billing page
    residents_pay: bool = True  # Residents pay for internet themselves (Stripe or Invoice Ninja)

    @property
    def floors(self):
        return [floor for floor, _ in self.layout]

    def units_on(self, floor):
        return dict(self.layout).get(floor, ())

    @property
    def title(self):
        return self.name or f"Building {self.number}"

BUILDINGS = [
    Building(1932, 410, "gsg", layout((range(2, 27), "ABCDEFGH")), 'a57ddde1-6fff-463a-bbee-cbe90258daa6', billable=True),
    Building(1933, 460, "gsg", layout((range(2, 27), "ABCDEFGH")), '7ee45009-6bc2-4a26-9b83-a3b07c70a3f6', billable=True),
    Building(1934, 131, "gsg", layout((range(2, 27), "ABCDEFGH")), '7ee45009-6bc2-4a26-9b83-a3b07c70a3f6', billable=True),
    Building(1936, 165, "gsg", layout((range(3, 16), "ABCDEFGHIJKLMNOPQR")), '4a6f43ed-ac8b-41c6-867b-e893d9737c31', residents_pay=False),  # paid by the building association
    Building(3461, 3461, "ph", layout((range(1, 16), "ABCDEFGHIJKL")), 'cd815a56-612a-46a9-ae87-b80aab35730b'),
    # Belmont Cove / Olive Branch, 656 E 176th St, Bronx. HPD housing: the owner pays, residents don't.
    # 153 apartments plus the community room (1RR); letters skip I and O.
    Building(730, 730, "belmont", layout(
        ([1], ["A", "B", "C", "D", "RR"]),
        ([2], letters("A", "R", skip="IO")),
        (range(3, 5), letters("A", "S", skip="IO")),
        (range(5, 9), letters("A", "Q", skip="IO")),
        (range(9, 12), letters("A", "N", skip="IO")),
    ), '06617725-87b2-45e8-8962-30497e654509', name="Belmont Cove", residents_pay=False),
    # The Olmsted, 382 Central Park West: two wings on one OLT, told apart by letter. No 13th floor.
    # Floor 1 has 9 apartments per wing (the lobby takes two); which two letters is unconfirmed,
    # so floor 1 shows all eleven.
    Building(584, 584, "olmsted", layout(([*range(1, 13), *range(14, 21)], letters("A", "L", skip="I"))),
             '82094c68-d2cf-4d01-b38b-897ff93940f4', name="East wing"),
    Building(584, 584, "olmsted", layout(([*range(1, 13), *range(14, 21)], letters("M", "Y", skip="OQ"))),
             '82094c68-d2cf-4d01-b38b-897ff93940f4', name="West wing"),
]

# The first building under each network number (a wing, for buildings split into wings)
BY_NETWORK_NUMBER = {}
for _building in BUILDINGS:
    BY_NETWORK_NUMBER.setdefault(_building.network_number, _building)

def in_group(group):
    return [b for b in BUILDINGS if b.group == group]

def billable():
    return [b for b in BUILDINGS if b.billable]

def apartment_key(install):
    """
    Return the apartment for an install as "BUILDING-UNIT" (e.g. "410-14B"), or None if
    it isn't in a known building or its unit isn't a real apartment (APs, roof, typos).
    Units are normalized, so "APT 14B", "06D" and "18 H" become "14B", "6D" and "18H".
    """
    building = building_of(install)
    if not building:
        return None
    floor, unit = _parse_unit(install)
    return f"{building.number}-{floor}{unit}"

def _parse_unit(install):
    """(floor, unit letters) from an install's unit field, or None."""
    unit = re.sub(r'APARTMENT|APT\.?|#|\s', '', (install.get('unit') or '').upper())
    match = re.fullmatch(r'0*(\d+)([A-Z]{1,2})', unit)
    return (int(match[1]), match[2]) if match else None

def building_of(install):
    """
    The building (or wing) an install's apartment is in, or None if it isn't in a known
    building or its unit isn't one of the building's apartments (APs, roof, typos).
    """
    parsed = _parse_unit(install)
    if not parsed:
        return None
    network_number = (install.get('node') or {}).get('network_number')
    return next((b for b in BUILDINGS if b.network_number == network_number and parsed[1] in b.units_on(parsed[0])), None)

# Settings for each dashboard page that differ between building groups
GROUPS = {
    "gsg": {
        'title': "GSG Dashboard",
        'url': "/gsg/",
        'grid_columns': "repeat(24, 1fr)",
        'grid_gap': "2px",
        'links': [("Switch to Reports", "/gsg/reports/"), ("Switch to Billing", "/gsg/billing/")],
        'payments': True,
    },
    "ph": {
        'title': "PH Dashboard",
        'url': "/ph/",
        'grid_columns': "repeat(5, 1fr) 55px repeat(7, 1fr)",
        'grid_gap': "0",
        'links': [],
        'payments': True,
    },
    "belmont": {
        'title': "Belmont Cove Dashboard",
        'url': "/belmont/",
        'grid_columns': "repeat(17, 45px)",
        'grid_gap': "2px",
        'column_width': "820px",
        'links': [],
        'payments': False,  # the owner pays for the whole building
    },
    "olmsted": {
        'title': "Olmsted Dashboard",
        'url': "/olmsted/",
        'grid_columns': "repeat(11, 45px)",
        'grid_gap': "2px",
        'column_width': "540px",
        'links': [],
        'payments': True,
    },
}

def parse_apartment(name):
    """
    Return (prefix, floor, letter) from an ONU name or support sheet unit, or None if it
    doesn't name an apartment. Accepts "410-14B", "1936-03A", "410 - 14B" and names with
    trailing words like "165-9D New ONU" or "410-14B (2 visits)". The prefix is the
    building number or network number, depending on how the name was written. A wing can
    come before the apartment ("584-East-01E-1G-Anna"), and units can be two letters
    ("730-01RR"). Spare ONUs ("584-10G-Spare") aren't apartments.
    """
    if re.search(r'spare', name or '', re.IGNORECASE):
        return None
    match = re.match(r'\s*(\d+)\s*-\s*(?:[A-Za-z]+\s*-\s*)?0*(\d+)\s*([A-Za-z]{1,2})\b', name or '')
    if not match:
        return None
    return int(match[1]), int(match[2]), match[3].upper()

def apartment_from_name(name, group_buildings):
    """Return "BUILDING-UNIT" for a name (see parse_apartment) in one of the given buildings, or None."""
    parsed = parse_apartment(name)
    if not parsed:
        return None
    prefix, floor, unit = parsed
    building = next((b for b in group_buildings if prefix in (b.number, b.network_number) and unit in b.units_on(floor)), None)
    return f"{building.number}-{floor}{unit}" if building else None
