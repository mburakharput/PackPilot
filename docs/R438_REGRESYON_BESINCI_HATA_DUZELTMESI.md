# r438 — Beşinci regresyon düzeltmesi

- `tests/test_r428_nested_node_validation.py`: Windows ortamında `pnpm.cmd` doğru kabul edilir; test ve kurulum kapıları korunur.
- `tests/test_r430_advanced_test_chain.py`: `npm.cmd`, `pnpm.cmd`, `yarn.cmd` ve `bun.exe` platform adları komut argümanlarını gevşetmeden denetlenir.
- Uygulama üretim koduna dokunulmadı; yalnızca test beklentileri güncellendi.
- Linux üzerinde ilgili 50 test başarılı. `test_recipes.os` Windows gibi simüle edilerek dört hedef test ayrıca başarıyla çalıştırıldı. Gerçek Windows tam regresyonu bu ortamda tamamlanmadı.

Devam:
```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Regresyona-Hatadan-Devam-Et.ps1 -StartTest "tests/test_r428_nested_node_validation.py::test_nested_pnpm_manager_runs_with_own_lockfile"
```

Not: Devam betiği bu tam kaynak ZIP içinde yer almıyor; önceki çalışan betiği yeni kaynak klasörüne kopyalayın.
