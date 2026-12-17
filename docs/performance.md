# Verification performance

Run the paired benchmark from a Feature Flow checkout.

```sh
python3 benchmarks/gate_fingerprint.py --baseline a31c64f --tracked 30000 --ignored 100000 --samples 9
```

The benchmark creates a temporary Git repository with 30,000 tracked files and one ignored local configuration file. It repeats the measurements after adding 100,000 ignored files in a dependency-shaped tree. Each pair compares the 0.72.0 fingerprint module with the working tree. The two versions use different digest formats. The benchmark checks each version for stable results on identical inputs, invalidation after editing the ignored configuration, and refusal to reuse a result above the file limit. It declares an empty list of additional external inputs for the synthetic command. Timings alternate the run order and report the median of nine samples. Candidate timing includes the clean-tree check and revision key computation. The benchmark does not execute the gate commands.

| Fixture | Operation | Baseline | Working tree |
| --- | --- | ---: | ---: |
| 30,000 tracked files, one ignored file | Fingerprint | 27.14 ms | 26.18 ms |
| 30,000 tracked files, one ignored file | Candidate | 97.01 ms | 108.42 ms |
| 30,000 tracked files, 100,001 ignored files | Fingerprint | 202.23 ms | 182.69 ms |
| 30,000 tracked files, 100,001 ignored files | Candidate | 354.11 ms | 335.45 ms |

Measured with macOS 27.0 on arm64, Python 3.13.14, and Git 2.55.0. The candidate now also checks the environment, shell and verification tool when reuse is possible. These are local timings and include normal filesystem and process scheduling variation. The large listing still incurs Git's directory scan. The conductor reads the listing in chunks so it can terminate it after the 513th ignored path and avoid transferring the full listing into Python. Reuse still requires hashing the paths and bytes of every eligible ignored input within the existing 512-file and 8 MiB limits. A listing beyond those limits causes fresh verification.
