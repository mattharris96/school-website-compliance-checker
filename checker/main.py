"""Compatibility entry point. No web server or FastAPI dependency."""
from .audit import main

if __name__ == '__main__':
    main()
