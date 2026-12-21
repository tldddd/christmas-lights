import random
from sequences import Sequence, Row, SequenceValue
from lights import Light


def last_light_standing(lights: list[Light]) -> Sequence:
    game = Sequence()
    game.name = "Last Light Standing"
    game.repeat = False  # Play just once, then leave all eight lights on.

    # Make a copy so removing players never changes the phone's list.
    remaining = lights.copy()

    # Flash twice to signal the start. Nobody is out yet!
    for flash in range(2):
        game.rows.append(standing_row(lights, remaining, 0.5))
        game.rows.append(standing_row(lights, remaining, 0.5, dark=True))

    # Show the players for two seconds, then take one name out of the hat.
    # A name we take out can't be picked again.
    while len(remaining) > 1:
        game.rows.append(standing_row(lights, remaining, 2))
        unlucky = random.choice(remaining)
        remaining.remove(unlucky)

    # Just one player left! Flash the winner four times, then keep it lit
    # for five seconds so everyone can see who won.
    for flash in range(4):
        game.rows.append(standing_row(lights, remaining, 0.25))
        game.rows.append(standing_row(lights, remaining, 0.25, dark=True))
    game.rows.append(standing_row(lights, remaining, 5))
    game.rows.append(set_all_row(lights, True, 0))
    return game


def standing_row(lights, remaining, seconds, dark=False):
    # A light can be off for a flash and still be in the game. Save the
    # players separately so the phone never loses sight of the winner.
    row = set_all_row(lights, False, seconds)
    row.contenders = []
    for step in row.values:
        if step.light in remaining:
            row.contenders.append(step.light.id)
            step.state = not dark
    return row


def inorout(lights: list[Light], round_count: int) -> Sequence:
    # Create
    game = Sequence()
    game.name = "In or Out"
    
    for i in range(round_count):
        game_round = create_round(lights)
        game.rows.extend(game_round)
    
    return game


def create_round(lights: list[Light]) -> list[Row]:
    # Flash
    row_1 = set_all_row(lights, True, 0.5)
    row_2 = set_all_row(lights, False, 0.5)
    row_3 = set_all_row(lights, True, 0.5)
    row_4 = set_all_row(lights, False, 0.5)
    
    # All on while people choose
    row_5 = set_all_row(lights, True,6)
    
    # All on, except a random one is not
    result_row = set_all_row(lights, True,6)
    random_sequence_value = random.choice(result_row.values)
    random_sequence_value.state = False
    
    game_round = [
        row_1,
        row_2,
        row_3,
        row_4,
        row_5,
        result_row
    ]
    
    return game_round


def set_all_row(lights: list[Light], state: bool, time: float) -> Row:
    row = Row()
    row.time = time
    
    for light in lights:
        value = SequenceValue()
        value.light = light
        value.state = state
        row.values.append(value)
        
    return row
