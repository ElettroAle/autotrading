from collections.abc import Callable, Mapping
from dataclasses import dataclass, field


@dataclass
class FakeParallelReadsAdapter:
    """Runs the reads of a group one after the other in the thread of the test, in the order of their names, and
    remembers the names of every group it was given: the first read that fails raises its error."""

    groups: list[tuple[str, ...]] = field(default_factory=list)

    def read_all[R](self, reads: Mapping[str, Callable[[], R]]) -> dict[str, R]:
        self.groups.append(tuple(reads))
        return {name: read() for name, read in reads.items()}
