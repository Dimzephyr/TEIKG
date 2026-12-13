"""Plot Fig. 8 with the same renderer as the other results figures."""
import sys
from make_fig04_08_v33 import main

if __name__ == '__main__':
    sys.argv.extend(['--only', '8'])
    main()
