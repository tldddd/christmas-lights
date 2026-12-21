import RPi.GPIO as GPIO


class Light:
    def __init__(self, name: str, id: int, pin: int, seq_code: str) -> None:
        self.name: str = name
        self.id: int = id
        self.pin: int = pin
        self.state: bool = False
        self.seq_code: str = seq_code


# A list keeps the buttons in relay order, 1 to 8.
# Each line gives the name, relay number, physical pin and CSV code.
def load_lights() -> list[Light]:
    lights = [
        Light("Christmas Tree", 1, 7, "tree"),
        Light("Present", 2, 11, "present"),
        Light("Ho Ho Ho Train", 3, 12, "train"),
        Light("Dangly Lights", 4, 13, "dangly"),
        Light("Ladder", 5, 15, "ladder"),
        Light("Candy Cane", 6, 16, "candy"),
        Light("Snowman", 7, 18, "snowman"),
        Light("Holly", 8, 22, "holly"),
    ]

    return lights


def setup_pins(lights: list[Light]):
    for light in lights:
        # Start LOW so a night-time restart doesn't flash the lights.
        GPIO.setup(light.pin, GPIO.OUT, initial=GPIO.LOW)
        light.state = False


def on(light: Light):
    print(f"Turning {light.name} ON.")
    set_light(light, True)


def off(light: Light):
    print(f"Turning {light.name} OFF.")
    set_light(light, False)


def set_light(light: Light, state: bool):
    gpio_value = GPIO.LOW
    if state:
        gpio_value = GPIO.HIGH

    # Send the signal first. Then remember it for the phone and player.
    GPIO.output(light.pin, gpio_value)
    light.state = state


def setup_gpio():
    GPIO.setmode(GPIO.BOARD)


def clean_gpio():
    GPIO.cleanup()
