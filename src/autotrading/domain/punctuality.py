"""How late a cycle may be and still be punctual: the delay it records and the data a trial reads of a past instant
follow the same tolerance (R1.2.1, R4.2.1), so both contexts take it from here.
"""

from datetime import timedelta

PUNCTUALITY = timedelta(seconds=60)
