from collections.abc import Callable, Mapping
from concurrent.futures import ThreadPoolExecutor


class ThreadPoolParallelReadsAdapter:
    """Runs the reads of a group in threads of a pool of its own, one each, closed when every read has answered (ADR
    letture-di-mercato-di-un-asset-in-parallelo)."""

    def read_all[R](self, reads: Mapping[str, Callable[[], R]]) -> dict[str, R]:
        if not reads:
            return {}
        with ThreadPoolExecutor(max_workers=len(reads), thread_name_prefix="read") as executor:
            futures = {name: executor.submit(read) for name, read in reads.items()}
        # Every read has answered here: the first error in the order of the names is the one raised.
        return {name: future.result() for name, future in futures.items()}
