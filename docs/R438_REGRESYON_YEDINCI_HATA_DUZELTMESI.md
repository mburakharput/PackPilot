# r438 yedinci regresyon duzeltmesi

Windows testinde `tests/test_r435_verified_local_source_preflight.py::test_plan_digest_invalidates_on_local_source_change` icin sabit `/bin/python3` kullanimi giderildi; `sys.executable` secilerek gercek isletim sistemi yorumlayicisi dogrulaniyor. Guvenlik ve uretim kodu degistirilmedi.

Kontrol: `python -m pytest -q tests/test_r432_dependency_policy.py tests/test_r433_local_wheel_recovery.py tests/test_r434_downstream_failure_and_clean_status.py tests/test_r435_source_snapshot_local_packages.py tests/test_r435_verified_local_source_preflight.py` => 22 passed (Linux). Windows tum regresyon yeniden calistirilmalidir.
