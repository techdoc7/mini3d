"""Run the same CLI from a source checkout or installed package."""

from .cli import main

if __name__ == '__main__':
    raise SystemExit(main())
