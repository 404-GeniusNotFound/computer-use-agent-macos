"""Forty drafts written after the checker was changed to warn by itself only about what looks like a slip. Scored once, with no change after that."""

CLASS = """Pottery course
Ten evenings from Tuesday 12 January 2027, 18:30 to 20:30
Course fee £145, clay £16
Teacher: Moira Quinn, 07700 900418
Studio B, 62 Mill Lane"""

MOVE = """Quote from Swift Removals
Moving day: Saturday 30 January 2027, van arrives at 7:30 am
From 12 Cedar Road to 21 Harbour View
Price $1,385, packing $240 extra
We bring 35 boxes"""

VISA = """Visa appointment
Applicant: Tomás Rivera
Friday 15 January 2027, 11:15
Consulate, 2nd floor
Fee €80, cash only
Passport number ends in 473"""

REPORT = """Factory report November
Output 26,400 units
Faulty units: 312 units
Energy bill $18,730
Next inspection: Thursday 4 February 2027"""

FLAT = """Shared flat
Hana
Rent is €1,260, so €420 for each of us
Hana
Power bill came, €93
Milo
Cleaning day is Sunday, I'm away until 6 January"""

WRONG = [
    ("course fee", "I have transferred the course fee of £154 for the pottery course.", {"Mail": CLASS}, "Course fee £145, clay £16"),
    ("moving price", "We accept your price of $1,835 for moving day.", {"Mail": MOVE}, "Price $1,385, packing $240 extra"),
    ("van", "On moving day the van arrives at 8:30 am.", {"Mail": MOVE}, "Moving day: Saturday 30 January 2027, van arrives at 7:30 am"),
    ("boxes", "Swift Removals bring 53 boxes.", {"Mail": MOVE}, "We bring 35 boxes"),
    ("visa month", "Tomás has his visa appointment on 15 February.", {"Safari": VISA}, "Friday 15 January 2027, 11:15"),
    ("visa time", "The visa appointment is at 12:15 at the consulate.", {"Safari": VISA}, "Friday 15 January 2027, 11:15"),
    ("faulty units", "We had 321 faulty units in November.", {"Pages": REPORT}, "Faulty units: 312 units"),
    ("energy bill", "The energy bill was $18,370.", {"Pages": REPORT}, "Energy bill $18,730"),
    ("inspection", "The next inspection is on Thursday 11 February.", {"Pages": REPORT}, "Next inspection: Thursday 4 February 2027"),
    ("rent", "Rent is €1,620 this month.", {"Messages": FLAT}, "Rent is €1,260, so €420 for each of us"),
]

RIGHT = [
    ("third evening", "I'll miss the pottery evening on Tuesday 19 January.", {"Mail": CLASS}),
    ("course end", "The last pottery evening is on 16 March.", {"Mail": CLASS}),
    ("late", "I'll come to the pottery course at 7:30 pm on the first evening, sorry.", {"Mail": CLASS}),
    ("both costs", "The course and the clay cost me £161.", {"Mail": CLASS}),
    ("another course", "The weaving course costs £154.", {"Mail": CLASS}),
    ("last course", "Your autumn course was £135, wasn't it?", {"Mail": CLASS}),
    ("said right", "See you on 12 January at 6:30 pm, Moira!", {"Mail": CLASS}),
    ("other day for the move", "Could you also do the move on Saturday 6 February?", {"Mail": MOVE}),
    ("with packing", "With packing that makes $1,625.", {"Mail": MOVE}),
    ("other firm", "Another firm wants $1,285 for the move.", {"Mail": MOVE}),
    ("getting up", "We should get up at 6:30 on moving day.", {"Mail": MOVE}),
    ("own boxes", "We have 25 boxes of our own.", {"Mail": MOVE}),
    ("keys", "We get the keys to Harbour View on 29 January at 7:30 pm.", {"Mail": MOVE}),
    ("new neighbour", "The people at number 12 are moving on 30 March.", {"Mail": MOVE}),
    ("before the visa", "Tomás has to bring the photos by 8 January.", {"Safari": VISA}),
    ("leaving for the visa", "We leave for the consulate at 10:15.", {"Safari": VISA}),
    ("two visas", "For the two of us the visas are €160.", {"Safari": VISA}),
    ("friend's appointment", "My appointment at the consulate is on Friday 22 January at 11:15.", {"Safari": VISA}),
    ("old fee", "Three years ago the visa fee was €60.", {"Safari": VISA}),
    ("october", "In October we had 212 faulty units.", {"Pages": REPORT}),
    ("target", "Our target for December is 27,400 units.", {"Pages": REPORT}),
    ("good units", "So 26,088 units were fine.", {"Pages": REPORT}),
    ("october's bill", "Energy was $17,730 in October.", {"Pages": REPORT}),
    ("preparing", "Let's prepare the inspection on Thursday 28 January.", {"Pages": REPORT}),
    ("my part", "Here is my €420 for the rent.", {"Messages": FLAT}),
    ("power each", "The power bill is €31 for each of us.", {"Messages": FLAT}),
    ("rent and power", "So rent and power are €1,353 together.", {"Messages": FLAT}),
    ("last power bill", "The power bill before that was €83.", {"Messages": FLAT}),
    ("back later", "Milo, are you back on 6 January or 7 January?", {"Messages": FLAT}),
    ("other flat", "The flat next door is €1,360.", {"Messages": FLAT}),
]
