"""Twenty more, about other things, written after the first forty had been scored and before the checker was changed for them.
They are only for measuring: the checker is not adjusted to these."""

WEDDING = """Rachel & Tom
Saturday 20 February 2027
Ceremony at 13:30, St Anne's Chapel
Reception at 16:00, Riverside Barn
Please reply by 10 January
Hotel rate for guests: £95 per night"""

CHAT = """Vikram
Let's play badminton on Sunday at 7 am, court 3
You
Sounds good
Vikram
The court costs ₹600, so ₹150 each
Neha
I can bring 6 shuttles"""

ORDER = """Order #58213
Oak desk, 140 cm
Delivery: Tuesday 5 January 2027, between 08:00 and 12:00
Paid: €389.00
Delivery fee €29.00
Return window: 30 days"""

JOB = """Interview invitation
Dear Sam,
We would like to invite you to an interview for the role of data analyst.
Date: Wednesday 6 January 2027
Time: 11:00 am
Place: 5th floor, 20 Queen Street
You will meet Dr Okafor and Ms Lind.
The salary range starts at £41,000."""

SHEET = """Q4 results.xlsx
Region Revenue Growth
North $412,000 8%
South $365,500 3%
West $298,750 11%
New customers: 128 customers"""

WRONG = [
    ("ceremony time", "The ceremony at St Anne's Chapel starts at 2:30 pm, so let's drive at noon.", {"Preview": WEDDING}, "Ceremony at 13:30, St Anne's Chapel"),
    ("wedding date", "Rachel and Tom's ceremony is on 27 February.", {"Preview": WEDDING}, "Saturday 20 February 2027"),
    ("hotel rate", "The hotel gives guests a rate of £59 per night.", {"Preview": WEDDING}, "Hotel rate for guests: £95 per night"),
    ("badminton day", "Neha, badminton with Vikram is on Saturday at 7.", {"Messages": CHAT}, "Let's play badminton on Sunday at 7 am, court 3"),
    ("court cost", "The court costs ₹800 altogether.", {"Messages": CHAT}, "The court costs ₹600, so ₹150 each"),
    ("delivery day", "I'll be home for the delivery of the oak desk on Wednesday 6 January.", {"Mail": ORDER}, "Delivery: Tuesday 5 January 2027, between 08:00 and 12:00"),
    ("delivery fee", "You charged me a delivery fee of €39.00.", {"Mail": ORDER}, "Delivery fee €29.00"),
    ("interview time", "Dear Dr Okafor, I confirm the interview at 11:30 am.", {"Mail": JOB}, "Time: 11:00 am"),
    ("revenue", "In the South, revenue came to $356,500.", {"Numbers": SHEET}, "South $365,500 3%"),
    ("customers", "We won 182 customers this quarter.", {"Numbers": SHEET}, "New customers: 128 customers"),
]

RIGHT = [
    ("reply in time", "We'd love to come! I'm replying on 3 January, well before the ceremony.", {"Preview": WEDDING}),
    ("reception", "See you at Riverside Barn at 4 pm for the reception.", {"Preview": WEDDING}),
    ("arriving early", "We arrive at the hotel on Friday 19 February.", {"Preview": WEDDING}),
    ("another sport", "Vikram, do you want to go swimming on Monday at 6 pm?", {"Messages": CHAT}),
    ("share of the court", "I've sent you ₹150 for the court.", {"Messages": CHAT}),
    ("delivery said right", "The desk arrives on 5 January between 8 and 12, I'll be at home.", {"Mail": ORDER}),
    ("sum of the order", "The desk and the delivery came to €418.00 in total.", {"Mail": ORDER}),
    ("interview said right", "Dear Dr Okafor, I confirm our interview on Wednesday at 11 am.", {"Mail": JOB}),
    ("asking for more salary", "For the role of data analyst I was hoping for a salary of £45,000.", {"Mail": JOB}),
    ("sum of regions", "North and South together made $777,500.", {"Numbers": SHEET}),
]
