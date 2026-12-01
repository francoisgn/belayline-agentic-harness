# Runner outputs for `scripts/tests-ran.py`

Read by `scripts/tests/test_tests_ran.py`. Captured on Linux on 2026-12-01 from real runs: `pytest-*` (pytest 9.1.1;
the `rootdir:` line rewritten to `/work/py`), `cargo-*` (cargo 1.97.0), `swift-*` (`swift test --filter`, Swift
6.2.4, a package with one XCTest case and one Swift Testing test); `*-color-*` with colour on (`pytest --color=yes`,
`CARGO_TERM_COLOR=always cargo test … -- --color always`). `xcodebuild-*` are **reconstructed** from the
XCTest and Swift Testing summary lines that `swift test` prints, laid out as `xcodebuild test` prints them; replace
them with a capture from a Mac when one is at hand. `no-counter.txt` stands for a runner whose output has no counter.
