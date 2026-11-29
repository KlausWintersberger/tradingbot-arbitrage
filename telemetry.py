"""Portable process CPU and resident-memory samples without an extra dependency."""
import ctypes
import os
import sys
import time
from pathlib import Path


def rss_mib():
    if sys.platform=="win32":
        from ctypes import wintypes
        class Counters(ctypes.Structure):
            _fields_=[("cb",wintypes.DWORD),("faults",wintypes.DWORD)]+[
                (k,ctypes.c_size_t) for k in ("peak_rss","rss","peak_paged","paged","peak_nonpaged","nonpaged","pagefile","peak_pagefile")]
        data=Counters()
        data.cb=ctypes.sizeof(data)
        kernel=ctypes.windll.kernel32
        kernel.GetCurrentProcess.restype=wintypes.HANDLE
        get=ctypes.windll.psapi.GetProcessMemoryInfo
        get.argtypes=[wintypes.HANDLE,ctypes.POINTER(Counters),wintypes.DWORD]
        if get(kernel.GetCurrentProcess(),ctypes.byref(data),data.cb):
            return data.rss/2**20
    elif sys.platform.startswith("linux"):
        resident=int(Path("/proc/self/statm").read_text().split()[1])
        return resident*os.sysconf("SC_PAGE_SIZE")/2**20
    return None


class Resources:
    def __init__(self):
        self.wall=time.perf_counter()
        self.cpu=time.process_time()

    def sample(self):
        wall,cpu=time.perf_counter(),time.process_time()
        utilization=100*(cpu-self.cpu)/(wall-self.wall) if wall>self.wall else None
        self.wall,self.cpu=wall,cpu
        return utilization,rss_mib()
