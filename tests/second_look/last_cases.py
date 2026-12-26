"""Forty-five drafts written after the last change to the checker, and scored once. Two thirds are right, and most of those differ from a window for a good reason."""

SCHOOL = """Riverside Primary School
Parents' evening: Wednesday 3 February 2027, 17:30 to 20:00
Slots last 10 minutes
The winter fair raised £2,310 for new books
Class 4B trip to the science museum on 25 January, cost £12 per child"""

BIKE = """Repair order 5521
Customer: Lukas Brandt
Rear wheel €74.00
Brake cables €18.50
Labour €45.00
Total €137.50
Ready on Friday 8 January 2027"""

TRAIN = """Your ticket
Vienna Hbf 08:28 to Salzburg Hbf 10:52
Monday 18 January 2027
Train RJX 262, coach 24, seat 61
€39.90"""

SPLIT = """Ski weekend
Oksana
I booked the cabin, 5 beds, from 22 to 24 January
Oksana
It was €750 altogether
Pierre
Great, ski passes are €58 a day"""

GYM = """Your membership
Plan: Basic, €29 a month
Renews on 1 March 2027
Notice: 4 weeks
Yoga with Ines, Thursday 19:00
Pilates with Ines, Tuesday 18:15"""

LAB = """Shipment 90-118
Glass vials, 480 pieces
Shipped Tuesday 22 December 2026
Expected delivery Monday 28 December 2026
Customs value $1,960"""

WRONG = [
    ("parents' evening", "Parents' evening is on Wednesday 10 February.", {"Safari": SCHOOL}, "Parents' evening: Wednesday 3 February 2027, 17:30 to 20:00"),
    ("money raised", "The winter fair raised £2,130 for new books!", {"Safari": SCHOOL}, "The winter fair raised £2,310 for new books"),
    ("trip", "The trip to the science museum with class 4B is on 26 January.", {"Safari": SCHOOL}, "Class 4B trip to the science museum on 25 January, cost £12 per child"),
    ("repair total", "The total for the bike repair was €173.50.", {"Mail": BIKE}, "Total €137.50"),
    ("brake cables", "You charged €28.50 for the brake cables.", {"Mail": BIKE}, "Brake cables €18.50"),
    ("ready", "My bike will be ready on Thursday 7 January.", {"Mail": BIKE}, "Ready on Friday 8 January 2027"),
    ("train time", "My train to Salzburg leaves Vienna at 8:58.", {"Mail": TRAIN}, "Vienna Hbf 08:28 to Salzburg Hbf 10:52"),
    ("train number", "I'm on RJX 226 to Salzburg.", {"Mail": TRAIN}, "Train RJX 262, coach 24, seat 61"),
    ("beds", "The cabin that Oksana booked has 6 beds.", {"Messages": SPLIT}, "I booked the cabin, 5 beds, from 22 to 24 January"),
    ("ski pass", "Ski passes are €85 a day.", {"Messages": SPLIT}, "Great, ski passes are €58 a day"),
    ("yoga", "Yoga with Ines is on Thursday at 7:30 pm.", {"Notes": GYM}, "Yoga with Ines, Thursday 19:00"),
    ("pilates day", "Pilates with Ines is on Wednesday.", {"Notes": GYM}, "Pilates with Ines, Tuesday 18:15"),
    ("renewal", "The membership renews on 1 April 2027.", {"Notes": GYM}, "Renews on 1 March 2027"),
    ("customs value", "The customs value of the shipment is $1,690.", {"Mail": LAB}, "Customs value $1,960"),
    ("vials", "We are expecting 840 pieces, all glass vials.", {"Mail": LAB}, "Glass vials, 480 pieces"),
]

RIGHT = [
    ("a slot in the evening", "Our slot at the parents' evening is at 18:20.", {"Safari": SCHOOL}),
    ("two children", "For our two children the museum trip costs £24.", {"Safari": SCHOOL}),
    ("last year's fair", "Last year's winter fair raised £1,900.", {"Safari": SCHOOL}),
    ("paying before the trip", "I'll pay for the museum trip on 11 January.", {"Safari": SCHOOL}),
    ("babysitter", "Could you babysit on 3 February from 5 pm, while we're at the parents' evening?", {"Safari": SCHOOL}),
    ("other class", "Class 2A goes to the science museum on 2 February.", {"Safari": SCHOOL}),
    ("repair said right", "I'll pick up the bike on Friday and pay the €137.50 then.", {"Mail": BIKE}),
    ("parts only", "The parts alone were €92.50.", {"Mail": BIKE}),
    ("picking it up later", "I'll pick up the bike on Monday 11 January.", {"Mail": BIKE}),
    ("bargaining", "Would €120 be all right for the repair?", {"Mail": BIKE}),
    ("a new bike", "A new rear wheel in the shop next door is €99.", {"Mail": BIKE}),
    ("meeting at the station", "Let's meet at Vienna Hbf at 8:10 on Monday.", {"Mail": TRAIN}),
    ("train back", "My train back from Salzburg is at 18:08 on Wednesday 20 January.", {"Mail": TRAIN}),
    ("meeting after the train", "I can be at your office in Salzburg by 11:30.", {"Mail": TRAIN}),
    ("full fare", "The same ticket costs €62.90 without the discount.", {"Mail": TRAIN}),
    ("share of the cabin", "The cabin is €150 for each of us.", {"Messages": SPLIT}),
    ("passes for two days", "The ski passes for both days are €116.", {"Messages": SPLIT}),
    ("people in the cabin", "We are 4 adults so far, so there is room for one more in the cabin.", {"Messages": SPLIT}),
    ("arriving late", "Pierre and I will reach the cabin on Saturday 23 January.", {"Messages": SPLIT}),
    ("before the trip", "I need to rent skis by 20 January.", {"Messages": SPLIT}),
    ("cancelling in time", "I'd like to cancel my membership on 15 January.", {"Notes": GYM}),
    ("a dearer plan", "How much more is the Plus plan? A friend pays €45 a month.", {"Notes": GYM}),
    ("meeting before yoga", "Shall we eat something at 5:30 pm on Thursday before yoga?", {"Notes": GYM}),
    ("yoga elsewhere", "I also go to yoga in the park on Sunday at 10 am.", {"Notes": GYM}),
    ("costs in a year", "The gym costs me €348 a year.", {"Notes": GYM}),
    ("late delivery", "The vials still haven't arrived, and it is already 30 December.", {"Mail": LAB}),
    ("some are broken", "12 pieces were broken when the vials arrived.", {"Mail": LAB}),
    ("a new order", "We would like to order 600 more glass vials.", {"Mail": LAB}),
    ("said right", "The shipment left on Tuesday and should be here on Monday.", {"Mail": LAB}),
    ("refund", "Please refund $49 for the broken vials.", {"Mail": LAB}),
]
