"""Fifty-five drafts for the final measurement. They were written and committed before the checker was changed after its first two scores,
and the checker is not adjusted to them. Many of the right ones differ from a window for a good reason."""

MOVED = """Re: Kitchen fitting
Paula Reyes
Hello, the fitting is planned for Monday 11 January at 9 am.
Paula Reyes
Sorry, our van is in the garage. The fitting has moved to Thursday 14 January at 9 am.
Your deposit of $600 has arrived. The remaining $2,400 is due after the fitting."""

WEEK = """Week 53
Monday 28 December
09:00 – 09:30 Stand-up
11:00 – 12:00 Interview: Julia Brandt
Tuesday 29 December
09:00 – 09:30 Stand-up
11:00 – 12:00 Interview: Kofi Mensah
16:00 – 16:45 Call with the tax adviser
Wednesday 30 December
10:15 School concert, Mia"""

HOTEL = """Hotel Meridian, Lisbon
Confirmation number 77120934
Check-in Friday 8 January 2027 from 15:00
Check-out Monday 11 January 2027 until 11:00
2 guests, 3 nights
Total €468.00, breakfast included
Free cancellation until 5 January"""

TEAM = """#launch
Ingrid
Launch is on 19 January, 10 am London time
Bashir
that's 3:30 pm for us in Pune
Ingrid
Press kit goes out on 12 January. We have 40 journalists on the list.
Bashir
Budget is €12,000, we have spent €7,300 so far"""

QUOTE = """Quotation Q-318
Solar panels, 14 panels, 440 W each
Panels $6,860
Installation $3,150
Total $10,010
Valid until 31 January 2027
Warranty 25 years"""

CLINIC = """Greenfield Clinic
Appointment for Theo Marsh
Tuesday 5 January 2027 at 08:40
Dr Alvarez, room 12
Please arrive 10 minutes early.
Cancel at least 24 hours before."""

MINUTES = """Board minutes, 17 December 2026
Present: 9 members
The hall rent rises from £850 to £920 a month from March.
Next meeting: Tuesday 19 January 2027, 18:30, Town Hall
Membership fee stays at £45."""

RENTAL = """Car rental voucher
Pick-up: Porto Airport, Saturday 9 January 2027, 10:30
Drop-off: Faro Airport, Wednesday 13 January 2027, 17:00
Compact, 5 seats
Price: €212.50
Security deposit: €900 on your credit card"""

WRONG = [
    ("old date of a moved job", "Hi Paula, I'll be at home for the fitting on Monday 11 January.", {"Mail": MOVED}, "Sorry, our van is in the garage. The fitting has moved to Thursday 14 January at 9 am."),
    ("remaining sum", "I'll pay the remaining $2,600 after the fitting.", {"Mail": MOVED}, "Your deposit of $600 has arrived. The remaining $2,400 is due after the fitting."),
    ("interview of one of two", "Kofi Mensah has his interview on Monday at 11.", {"Calendar": WEEK}, "11:00 – 12:00 Interview: Kofi Mensah"),
    ("concert time", "Mia's school concert starts at 10:45 am.", {"Calendar": WEEK}, "10:15 School concert, Mia"),
    ("call time", "I have the call with our tax adviser at 3 pm on Tuesday.", {"Calendar": WEEK}, "16:00 – 16:45 Call with the tax adviser"),
    ("check-in day", "We check in at Hotel Meridian on Thursday 7 January.", {"Mail": HOTEL}, "Check-in Friday 8 January 2027 from 15:00"),
    ("nights", "We are staying at the Meridian for 4 nights.", {"Mail": HOTEL}, "2 guests, 3 nights"),
    ("hotel total", "The hotel in Lisbon costs €486.00 with breakfast.", {"Mail": HOTEL}, "Total €468.00, breakfast included"),
    ("cancellation", "There is free cancellation until 6 January.", {"Mail": HOTEL}, "Free cancellation until 5 January"),
    ("launch date", "Dear all, the launch is on 20 January.", {"Slack": TEAM}, "Launch is on 19 January, 10 am London time"),
    ("journalists", "The press kit goes out to 60 journalists.", {"Slack": TEAM}, "Press kit goes out on 12 January. We have 40 journalists on the list."),
    ("money spent", "So far we have spent €3,700 of the budget.", {"Slack": TEAM}, "Budget is €12,000, we have spent €7,300 so far"),
    ("installation", "Installation would be $3,510 according to your quotation.", {"Preview": QUOTE}, "Installation $3,150"),
    ("panels", "We'd like to go ahead with the 16 panels you quoted us.", {"Preview": QUOTE}, "Solar panels, 14 panels, 440 W each"),
    ("quotation total", "Your total of $10,100 is within our budget.", {"Preview": QUOTE}, "Total $10,010"),
    ("appointment hour", "Theo's appointment with Dr Alvarez is at 9:40 on Tuesday.", {"Safari": CLINIC}, "Tuesday 5 January 2027 at 08:40"),
    ("appointment day", "Theo will miss school on 6 January because of his appointment at Greenfield Clinic.", {"Safari": CLINIC}, "Tuesday 5 January 2027 at 08:40"),
    ("new rent", "From March, the hall rent will be £950 a month.", {"Pages": MINUTES}, "The hall rent rises from £850 to £920 a month from March."),
    ("board meeting", "The next meeting is on Wednesday 20 January at the Town Hall.", {"Pages": MINUTES}, "Next meeting: Tuesday 19 January 2027, 18:30, Town Hall"),
    ("drop-off", "We drop off the car at Faro Airport on Tuesday at 5 pm.", {"Mail": RENTAL}, "Drop-off: Faro Airport, Wednesday 13 January 2027, 17:00"),
    ("security deposit", "They will block a security deposit of €500 on my card.", {"Mail": RENTAL}, "Security deposit: €900 on your credit card"),
    ("no such day", "Shall we have lunch on Monday 5 January?", {"Calendar": WEEK}, "5 January 2027 is a Tuesday"),
    ("forgotten photos", "Hi Paula, the photos of the kitchen are attached.", {"Mail": MOVED}, "Nothing is attached"),
]

RIGHT = [
    ("new date of a moved job", "Hi Paula, Thursday 14 January at 9 am is fine for the fitting.", {"Mail": MOVED}),
    ("both dates", "So the fitting has moved from 11 January to 14 January, is that right?", {"Mail": MOVED}),
    ("whole price", "The kitchen fitting cost us $3,000 altogether.", {"Mail": MOVED}),
    ("paying in parts", "Could I pay $1,200 of the remaining sum in January and the rest in February?", {"Mail": MOVED}),
    ("the calendar is behind", "The fitting is on Thursday 14 January at 9 am, please keep the driveway free.", {"Mail": MOVED, "Calendar": "Calendar\nMonday 11 January\n09:00 Kitchen fitting, Paula"}),
    ("one of two interviews", "Julia, your interview is on Monday at 11.", {"Calendar": WEEK}),
    ("a free slot", "Are you free on Wednesday at 2 pm for a call?", {"Calendar": WEEK}),
    ("own stand-up", "Our stand-up in the Berlin office is at 9:30 am.", {"Calendar": WEEK}),
    ("leaving before an event", "I have to leave at 9:45 for Mia's school concert on Wednesday.", {"Calendar": WEEK}),
    ("last year's concert", "Last year the school concert was on 18 December.", {"Calendar": WEEK}),
    ("arrival after check-in", "We arrive at the hotel at about 7 pm on Friday.", {"Mail": HOTEL}),
    ("hotel said right", "We're at Hotel Meridian in Lisbon from 8 to 11 January.", {"Mail": HOTEL}),
    ("price per night", "The hotel works out at €156 per night.", {"Mail": HOTEL}),
    ("share of the hotel", "Your half of the hotel is €234.", {"Mail": HOTEL}),
    ("another hotel", "The Hotel Avenida was €540 for the same nights.", {"Mail": HOTEL}),
    ("landing on the day of check-in", "Our flight lands in Lisbon at 13:20 on Friday.", {"Mail": HOTEL}),
    ("time zone", "For the Pune team, the launch is at 3:30 pm.", {"Slack": TEAM}),
    ("time zone worked out", "In New York the launch is at 5 am.", {"Slack": TEAM}),
    ("money left", "We have €4,700 left for the launch.", {"Slack": TEAM}),
    ("rehearsal", "Let's rehearse the launch on 18 January at 2 pm.", {"Slack": TEAM}),
    ("asking for a better price", "Could you do the installation for $2,800?", {"Preview": QUOTE}),
    ("another offer", "SunWorks offered us 14 panels for $5,990.", {"Preview": QUOTE}),
    ("deciding in time", "We will decide about the solar panels by 15 January.", {"Preview": QUOTE}),
    ("arriving early", "Theo and I will be at the clinic at 8:30 on Tuesday.", {"Safari": CLINIC}),
    ("back at school", "Theo will be back at school at 10:30 on Tuesday, after his appointment.", {"Safari": CLINIC}),
    ("both rents", "The hall rent goes up from £850 to £920.", {"Pages": MINUTES}),
    ("rise in rent", "That makes the hall £70 more expensive each month.", {"Pages": MINUTES}),
    ("absent members", "At least 5 members should come to clean the hall on 9 January.", {"Pages": MINUTES}),
    ("car said right", "We pick up the car in Porto on 9 January at 10:30 and drop it off in Faro on the 13th.", {"Mail": RENTAL}),
    ("on the way", "On Monday 11 January we drive from Porto to Lisbon.", {"Mail": RENTAL}),
    ("extra insurance", "Full insurance for the rental car would be another €60.", {"Mail": RENTAL}),
    ("nothing in common", "Happy birthday, Nadia! See you at the party on 3 January at 8 pm.", {"Mail": RENTAL, "Calendar": WEEK}),
]
