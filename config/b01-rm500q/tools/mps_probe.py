#!/usr/bin/env python3
"""Bounded CUDA/MPS check using only Python's standard library and libcuda."""

import argparse
import ctypes as ct
import os
from pathlib import Path
import subprocess
import sys
import time


def probe(require_mps=False, hold=0.0):
    cuda = ct.CDLL("libcuda.so.1")

    def call(name, argtypes, *args):
        fn = getattr(cuda, name)
        fn.argtypes = argtypes
        fn.restype = ct.c_int
        status = fn(*args)
        if status:
            raise RuntimeError(f"{name} returned CUDA error {status}")

    print(f"PID {os.getpid()}: initializing CUDA", flush=True)
    call("cuInit", [ct.c_uint], 0)
    driver_paths = sorted({line.split()[-1]
                           for line in Path("/proc/self/maps").read_text().splitlines()
                           if "/libcuda.so" in line})
    print("CUDA_DRIVER_LIBRARY=" + ",".join(driver_paths), flush=True)
    device = ct.c_int()
    call("cuDeviceGet", [ct.POINTER(ct.c_int), ct.c_int], ct.byref(device), 0)
    enabled = ct.c_int()
    # CU_DEVICE_ATTRIBUTE_MPS_ENABLED from the installed CUDA 13 cuda.h.
    call("cuDeviceGetAttribute", [ct.POINTER(ct.c_int), ct.c_int, ct.c_int],
         ct.byref(enabled), 133, device)
    print(f"MPS_ENABLED={enabled.value}", flush=True)
    if require_mps and enabled.value != 1:
        raise RuntimeError("CUDA initialized without MPS; refusing to report success")

    context = ct.c_void_p()
    call("cuDevicePrimaryCtxRetain", [ct.POINTER(ct.c_void_p), ct.c_int],
         ct.byref(context), device)
    pointer = ct.c_uint64()
    try:
        call("cuCtxSetCurrent", [ct.c_void_p], context)
        call("cuMemAlloc_v2", [ct.POINTER(ct.c_uint64), ct.c_size_t],
             ct.byref(pointer), 4)
        try:
            call("cuMemsetD32_v2", [ct.c_uint64, ct.c_uint, ct.c_size_t],
                 pointer, 0x12345678, 1)
            call("cuCtxSynchronize", [])
            result = ct.c_uint32()
            call("cuMemcpyDtoH_v2", [ct.c_void_p, ct.c_uint64, ct.c_size_t],
                 ct.byref(result), pointer, 4)
            if result.value != 0x12345678:
                raise RuntimeError("CUDA memory round trip returned incorrect data")
            print("CUDA memory round trip passed", flush=True)
            if hold:
                time.sleep(hold)
        finally:
            call("cuMemFree_v2", [ct.c_uint64], pointer)
    finally:
        call("cuDevicePrimaryCtxRelease_v2", [ct.c_int], device)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-mps", action="store_true")
    parser.add_argument("--timeout", type=float, default=12)
    parser.add_argument("--hold", type=float, default=0)
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.timeout <= 0 or not 0 <= args.hold < args.timeout:
        parser.error("timeout must be positive and hold must be between zero and timeout")
    if args.child:
        probe(args.require_mps, args.hold)
        return 0
    command = [sys.executable, "-u", os.path.abspath(__file__), "--child",
               "--hold", str(args.hold), "--timeout", str(args.timeout)]
    if args.require_mps:
        command.append("--require-mps")
    process = subprocess.Popen(command)
    try:
        return process.wait(timeout=args.timeout)
    except subprocess.TimeoutExpired:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        print("CUDA/MPS initialization timed out; no GUI was launched.", file=sys.stderr)
        return 124
    except KeyboardInterrupt:
        process.terminate()
        process.wait(timeout=2)
        return 130


if __name__ == "__main__":
    sys.exit(main())
