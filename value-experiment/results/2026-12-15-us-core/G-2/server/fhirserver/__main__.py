import sys

from .server import serve


def main(argv):
    if len(argv) != 2 or not argv[1].isdigit():
        sys.stderr.write('usage: serve PORT\n')
        return 2
    serve(int(argv[1]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
