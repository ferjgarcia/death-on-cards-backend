# There 61 cards in total and 1 more that is Murderer escapes!
MASTER_CARD_SPECS = [
    ({"name": "Not so fast...", "type": "INSTANT", "ubication": "DECK"}, 10),
    ({"name": "Harley Quin Wildcard", "type": "DETECTIVE"}, 4),
    ({"name": "Adriane OLiver", "type": "DETECTIVE"}, 3),
    ({"name": "Miss Marple", "type": "DETECTIVE"}, 3),
    ({"name": "Parker Pyne", "type": "DETECTIVE"}, 3),
    ({"name": "Lady Eileen 'Bundle' Brent", "type": "DETECTIVE"}, 3),
    ({"name": "Hercule Poirot", "type": "DETECTIVE"}, 3),
    ({"name": "Tommy Beresford", "type": "DETECTIVE"}, 2),
    ({"name": "Tuppence Beresford", "type": "DETECTIVE"}, 2),
    ({"name": "Mr Satterthwaite", "type": "DETECTIVE"}, 2),
    ({"name": "Blackmailed", "type": "DEVIOUS"}, 1),
    ({"name": "Social Faux Pas", "type": "DEVIOUS"}, 3),
    ({"name": "Delay the murderer's escape!", "type": "EVENT"}, 3),
    ({"name": "Point your suspicions", "type": "EVENT"}, 3),
    ({"name": "Dead card folly", "type": "EVENT"}, 3),
    ({"name": "Another Victim", "type": "EVENT"}, 2),
    ({"name": "Look into the ashes", "type": "EVENT"}, 3),
    ({"name": "Card trade", "type": "EVENT"}, 3),
    ({"name": "And then there was one more...", "type": "EVENT"}, 2),
    ({"name": "Early train to paddington", "type": "EVENT"}, 2),
    ({"name": "Cards off the table", "type": "EVENT"}, 1),
    # name="Murderer escapes!",
    # ({"name": "Murderer escapes!", "type": "EVENT"}, 1)
    # Those cards there isn't in the deck, because are secrets
    # {"name": "S", "type": CardType.SECRET}
    # {"name": "YOU'RE THE MURDERER!!", "type": CardType.SECRET}
    # {"name": "YOU'RE THE ACCOMPLICE!", "type": CardType.SECRET}
]
VALID_PLAY = [
    ({"name": "Miss Marple"}, 3),
    ({"name": "Parker Pyne"}, 2),
    ({"name": "Lady Eileen 'Bundle' Brent"}, 2),
    ({"name": "Hercule Poirot"}, 3),
    ({"name": "Tommy Beresford"}, 2),
    ({"name": "Tuppence Beresford"}, 2),
    ({"name": "Harley Quin Wildcard"}, 4),
    ({"name": "Mr Satterthwaite"}, 2),
]

WILDCARD = [
    ({"name": "Harley Quin Wildcard"}, 4),
    ({"name": "Adriane OLiver"}, 3),
]

VALID_COMBINATIONS = [
    {"Tuppence Beresford", "Tuppence Beresford"},
    {"Tommy Beresford", "Tommy Beresford"},
    {"Tuppence Beresford", "Tommy Beresford"},
    {"Tuppence Beresford", "Harley Quin Wildcard"},
    {"Tommy Beresford", "Harley Quin Wildcard"},
]
