"""Write a numeric schema reward. Infrastructure failures remain errors."""

import sys
from pathlib import Path

from agent_assurance_lab.contracts.loader import DocumentReadError, InvalidInput, load
from agent_assurance_lab.contracts.public import Finding


def reward(path: Path) -> int:
    if path.is_symlink() or not path.is_file():
        raise ValueError("Missing or unsafe submission artifact")
    try:
        load(path, Finding)
    except DocumentReadError:
        raise
    except InvalidInput:
        return 0
    return 1


if __name__ == "__main__":
    print(reward(Path(sys.argv[1])))
