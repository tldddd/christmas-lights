import csv
from pathlib import Path
from lights import Light


class Sequence:
    def __init__(self) -> None:
        self.name: str = ""  # This is the file name.
        self.rows: list[Row] = []
        self.repeat = True  # Most patterns keep playing until someone stops them.


class Row:
    def __init__(self) -> None:
        self.time: float = 0
        self.values: list[SequenceValue] = []
        self.contenders = None  # Last Light Standing records who is still in.


class SequenceValue:
    def __init__(self) -> None:
        self.light: Light = None
        self.state: bool = False


def load_sequences(lights: list[Light]) -> list[Sequence]:
    folder_path = Path(__file__).resolve().parent / "sequences"
    sequence_files = list(folder_path.glob("*.csv"))
    
    print(f"{len(sequence_files)} number of seq found.")

    sequences: list[Sequence] = []

    for sequence_file in sequence_files:
        try:
            print(f"Reading file {sequence_file}")
            seq = read_sequence_file(sequence_file, lights)
            sequences.append(seq)
        except Exception as e:
            print(f"Unable to read {sequence_file.stem}")

    return sequences


def read_sequence_file(file_path: Path, lights: list[Light]) -> Sequence:
    sequence = Sequence()
    sequence.name = file_path.stem

    with open(file_path) as csv_file:
        csv_reader = csv.DictReader(csv_file, delimiter=",")
        for csv_row in csv_reader:
            row = to_row(csv_row, lights)
            sequence.rows.append(row)

    return sequence


def to_row(csv_row: dict[str, str], lights: list[Light]) -> Row:
    row = Row()
    row.time = float(csv_row["time"])

    # Visit every relay on every row. Look up each column by its name
    # so the CSV still works if we move the columns around.
    for light in lights:
        step = SequenceValue()
        step.light = light

        # If a column is missing, turn that light off. Otherwise a light
        # from the previous pattern could get left on for the whole show.
        value = csv_row.get(light.seq_code)
        if value:
            step.state = value.strip().lower() == "true"

        row.values.append(step)

    return row
