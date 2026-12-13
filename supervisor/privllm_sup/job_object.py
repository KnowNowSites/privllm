"""Windows Job Object wrapper — enforce a one-process tree and kill on close.

Assigned to a child process at spawn time. Limits:
  - JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 1  → prevent child spawning entirely
  - JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE   → kill all job members when the handle closes

If a compromised llama-server tries CreateProcess(), the call fails with
ERROR_ACCESS_DENIED because the job is full. No leaked subprocesses.
"""
from __future__ import annotations

import ctypes
from ctypes import wintypes
from typing import Optional


# --- Win32 constants ---

JOB_OBJECT_LIMIT_ACTIVE_PROCESS = 0x00000008
JOB_OBJECT_LIMIT_PROCESS_MEMORY = 0x00000100
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

JobObjectExtendedLimitInformation = 9
JobObjectBasicAccountingInformation = 1

ERROR_ACCESS_DENIED = 5
ERROR_ALREADY_EXISTS = 183


_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)


class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
        ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", ctypes.c_size_t),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", ctypes.c_ulonglong),
        ("WriteOperationCount", ctypes.c_ulonglong),
        ("OtherOperationCount", ctypes.c_ulonglong),
        ("ReadTransferCount", ctypes.c_ulonglong),
        ("WriteTransferCount", ctypes.c_ulonglong),
        ("OtherTransferCount", ctypes.c_ulonglong),
    ]


class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("TotalUserTime", wintypes.LARGE_INTEGER),
        ("TotalKernelTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalUserTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalKernelTime", wintypes.LARGE_INTEGER),
        ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


# --- Function prototypes ---

_kernel32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
_kernel32.CreateJobObjectW.restype = wintypes.HANDLE

_kernel32.SetInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
]
_kernel32.SetInformationJobObject.restype = wintypes.BOOL

_kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
_kernel32.AssignProcessToJobObject.restype = wintypes.BOOL

_kernel32.QueryInformationJobObject.argtypes = [
    wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
]
_kernel32.QueryInformationJobObject.restype = wintypes.BOOL

_kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
_kernel32.TerminateJobObject.restype = wintypes.BOOL

_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
_kernel32.CloseHandle.restype = wintypes.BOOL


class JobObjectError(Exception):
    pass


class JobObject:
    """A Windows job object that can be assigned to a child process.

    Usage:
        job = JobObject(max_processes=1, kill_on_close=True)
        job.assign(subprocess.Popen(...))
        # ... later, job.terminate() or job.close() kills every member.
    """

    def __init__(
        self,
        max_processes: int = 1,
        kill_on_close: bool = True,
        process_memory_mb: Optional[int] = None,
    ) -> None:
        self._handle: Optional[wintypes.HANDLE] = None
        self._max_processes = max_processes
        self._kill_on_close = kill_on_close
        self._process_memory_mb = process_memory_mb
        self._create()

    def _create(self) -> None:
        handle = _kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise JobObjectError(
                f"CreateJobObjectW failed (err={ctypes.get_last_error()})"
            )
        self._handle = handle

        info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        flags = 0
        if self._max_processes > 0:
            info.BasicLimitInformation.ActiveProcessLimit = self._max_processes
            flags |= JOB_OBJECT_LIMIT_ACTIVE_PROCESS
        if self._kill_on_close:
            flags |= JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if self._process_memory_mb is not None and self._process_memory_mb > 0:
            # Per-process memory cap. Trips with ERROR_NOT_ENOUGH_QUOTA
            # when the process exceeds this.
            info.ProcessMemoryLimit = self._process_memory_mb * 1024 * 1024
            flags |= JOB_OBJECT_LIMIT_PROCESS_MEMORY
        info.BasicLimitInformation.LimitFlags = flags

        ok = _kernel32.SetInformationJobObject(
            self._handle,
            JobObjectExtendedLimitInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
        )
        if not ok:
            err = ctypes.get_last_error()
            _kernel32.CloseHandle(self._handle)
            self._handle = None
            raise JobObjectError(f"SetInformationJobObject failed (err={err})")

    def assign(self, process) -> None:
        """Assign a subprocess.Popen instance's process handle into this job."""
        if self._handle is None:
            raise JobObjectError("Job has been closed")
        # subprocess.Popen._handle is the Win32 process handle on Windows
        proc_handle = int(process._handle)
        ok = _kernel32.AssignProcessToJobObject(
            self._handle, wintypes.HANDLE(proc_handle)
        )
        if not ok:
            err = ctypes.get_last_error()
            raise JobObjectError(f"AssignProcessToJobObject failed (err={err})")

    def active_process_count(self) -> int:
        if self._handle is None:
            return 0
        info = JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
        ret_len = wintypes.DWORD(0)
        ok = _kernel32.QueryInformationJobObject(
            self._handle,
            JobObjectBasicAccountingInformation,
            ctypes.byref(info),
            ctypes.sizeof(info),
            ctypes.byref(ret_len),
        )
        if not ok:
            return -1
        return int(info.ActiveProcesses)

    def list_members(self) -> list[dict]:
        """Enumerate active processes currently in this job (pid, image name, cmdline).

        JOBOBJECT_BASIC_PROCESS_ID_LIST layout on x64:
            offset 0: NumberOfAssignedProcesses (DWORD)
            offset 4: NumberOfProcessIdsInList  (DWORD)
            offset 8: ProcessIdList[0]           (ULONG_PTR, 8 bytes each)
        """
        if self._handle is None:
            return []

        JobObjectBasicProcessIdList = 3

        # Overallocate for up to 64 pids; a job capped at max=1 will never
        # legitimately have more, but the buffer must be valid for the query.
        buf = (ctypes.c_byte * (8 + 64 * 8))()
        ret_len = wintypes.DWORD(0)
        ok = _kernel32.QueryInformationJobObject(
            self._handle,
            JobObjectBasicProcessIdList,
            buf,
            ctypes.sizeof(buf),
            ctypes.byref(ret_len),
        )
        if not ok:
            return []

        base_addr = ctypes.addressof(buf)
        assigned = ctypes.c_uint32.from_address(base_addr + 0).value
        listed = ctypes.c_uint32.from_address(base_addr + 4).value
        count = min(int(listed), 64)

        pids: list[int] = []
        for i in range(count):
            pid = ctypes.c_size_t.from_address(base_addr + 8 + i * 8).value
            if pid:
                pids.append(int(pid))

        import psutil as _ps
        members: list[dict] = []
        for pid in pids:
            entry: dict = {"pid": pid}
            try:
                p = _ps.Process(pid)
                entry["name"] = p.name()
                try:
                    entry["exe"] = p.exe()
                except _ps.AccessDenied:
                    entry["exe"] = None
                try:
                    entry["cmdline"] = p.cmdline()[:2]
                except _ps.AccessDenied:
                    entry["cmdline"] = None
                entry["parent_pid"] = p.ppid()
            except _ps.NoSuchProcess:
                continue
            members.append(entry)

        return members

    def terminate(self, exit_code: int = 0) -> None:
        if self._handle is None:
            return
        _kernel32.TerminateJobObject(self._handle, exit_code)

    def close(self) -> None:
        if self._handle is not None:
            _kernel32.CloseHandle(self._handle)
            self._handle = None