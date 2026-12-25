from dataclasses import dataclass, field
from enum import Enum

from .tools import weight


class Level(str, Enum):
    EASY = "easy"
    HARD = "hard"


@dataclass
class Task:
    title: str
    level: Level = Level.EASY
    minutes: int = 30
    tags: list[str] = field(default_factory=list)

    def __post_init__(self):
        self.title = clean(self.title)

    @property
    def score(self):
        return weight(self.level.value) * self.minutes

    def __lt__(self, other):
        return self.score < other.score

    @classmethod
    def quick(cls, title):
        return cls(title, minutes=default_minutes())

    @staticmethod
    def parse_level(text):
        return Level(text.lower())


def clean(title):
    return " ".join(title.split())


def default_minutes():
    return 10
