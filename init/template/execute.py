#!/usr/bin/env python3
import resource

PAGE_SIZE_KB = resource.getpagesize() / 1024.0


def set_cpu_limit(seconds: int = 8) -> None:
    resource.setrlimit(resource.RLIMIT_CPU, (seconds, seconds + 1))


def get_usage(filename: str) -> None:
    set_cpu_limit()
    usage = resource.getrusage(resource.RUSAGE_SELF)
    time_used = int((usage.ru_utime + usage.ru_stime) * 1000)
    memory_used = int(usage.ru_minflt * PAGE_SIZE_KB)
    filepath = f"{filename}_result.txt"
    with open(filepath, "a", encoding="utf-8") as file:
        file.write(f"{time_used}\n")
        file.write(f"{memory_used}\n")


__all__ = ["set_cpu_limit", "get_usage"]
