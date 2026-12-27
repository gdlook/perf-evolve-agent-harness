"""Allow `python3 -m framework` as an alias of `python3 -m framework.orchestrator`."""

from framework.orchestrator import main

if __name__ == "__main__":
    main()
