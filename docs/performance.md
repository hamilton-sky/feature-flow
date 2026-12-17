# Verification performance

Run the paired benchmark from a Feature Flow checkout.

```sh
python3 benchmarks/gate_fingerprint.py --baseline 0e2ba31 --tracked 30000 --ignored 100000 --samples 9
```

The benchmark creates a temporary Git repository with 30,000 tracked files and one ignored local configuration file. It repeats the measurements after adding 100,000 ignored files in a dependency-shaped tree. Each pair compares the baseline revision's fingerprint module with the working tree on the same fixture and checks that both return the same result. Timings alternate the run order and report the median of nine samples. Candidate timing includes the clean-tree check and revision key computation. The benchmark does not execute the gate commands.

| Fixture | Operation | Baseline | Working tree |
| --- | --- | ---: | ---: |
| 30,000 tracked files, one ignored file | Fingerprint | 26.09 ms | 28.81 ms |
| 30,000 tracked files, one ignored file | Candidate | 101.49 ms | 93.78 ms |
| 30,000 tracked files, 100,001 ignored files | Fingerprint | 192.11 ms | 186.92 ms |
| 30,000 tracked files, 100,001 ignored files | Candidate | 290.92 ms | 265.51 ms |

Measured with macOS 27.0 on arm64, Python 3.15.2, and Git 2.55.0. These are local timings and include normal filesystem and process scheduling variation. The large listing still incurs Git's directory scan. The conductor reads the listing in chunks so it can terminate it after the 513th ignored path and avoid transferring the full listing into Python. Reuse still requires hashing the paths and bytes of every eligible ignored input within the existing 512-file and 8 MiB limits. A listing beyond those limits causes fresh verification.
