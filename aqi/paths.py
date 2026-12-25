"""Where the repository is. The one file of the package that looks at its own place.

    from aqi.paths import ROOT

A script that used to look for results/, data/ or .env beside itself asks here instead. Most scripts need no full
path: they are started from the top folder and look for data/ and results/ from there. The folder of the weather files
is weather.DATA, which weather.py works out beside itself, at the top.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # the top folder of the repository: aqi/ lies in it
