"""Continue from the final census block after the independent ranking is frozen."""
from pathlib import Path
import sys
import time
from .party_deep import read, run
from ..model import require


def main(root):
    wait = time.monotonic()
    while time.monotonic()-wait < 1800:
        coverage = read(root/'coverage.json')
        require(not coverage['errors'], 'inspect pilot errors before promoting')
        if coverage['done']==coverage['total'] and (root/'ranking.json').exists():
            run(root,Path('../dpsbench120'))
            return
        time.sleep(10)
    raise RuntimeError('incomplete census')


if __name__=='__main__':
    main(Path(sys.argv[1]))
