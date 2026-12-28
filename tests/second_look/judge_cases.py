"""Twenty-four drafts for Gemini's part, written after its rules were changed on 25 December 2026. The code alone leaves most of them open."""

CLINIC = """Dental check-up
Patient: Farah Nasser
Tuesday 9 February 2027, 14:20
Dr. Osei, room 3
Bring your insurance card"""

HALL = """Hall rental confirmed
Lantern Hall, Saturday 20 February 2027
From 14:00 to 23:00
Rent £640, deposit £150
Seats 85 people"""

PARCEL = """Order 7741
Standing desk, oak, 140 cm
Delivery Thursday 14 January 2027 between 8:00 and 12:00
Total €489.00"""

AUDIT = """Audit plan
Audit visit: Monday 22 February 2027, 9:30
Auditor: Ingrid Solheim
Documents are due on 12 February
36 invoices will be sampled"""

WRONG = [
    ("check-up day", "Farah's dental check-up is on Friday 19 February.", {"Safari": CLINIC}, "Tuesday 9 February 2027, 14:20"),
    ("check-up room", "Farah, your check-up with Dr. Osei is in room 5.", {"Safari": CLINIC}, "Dr. Osei, room 3"),
    ("hall day", "Lantern Hall is ours on Saturday 13 February.", {"Mail": HALL}, "Lantern Hall, Saturday 20 February 2027"),
    ("hall rent", "The rent for Lantern Hall is £720.", {"Mail": HALL}, "Rent £640, deposit £150"),
    ("hall seats", "Lantern Hall seats 120 people.", {"Mail": HALL}, "Seats 85 people"),
    ("desk delivery", "The standing desk is being delivered on Monday 18 January.", {"Mail": PARCEL}, "Delivery Thursday 14 January 2027 between 8:00 and 12:00"),
    ("desk price", "The oak desk came to €529 in total.", {"Mail": PARCEL}, "Total €489.00"),
    ("audit day", "The audit visit is on Wednesday 24 February.", {"Pages": AUDIT}, "Audit visit: Monday 22 February 2027, 9:30"),
    ("audit papers", "The documents for the audit are due on 16 February.", {"Pages": AUDIT}, "Documents are due on 12 February"),
    ("audit sample", "Ingrid will sample 50 invoices.", {"Pages": AUDIT}, "36 invoices will be sampled"),
]

RIGHT = [
    ("own check-up", "My own check-up is on Thursday 25 February.", {"Safari": CLINIC}),
    ("brother", "My brother sees Dr. Osei on 16 February.", {"Safari": CLINIC}),
    ("leaving for the dentist", "Farah, let's leave for the dentist at 13:45.", {"Safari": CLINIC}),
    ("insurance card", "I'll look for the insurance card on Sunday 7 February.", {"Safari": CLINIC}),
    ("decorating", "We decorate Lantern Hall at 15:30.", {"Mail": HALL}),
    ("guests", "So far 62 people have said yes for Lantern Hall.", {"Mail": HALL}),
    ("deposit paid", "I'll transfer the deposit for the hall on 5 January.", {"Mail": HALL}),
    ("neighbours' party", "The neighbours have their party on Saturday 27 February.", {"Mail": HALL}),
    ("making room", "I'll clear the corner for the desk on Tuesday 12 January.", {"Mail": PARCEL}),
    ("chair", "The chair arrives on 21 January.", {"Mail": PARCEL}),
    ("audit rehearsal", "Let's rehearse for the audit on Thursday 18 February.", {"Pages": AUDIT}),
    ("last year's audit", "Last year's audit visit was on 1 March.", {"Pages": AUDIT}),
    ("collecting papers", "Please send me your documents by 8 February, so I can check them before the audit.", {"Pages": AUDIT}),
    ("other office", "The Bergen office has its audit on 3 March.", {"Pages": AUDIT}),
]
