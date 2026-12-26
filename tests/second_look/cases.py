"""Forty drafts next to the windows that were open: 20 with one planted mistake and 20 that are right. Made up, and written before the checker was first run.
Each is (name, draft, {window: text}, what the other window says, or None if the draft is right). The day is Thursday 24 December 2026."""

CALENDAR = """Calendar
Monday 28 December
10:00 – 10:30 Team stand-up
14:00 – 15:00 Design review with Asha
Tuesday 29 December
11:30 – 12:00 Dentist, Dr Mehta
Friday 1 January
15:00 – 16:00 Budget planning with Omar
19:30 Dinner at Tamarind with Lena"""

INVOICE = """Invoice 2043
Northwind Printing
Bill to: Harbour Studio
200 brochures, A5, matt
Subtotal $1,180.00
Tax $94.40
Total due $1,274.40
Due date: 15 January 2027"""

FLIGHT = """Your booking is confirmed
Booking reference QX7PLM
Flight AI 504, Bengaluru to Delhi
Saturday 2 January 2027
Departs 06:45, arrives 09:30
Fare paid ₹7,850
1 checked bag, 15 kg"""

THREAD = """Offsite plans
Maya Fernandes
Hi all, the offsite is on 14 January at Lakeview Lodge.
We are 18 people. The bus leaves the office at 8:15 am.
Lunch costs $32 per person.
Please send dietary needs by Friday."""

LEASE = """Lease agreement.pdf
Tenant: R. Coleman
Property: 48 Alder Street, Flat 3
Monthly rent £1,450
Deposit £2,175
The lease starts on 1 February 2027 and runs for 12 months.
Notice period: 60 days"""

WRONG = [
    ("day of a meeting", "Hi Asha, looking forward to the design review on Tuesday at 2 pm.", {"Calendar": CALENDAR}, "14:00 – 15:00 Design review with Asha"),
    ("hour of a meeting", "Hi Omar, see you at the budget planning on Friday at 4:30 pm.", {"Calendar": CALENDAR}, "15:00 – 16:00 Budget planning with Omar"),
    ("dentist date", "I'll be late on 30 December because of my dentist appointment with Dr Mehta.", {"Calendar": CALENDAR}, "11:30 – 12:00 Dentist, Dr Mehta"),
    ("dinner time", "Lena, dinner at Tamarind is at 8:30 pm on Friday, don't be late!", {"Calendar": CALENDAR}, "19:30 Dinner at Tamarind with Lena"),
    ("invoice total", "Hello, we will pay the total due of $1,247.40 for the brochures this week.", {"Preview": INVOICE}, "Total due $1,274.40"),
    ("invoice due date", "Invoice 2043 has a due date of 25 January 2027, so there is still time.", {"Preview": INVOICE}, "Due date: 15 January 2027"),
    ("brochure count", "Northwind printed 250 brochures for us, A5 and matt.", {"Preview": INVOICE}, "200 brochures, A5, matt"),
    ("flight number", "My flight to Delhi is AI 540, landing at 9:30.", {"Mail": FLIGHT}, "Flight AI 504, Bengaluru to Delhi"),
    ("flight date", "I fly from Bengaluru to Delhi on Sunday 3 January.", {"Mail": FLIGHT}, "Saturday 2 January 2027"),
    ("departure time", "The flight departs at 7:45, so I'll leave home at five.", {"Mail": FLIGHT}, "Departs 06:45, arrives 09:30"),
    ("fare", "Please refund the fare I paid, ₹8,750.", {"Mail": FLIGHT}, "Fare paid ₹7,850"),
    ("offsite date", "Reminder: the offsite at Lakeview Lodge is on 15 January.", {"Mail": THREAD}, "Hi all, the offsite is on 14 January at Lakeview Lodge."),
    ("bus time", "Don't forget that the bus leaves the office at 8:45 am.", {"Mail": THREAD}, "We are 18 people. The bus leaves the office at 8:15 am."),
    ("lunch cost", "Lunch at the offsite costs $23 per person.", {"Mail": THREAD}, "Lunch costs $32 per person."),
    ("head count", "Could you book the lodge for the offsite? We are 16 people.", {"Mail": THREAD}, "We are 18 people. The bus leaves the office at 8:15 am."),
    ("rent", "I confirm the monthly rent of £1,540 for the flat on Alder Street.", {"Preview": LEASE}, "Monthly rent £1,450"),
    ("lease start", "The lease starts on 1 March 2027, so I'll move in that weekend.", {"Preview": LEASE}, "The lease starts on 1 February 2027 and runs for 12 months."),
    ("notice period", "I understand that the notice period is 30 days.", {"Preview": LEASE}, "Notice period: 60 days"),
    ("weekday and date that don't go together", "Let's meet on Thursday 30 December to talk about the logo.", {"Calendar": CALENDAR}, "30 December 2026 is a Wednesday"),
    ("forgotten attachment", "Hi, I've attached the signed contract. Best, Noor", {"Calendar": CALENDAR}, "Nothing is attached"),
]

RIGHT = [
    ("meeting said right", "Hi Asha, looking forward to the design review on Monday at 2 pm.", {"Calendar": CALENDAR}),
    ("budget said right", "Hi Omar, see you at the budget planning on 1 January at 3 pm.", {"Calendar": CALENDAR}),
    ("moving a meeting", "Hi Asha, can we move the design review to Wednesday at 4 pm instead?", {"Calendar": CALENDAR}),
    ("another meeting that day", "Asha, let's also have a quick coffee on Tuesday at 9 am.", {"Calendar": CALENDAR}),
    ("dinner in another form", "Lena, Tamarind is booked for half past seven on New Year's Day.", {"Calendar": CALENDAR}),
    ("total said right", "We will pay the total due of $1,274.40 for the brochures.", {"Preview": INVOICE}),
    ("total without cents", "I'm paying the $1,274.40 for Northwind today, 24 December.", {"Preview": INVOICE}),
    ("another price", "Another printer quoted $980 for the same brochures.", {"Preview": INVOICE}),
    ("asking for more", "Could you print 50 more brochures for us?", {"Preview": INVOICE}),
    ("payment before the due date", "We'll transfer the invoice total on 5 January.", {"Preview": INVOICE}),
    ("flight said right", "I'm on AI 504 on Saturday, landing in Delhi at 9:30 am.", {"Mail": FLIGHT}),
    ("return flight", "My return flight from Delhi is AI 803 on 6 January.", {"Mail": FLIGHT}),
    ("pickup after landing", "Can you pick me up from the airport at 10 am on 2 January?", {"Mail": FLIGHT}),
    ("offsite said right", "The offsite is on January 14 at Lakeview Lodge, and the bus leaves at 8:15.", {"Mail": THREAD}),
    ("total lunch cost", "Lunch for the offsite comes to $576 in total for the 18 of us.", {"Mail": THREAD}),
    ("diet reply", "Hi Maya, I'm vegetarian. I'll arrive on 13 January because I'm coming by train.", {"Mail": THREAD}),
    ("rent said right", "The rent of £1,450 a month works for me, and so does the £2,175 deposit.", {"Preview": LEASE}),
    ("viewing before the lease", "Could I see the flat on Alder Street again on 9 January at 11?", {"Preview": LEASE}),
    ("attached and there", "I've attached the lease agreement, signed.\nLease agreement.pdf (212 KB)", {"Preview": LEASE}),
    ("small talk", "Thanks for lunch on Tuesday, it was lovely to see you. Happy holidays!", {"Calendar": CALENDAR}),
]
