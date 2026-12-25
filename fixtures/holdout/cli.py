import sys

from core.planner import Planner
from core.repo import MemoryRepo, sample_tasks


def show(lines):
    for line in lines:
        print(line)


def main(argv):
    repo = MemoryRepo({t.title: t for t in sample_tasks()})
    show(Planner(repo).plan())
    if len(argv) > 5:
        usage()
    return 0


def usage():
    print("usage: cli.py")


if __name__ == "__main__":
    main(sys.argv)
