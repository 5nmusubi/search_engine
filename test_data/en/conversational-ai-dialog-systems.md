# Conversational AI and Dialog System Architecture

## Intent Classification and Routing

### Intent Taxonomy

| Intent Category | Examples | Handler |
|----------------|----------|---------|
| Informational | "What are your hours?", "Tell me about pricing" | FAQ Agent |
| Transactional | "Book a flight", "Cancel my order" | Transaction Agent |
| Navigational | "Show me my account", "Go to settings" | Navigation Agent |
| Troubleshooting | "My payment failed", "Can't log in" | Support Agent |
| Feedback | "This is great", "I have a complaint" | Feedback Agent |

### NLU Pipeline

```
User Input: "I want to change my flight to Tokyo next Tuesday"
    ↓
Tokenization: ["I", "want", "to", "change", "my", "flight", "to", "Tokyo", "next", "Tuesday"]
    ↓
Intent Classification: modify_booking (confidence: 0.92)
    ↓
Entity Extraction:
  - destination: "Tokyo" (LOCATION)
  - date: "next Tuesday" → 2025-04-01 (DATE)
  - action: "change" (MODIFY_ACTION)
    ↓
Slot Filling:
  - booking_id: [MISSING] → prompt user
  - new_destination: "Tokyo" ✓
  - new_date: "2025-04-01" ✓
    ↓
Dialog Act: request_missing_slot(booking_id)
```

## Slot Filling Strategies

### Required vs Optional Slots

```json
{
  "intent": "book_restaurant",
  "slots": {
    "restaurant_name": {"required": true, "prompt": "Which restaurant?"},
    "date": {"required": true, "prompt": "When would you like to dine?"},
    "time": {"required": true, "prompt": "What time?"},
    "party_size": {"required": true, "prompt": "How many guests?"},
    "special_requests": {"required": false, "default": "none"}
  }
}
```

### Multi-Turn Slot Filling

When users provide partial information, the system must track which slots
are filled and which still need to be collected:

```
Turn 1: User: "Book a table at Sushi Zen"
         → restaurant_name: "Sushi Zen" ✓, date: ?, time: ?, party_size: ?
         Bot: "For when would you like to book?"

Turn 2: User: "Tomorrow at 7"
         → date: "2025-04-01" ✓, time: "19:00" ✓, party_size: ?
         Bot: "How many guests will be joining?"

Turn 3: User: "4 people"
         → party_size: 4 ✓
         → All required slots filled → Execute booking
```

## Anaphora Resolution

Resolving pronouns and references to previously mentioned entities:

```
User: "Show me flights to Paris"
Bot: "Here are 3 flights to Paris..."
User: "How much is the first one?"     ← "the first one" = flight[0]
User: "Book it for me"                  ← "it" = flight[0]
User: "Actually, change that to London" ← "that" = flight[0].destination
```

## Context Management

### Dialog State Tracking

```json
{
  "session_id": "sess_abc123",
  "turn_count": 5,
  "current_intent": "modify_booking",
  "slots": {
    "booking_id": "BK-789",
    "new_destination": "Tokyo",
    "new_date": "2025-04-01"
  },
  "history": [
    {"role": "user", "content": "Show my bookings"},
    {"role": "assistant", "content": "You have 2 active bookings..."},
    {"role": "user", "content": "Change the Tokyo one to next week"}
  ],
  "entities_in_context": [
    {"type": "booking", "id": "BK-789", "destination": "Tokyo"},
    {"type": "booking", "id": "BK-456", "destination": "London"}
  ],
  "fallback_count": 0
}
```

## Fallback Response Strategies

When the system cannot understand or fulfill a request:

1. **Clarification**: "I'm not sure I understand. Could you rephrase that?"
2. **Guided options**: "I can help with bookings, cancellations, or account questions."
3. **Confidence threshold**: If intent confidence < 0.6, ask for clarification
4. **Escalation**: After 2 failed attempts, offer human agent transfer
5. **Graceful degradation**: "I can't process that right now. Here's a link to..."
