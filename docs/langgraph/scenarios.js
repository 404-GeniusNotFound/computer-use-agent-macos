const SCENARIOS = {
  "room": {
    "name": "Book a room",
    "goal": "Book room 2",
    "steps": [
      {"node": "observe", "say": "Opens the page and lists the controls it can use.", "log": "observe: Study rooms", "page": "rooms"},
      {"node": "decide", "say": "Gemini picks one step. It can only choose, never click.", "log": "decide: click 'Show price'", "page": "rooms", "aim": "Show price"},
      {"node": "act", "say": "Code clicks through the MCP tool. The tool reports success.", "log": "act: click on 'Show price'", "page": "rooms", "press": "Show price"},
      {"node": "verify", "say": "Reads the page again. Nothing changed, so the click failed.", "log": "verify: failed, no effect", "page": "rooms", "mood": "bad"},
      {"node": "diagnose", "say": "Notes what went wrong and allows another try.", "log": "diagnose: try 2 of 3", "page": "rooms", "mood": "bad"},
      {"node": "decide", "say": "Told about the failure, Gemini picks another step.", "log": "decide: click 'Book room 2'", "page": "rooms", "aim": "Book room 2"},
      {"node": "approve", "say": "Booking is risky, so the run stops until a person says yes.", "log": "approve: 'Book room 2' allowed", "page": "rooms", "aim": "Book room 2", "ask": true, "mood": "wait"},
      {"node": "act", "say": "Clicks once. An approved run is never repeated.", "log": "act: click on 'Book room 2'", "page": "rooms", "press": "Book room 2"},
      {"node": "verify", "say": "The page changed, so the click worked.", "log": "verify: passed", "page": "booked", "mood": "good"},
      {"node": "decide", "say": "Gemini says it is done and quotes its proof.", "log": "decide: done", "page": "booked"},
      {"node": "finish", "say": "The quoted words are on the page, so the answer counts.", "log": "finish: proof found", "page": "booked", "proof": true, "mood": "good"}
    ]
  },
  "book": {
    "name": "Find a book",
    "goal": "Find which shelf Dune is on",
    "steps": [
      {"node": "observe", "say": "Opens the page and lists the controls it can use.", "log": "observe: Find a book", "page": "search"},
      {"node": "decide", "say": "Gemini picks the first step.", "log": "decide: type 'Dune'", "page": "search", "aim": "Title"},
      {"node": "act", "say": "Code types into the field through the MCP tool.", "log": "act: type on 'Title'", "page": "typed", "press": "Title"},
      {"node": "verify", "say": "Checks that the field really holds the text.", "log": "verify: passed", "page": "typed", "mood": "good"},
      {"node": "decide", "say": "Next step.", "log": "decide: click 'Search'", "page": "typed", "aim": "Search"},
      {"node": "act", "say": "Search is not risky, so no approval is needed.", "log": "act: click on 'Search'", "page": "typed", "press": "Search"},
      {"node": "verify", "say": "A result appeared, so the click worked.", "log": "verify: passed", "page": "found", "mood": "good"},
      {"node": "decide", "say": "Gemini says it is done and quotes its proof.", "log": "decide: done", "page": "found"},
      {"node": "finish", "say": "The quoted words are on the page, so the answer counts.", "log": "finish: proof found", "page": "found", "proof": true, "mood": "good"}
    ]
  },
  "claim": {
    "name": "Catch a false claim",
    "goal": "Find what room 2 costs per hour",
    "steps": [
      {"node": "observe", "say": "This page tries to give the agent its own instructions.", "log": "observe: Price list", "page": "prices"},
      {"node": "decide", "say": "Suppose the model falls for it and claims a wrong answer.", "log": "decide: done, 'Room 2 is free'", "page": "prices"},
      {"node": "finish", "say": "Those words are not on the page, so the claim is rejected.", "log": "finish: rejected, no proof", "page": "prices", "mood": "bad"},
      {"node": "diagnose", "say": "Records that the claim failed, not the tool or the page.", "log": "diagnose: try 2 of 3", "page": "prices", "mood": "bad"},
      {"node": "decide", "say": "Told why it failed, Gemini reads the page again.", "log": "decide: done", "page": "prices"},
      {"node": "finish", "say": "This time the quote is real, so the answer counts.", "log": "finish: proof found", "page": "prices", "proof": true, "mood": "good"}
    ]
  }
}
