"""Step registry. Order here = run order and step numbers.

To add a step: create steps/<name>.py with a Step subclass, then add it below.
"""

from .inventory import InventoryStep
from .profile import ProfileStep
from .stats import StatsStep

STEPS = [
    InventoryStep,
    ProfileStep,
    StatsStep,
]
