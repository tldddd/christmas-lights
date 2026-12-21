def setmode(board: str):
    print(f"Set mode to {board}")

def setup(pin: int, type: str, initial=None):
    print(f"Setup pin {pin} to {type}, starting at {initial}")

def output(pin: int, value: str):
    print(f"Set pin {pin} to {value}")

def cleanup():
    print("Clean up GPIO")

BOARD = "BOARD"
OUT = "OUT"
LOW = "LOW"
HIGH = "HIGH"